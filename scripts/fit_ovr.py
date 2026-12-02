"""Read-only fit report: how well does a linear formula on the card attributes reproduce the stored overall?

Usage: python scripts/fit_ovr.py <path to a TEST slot folder, e.g. ...\\RosterCustom5> [--json out.json]

Safety: refuses the Main slot (RosterCustom4); copies the slot to a temp folder and only reads the copy; never calls save.
Output is aggregate numbers only (no names, no per-player ratings), so it is safe to paste into docs.
"""
import os, sys, shutil, tempfile, json
import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'tool')); sys.path.insert(0, os.path.join(REPO, 'tool', 'gui'))

POSITIONS = ['C', 'LW', 'RW', 'LD', 'RD', 'G']


def load_rows(slot_dir):
    """-> list of (pos, is_nhl, ovr, [attribute values in card order]) for every player with a rating row."""
    import model, eaattr
    tmp = tempfile.mkdtemp(prefix='fit_ovr_')
    try:
        shutil.copytree(slot_dir, os.path.join(tmp, os.path.basename(slot_dir)))
        model.SAVES = tmp
        m = model.Model(os.path.basename(slot_dir))
        sk_cols = [eaattr.SKATER[k] for k in sorted(eaattr.SKATER)]
        g_cols = [eaattr.GOALIE[k] for k in sorted(eaattr.GOALIE)]
        out = []
        for i in range(m.d.P.n):
            kind, r = m.rows(i)
            if not kind: continue
            pos = model.POS.get(m.d.player_get(i, 'gkKW'), '?')
            if pos not in POSITIONS or (pos == 'G') != (kind == 'G'): continue      # skip rows whose position and rating table disagree
            cols = g_cols if kind == 'G' else sk_cols
            t = m.d.player_get(i, 'dXSB')
            out.append((pos, 1 <= t <= 32, m.g(kind, r, 'hFLF'), [m.g(kind, r, c) for c in cols]))
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def fit(X, y):
    A = np.hstack([X, np.ones((len(X), 1))])
    w, *_ = np.linalg.lstsq(A, y, rcond=None)
    return w


def predict(w, X):
    return np.hstack([X, np.ones((len(X), 1))]) @ w


def stats(err):
    a = np.abs(err)
    return {'n': int(len(a)), 'mean_abs': float(a.mean()), 'max_abs': float(a.max()),
            'within1': float((a <= 1).mean()), 'within2': float((a <= 2).mean()),
            'p95': float(np.percentile(a, 95))} if len(a) else {'n': 0}


def report(rows):
    res = {'groups': {}, 'worst5': {}}
    nhl = [r for r in rows if r[1]]
    for pos in POSITIONS:
        sel = [r for r in nhl if r[0] == pos]
        if len(sel) < 30: res['groups'][pos] = {'n': len(sel), 'note': 'too few players'}; continue
        X = np.array([r[3] for r in sel], float); y = np.array([r[2] for r in sel], float)
        w = fit(X, y); e = np.rint(predict(w, X)) - y            # error after rounding, as the game would display it
        # honest check: 5-fold cross validation so the fit is not just memorising
        idx = np.arange(len(y)); rng = np.random.default_rng(1); rng.shuffle(idx); cv = []
        for k in range(5):
            te = idx[k::5]; tr = np.setdiff1d(idx, te)
            wk = fit(X[tr], y[tr]); cv.append(np.rint(predict(wk, X[te])) - y[te])
        res['groups'][pos] = {**stats(e), 'cv': stats(np.concatenate(cv)), 'ovr_min': int(y.min()), 'ovr_max': int(y.max())}
        res['worst5'][pos] = [int(v) for v in sorted(np.abs(e), reverse=True)[:5]]
    # pooled skaters vs per-position
    sk = [r for r in nhl if r[0] != 'G']
    if len(sk) >= 100:
        X = np.array([r[3] for r in sk], float); y = np.array([r[2] for r in sk], float); w = fit(X, y)
        res['pooled_skaters'] = stats(np.rint(predict(w, X)) - y)
        per = []
        for pos in POSITIONS[:5]:
            s = [r for r in sk if r[0] == pos]
            if len(s) >= 30:
                Xp = np.array([r[3] for r in s], float); yp = np.array([r[2] for r in s], float)
                per.append(np.rint(predict(fit(Xp, yp), Xp)) - yp)
        res['per_position_skaters'] = stats(np.concatenate(per))
        # pooled model evaluated per position
        res['pooled_by_pos'] = {pos: stats(np.rint(predict(w, np.array([r[3] for r in sk if r[0] == pos], float))) - np.array([r[2] for r in sk if r[0] == pos], float))
                                for pos in POSITIONS[:5] if any(r[0] == pos for r in sk)}
    # non-NHL players scored with the NHL-trained model (many are tool-created: attributes shifted to hit a target overall)
    other = {}
    for pos in POSITIONS:
        tr = [r for r in nhl if r[0] == pos]; te = [r for r in rows if not r[1] and r[0] == pos]
        if len(tr) >= 30 and len(te) >= 10:
            w = fit(np.array([r[3] for r in tr], float), np.array([r[2] for r in tr], float))
            other[pos] = stats(np.rint(predict(w, np.array([r[3] for r in te], float))) - np.array([r[2] for r in te], float))
    res['non_nhl_with_nhl_fit'] = other
    # the user's worry: everything at 1 must not look like 90
    res['all_ones_prediction'] = {}
    for pos in POSITIONS:
        tr = [r for r in nhl if r[0] == pos]
        if len(tr) >= 30:
            w = fit(np.array([r[3] for r in tr], float), np.array([r[2] for r in tr], float))
            res['all_ones_prediction'][pos] = float(predict(w, np.ones((1, len(tr[0][3]))))[0])
    res['counts_total'] = {pos: sum(1 for r in rows if r[0] == pos) for pos in POSITIONS}
    return res


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if not args: sys.exit(__doc__)
    slot = os.path.realpath(args[0])
    if 'rostercustom4' in slot.lower(): sys.exit('Refusing to open the Main slot (RosterCustom4).')
    rows = load_rows(slot)
    res = report(rows)
    print(json.dumps(res, indent=1))
    if '--json' in sys.argv:
        json.dump(res, open(sys.argv[sys.argv.index('--json') + 1], 'w'), indent=1)


if __name__ == '__main__':
    main()
