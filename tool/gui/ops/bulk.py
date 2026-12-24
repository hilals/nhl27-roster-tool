"""Bulk edit (issue #24): one change applied to many selected players (issue #3: moved from ops.py)."""
import sync, lineup, model
from .common import G_, _label
from .portraits import portrait_remove
from .transfers import plan_carry, carry, _first_empty_row

BULK_OPS = ('attr_set', 'attr_add', 'xf_set', 'hand', 'move_team', 'portrait_reset')
BULK_ATTRS = set(model.SKATER_ATTRS) | set(model.GOALIE_ATTRS)

def _rows_any(m, i):
    """All active roster rows (any team) of player i, via the same wBIz -> ZBac -> eGlu
    chain d.roster_row uses (rostermod.py), which only looks at the player's current team."""
    d = m.d; w2k, k2rows = d.maps()
    out = []
    for k in w2k.get(d.player_get(i, 'wBIz'), []):
        out += [r for r in k2rows.get(k, []) if d.in_use(r)]
    return out

def _tname(d, t):
    return sync.TEAM_NAME.get(t - 1, 'team %d' % t) if t else 'no team'

def _bulk_move(m, ids, t):
    """Move each player to NHL team number t (1-32). A player who already has a row on t
    just gets his player record pointed there. A player with a row on his own NHL or farm team
    takes that roster spot with him (transfers.carry), so nobody else changes team; only when a
    roster limit forbids it does he swap rows with the best same-position candidate on t (exact
    position first, then nearest overall - the candidate rule of apply_moves). A free agent takes
    an empty row on t, or failing that a candidate's row (lineup.remap_in), who is released. A
    player whose rows and player record disagree is skipped with a hint to run "Fix roster
    problems" first."""
    d = m.d; tm = lineup.Team(m, t - 1)
    summ = [m.summary(p) for p in range(d.P.n)]
    cands = {}                                     # position group -> [(pos, ovr, player)]
    for p in range(d.P.n):
        if not m.names[p][1] or d.player_get(p, 'dXSB') != t or tm.row_of(p, t - 1) is None: continue
        cands.setdefault(G_(summ[p]['pos']), []).append((summ[p]['pos'], summ[p].get('ovr', 0), p))
    moved, failed = [], []
    for i in ids:
        i = int(i); lab = _label(m, i); s = summ[i]
        cur = d.player_get(i, 'dXSB')
        if cur == t: moved.append(lab + ': already on ' + sync.TEAM_NAME[t - 1]); continue
        if s['pos'] == '?': failed.append(lab + ': unknown position; fix his player type first'); continue
        if plan_carry(m, i, t)['ok']:
            try: carry(m, i, t)
            except (ValueError, AssertionError) as e: failed.append('%s: %s' % (lab, e)); continue
            moved.append('%s -> %s. His roster spot moved with him.' % (lab, sync.TEAM_NAME[t - 1])); continue
        if not _rows_any(m, i):
            row = _first_empty_row(m, t, G_(s['pos']))
            if row is not None:
                lineup.claim_empty_row(lineup.Team(m, t - 1), i, row); d.player_put(i, 'dbBW', t); d._maps = None
                moved.append('%s -> %s. He took an empty roster row.' % (lab, sync.TEAM_NAME[t - 1])); continue
        pool = cands.get(G_(s['pos']), [])
        ranked = sorted((0 if cp == s['pos'] else 1, abs(co - s.get('ovr', 0)), p) for cp, co, p in pool)
        if not ranked:
            failed.append('%s: no same-position player with a roster spot on %s to take one from' % (lab, sync.TEAM_NAME[t - 1]))
            continue
        rs = _rows_any(m, i)
        tms = {d.get(d.E, d.ef, r, 'dXSB') + 1 for r in rs}
        try:
            if t in tms:
                d.player_put(i, 'dXSB', t); d.player_put(i, 'dbBW', t)
                how = 'his roster row was already there; only the player record was out of line'
            elif not rs:
                lineup.remap_in(tm, i, ranked[0][2])
                how = _label(m, ranked[0][2]) + ' was released to make room'
            elif cur in tms:
                lineup.swap_rows(tm, ranked[0][2], i)
                how = 'roster row swapped with ' + _label(m, ranked[0][2])
            else:
                raise ValueError('his roster rows are on %s but his player record says %s; run "Fix roster problems" first'
                                 % (', '.join(sorted(_tname(d, x) for x in tms)), _tname(d, cur)))
        except Exception as e:
            failed.append('%s: %s' % (lab, e)); continue
        d._maps = None
        if how != 'his roster row was already there; only the player record was out of line':
            pool[:] = [c for c in pool if c[2] != ranked[0][2]]      # he has left the team: not there for the next mover
        moved.append('%s -> %s. %s' % (lab, sync.TEAM_NAME[t - 1], how))
    return moved, failed

def bulk_edit(m, op, ids, params=None):
    """Apply one change to many players at once (issue #24). Nothing is saved until the
    user saves; the server records the whole call as one journal entry, so one Undo
    undoes the whole batch. Returns counts/lists plus a human 'message' (the journal label)."""
    params = params or {}
    if op not in BULK_OPS: raise ValueError('unknown bulk op: ' + op)
    ids = [int(x) for x in dict.fromkeys(ids)]      # dedupe, keep order
    if not ids: raise ValueError('select at least one player first')
    d = m.d
    applied, failed, skipped, lines = [], [], [], []
    clamped = 0
    if op in ('attr_set', 'attr_add'):
        attr = params['attr']; val = int(params['value'])
        for i in ids:
            lab = _label(m, i)
            try:
                if op == 'attr_set':
                    m.edit(i, {'attrs': {attr: val}})
                else:
                    kind, r = m.rows(i)
                    if not kind: raise ValueError('player has no rating row')
                    T, f = m.table(kind)
                    cols = model.eaattr.GOALIE if kind == 'G' else model.eaattr.SKATER
                    if attr not in cols:
                        raise ValueError('unknown attribute ' + attr)
                    want = m.g(kind, r, cols[attr]) + val   # table field maps are keyed by tag, not name
                    cv = min(99, max(1, want))
                    if cv != want: clamped += 1
                    m.edit(i, {'attrs': {attr: cv}})
                applied.append(lab); lines.append(lab)
            except ValueError as e:
                failed.append('%s: %s' % (lab, e))
        if op == 'attr_set':
            what = 'set %s to %d' % (attr, val)
        else:
            what = ('%s %s' % (('+%d' % val) if val >= 0 else str(val), attr))
    elif op == 'xf_set':
        # NHL 27 abilities come with a level (tool/xfactors27.py); a bulk version is a follow-up
        raise ValueError('Setting X-Factors in bulk is not available for NHL 27 yet. Edit each player in the player panel.')
    elif op == 'hand':
        v = 1 if params['hand'] == 'R' else 0
        for i in ids:
            d.player_put(i, 'GRkp', v)      # 1 = right-handed (same field the #34 search index reads)
            m.edited.add(i); m.sidx_touch(i)
            applied.append(_label(m, i)); lines.append(_label(m, i))
        what = 'set %s-handed' % ('Right' if v == 1 else 'Left')
    elif op == 'move_team':
        t = int(params['team'])
        moved, failed = _bulk_move(m, ids, t)
        lines = moved; applied = [l.split(' -> ')[0] for l in moved]
        if moved: m.sidx_structural()
        what = 'move to ' + sync.TEAM_NAME.get(t - 1, 'team %d' % t)
    else:  # portrait_reset
        for i in ids:
            lab = _label(m, i)
            try:
                portrait_remove(m, i)       # backs the file up, then empties it (game shows the grey placeholder)
                applied.append(lab); lines.append(lab)
            except ValueError as e:
                skipped.append('%s (%s)' % (lab, e))
        what = 'reset portraits'
    msg = '%s for %d player(s)' % (what, len(applied))
    if clamped: msg += ' (%d clamped to the 1-99 range)' % clamped
    if skipped: msg += '; %d skipped' % len(skipped)
    if failed: msg += '; %d could not be done' % len(failed)
    return {'applied': len(applied), 'clamped': clamped, 'lines': lines, 'skipped': skipped, 'failed': failed, 'message': msg}
