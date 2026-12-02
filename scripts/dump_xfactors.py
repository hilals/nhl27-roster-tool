"""Read-only X-Factor dump: which ability codes does a save actually hold?

Usage: python scripts/dump_xfactors.py <path to a TEST slot folder, or a saves / game folder> [slot ...] [--json out.json]

The first argument may be a single slot folder (one that contains DATA), the folder that
holds the RosterCustomN slots, or the NHL 27 / Faceoff folder; [slot ...] restricts which
slots are scanned (by default all of them are).

Safety: refuses the Main slot (RosterCustom0); copies each slot to a temp folder and
only reads the copy; never calls save(). Output is code counts only (no player names,
no ratings), so it is safe to paste into docs.

Cross-check: every code found is looked up in data/xfactors.json (issue #14). A code
missing from the table, or present with the wrong applies_to, is reported. Exit code:
0 when nothing is missing, 1 otherwise.

Import hygiene: the top level imports stdlib only; nhlsave/rostermod are imported
inside functions, so importing this module (e.g. from tests) never needs the game. #14
"""
import glob
import json
import os
import shutil
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'tool'))
import xfdata  # noqa: E402  (data table + fallback only, no game code)

TITLE_ID = 'PPSA34063'


def _has_slots(p):
    try:
        return os.path.isdir(p) and any(n.startswith('RosterCustom') and os.path.isfile(os.path.join(p, n, 'DATA')) for n in os.listdir(p))
    except OSError:
        return False


def find_saves(path):
    """The folder that holds RosterCustomN slots under `path` (a slot folder, saves
    folder, or game folder), or None. Same globbing as gui/model.find_saves, kept
    local so importing this module never imports the GUI."""
    if not path:
        return None
    path = os.path.expanduser(str(path).strip().strip('"').strip("'"))
    if not os.path.isdir(path):
        return None
    esc = glob.escape(path)
    for pat in (os.path.join('_SaveData', '*'), os.path.join('*', '_SaveData', '*'),
                os.path.join('user', 'home', '*', 'savedata', '*'), os.path.join('home', '*', 'savedata', '*'),
                os.path.join('*', 'user', 'home', '*', 'savedata', '*'), os.path.join('*', 'savedata', '*'), os.path.join('savedata', '*'), '', '*'):
        c = [path] if not pat else glob.glob(os.path.join(esc, pat))
        for x in sorted(c, key=lambda y: (os.path.basename(y) != TITLE_ID, y)):
            if 'RosterBackups' in x.replace('\\', '/').split('/'):
                continue
            if _has_slots(x):
                return os.path.abspath(x)
    return None


def slots_under(saves):
    """Sorted RosterCustomN slot names that have a DATA file under `saves`."""
    try:
        return sorted(n for n in os.listdir(saves)
                      if n.startswith('RosterCustom') and os.path.isfile(os.path.join(saves, n, 'DATA')))
    except OSError:
        return []


def load_db(slot_dir):
    """Copy `slot_dir` to a temp folder and open the copy read-only (like dump_leagues.py)."""
    import nhlsave
    import rostermod
    tmp = tempfile.mkdtemp(prefix='dump_xfactors_')
    copy = os.path.join(tmp, os.path.basename(os.path.normpath(slot_dir)))
    shutil.copytree(slot_dir, copy)
    return rostermod.DB(nhlsave.Roster(copy).db), tmp


def scan_slot(d):
    """Read-only scan of one open DB: the X-Factor codes held by every rated player.

    Skaters read the dSvy table, goalies the mHuy table (same mapping as
    gui/model.Model.rows); each holds up to three (code, level) pairs
    (tool/xfactors27.py, docs/xfactors-nhl27.md). ->
    ({'skater': {'Elite': {code: count}, 'All-Star': {...}, 'Specialist': {...}}, 'goalie': {...}}, n_rated)
    """
    import newplayers
    import xfactors27
    G = d.tabs['mHuy']
    gf = {x[0]: x for x in G.fields}
    gby = {}
    for r in range(G.n):
        gby.setdefault(d.get(G, gf, r, 'wBIz'), r)
    sk = newplayers.Skaters(type('S', (), {'d': d})())
    out = {k: {name: {} for name in xfactors27.LEVELS.values()} for k in ('skater', 'goalie')}
    rated = 0
    for i in range(d.P.n):
        w = d.player_get(i, 'wBIz')
        if w in sk.byw:
            kind, T, f, r = 'skater', sk.T, sk.f, sk.byw[w]
        elif w in gby:
            kind, T, f, r = 'goalie', G, gf, gby[w]
        else:
            continue
        rated += 1
        for a in xfactors27.read(lambda tag: d.get(T, f, r, tag)):
            lvl = xfactors27.LEVELS.get(a['level'], 'level %d' % a['level'])
            bucket = out[kind].setdefault(lvl, {})
            bucket[a['code']] = bucket.get(a['code'], 0) + 1
    return out, rated


def check_codes(found, catalog):
    """Cross-check found codes against the JSON table (pure, no save needed).

    found = {kind: {level name: {code: ...}}}; catalog = code -> entry.
    -> sorted (kind, level, code) that are missing from the table or carry a
    different applies_to than the table where they were found.
    """
    missing = []
    for kind in sorted(found):
        for tier in sorted(found[kind]):
            for code in sorted(found[kind][tier]):
                e = catalog.get(code)
                if e is None or e.get('applies_to') != kind:
                    missing.append((kind, tier, code))
    return missing


def report(slot, found, rated, missing):
    out = [f'slot={slot}  rated players={rated}', '']
    for kind in ('skater', 'goalie'):
        for tier in found[kind]:
            codes = found[kind][tier]
            if not codes:
                continue
            out.append(f'{kind} {tier} ({len(codes)} codes): ' + ', '.join(f'{c} x{n}' for c, n in sorted(codes.items())))
    out.append('')
    if missing:
        out.append('MISSING from data/xfactors.json: ' + ', '.join(f'{k}/{t}/{c}' for k, t, c in missing))
    else:
        out.append('all codes present in data/xfactors.json (0 missing)')
    return '\n'.join(out)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if not args:
        sys.exit(__doc__)
    folder = os.path.realpath(args[0])
    want = [a for a in args[1:]]
    missing_all = []
    results = []
    if _has_slots(folder):
        saves, slots = folder, slots_under(folder)
        if want:
            print(f'note: {folder} is a slot folder; [slot ...] args are ignored', file=sys.stderr)
    else:
        saves = find_saves(folder)
        if not saves:
            sys.exit(f'no roster saves found under {folder}')
        slots = slots_under(saves)
        if want:
            have = set(slots)
            bad = [w for w in want if w not in have]
            if bad:
                sys.exit(f'no such slot(s) under {saves}: {", ".join(bad)}')
            slots = want + [s for s in slots if s not in want]  # requested first, then the rest
    for slot in slots:
        if slot.lower() == 'rostercustom0':
            sys.exit('Refusing to open the Main slot (RosterCustom0).')
        d, tmp = load_db(os.path.join(saves, slot))
        try:
            found, rated = scan_slot(d)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        missing = check_codes(found, xfdata.catalog())
        missing_all += missing
        results.append({'slot': slot, 'rated': rated, 'codes': {k: {t: sorted(v) for t, v in found[k].items()} for k in found},
                        'missing': ['%s/%s/%d' % m for m in missing]})
        print(report(slot, found, rated, missing))
        print('')
    if '--json' in sys.argv:
        js = sys.argv[sys.argv.index('--json') + 1]
        json.dump({'saves': saves, 'slots': results,
                   'missing': ['%s/%s/%d' % m for m in missing_all],
                   'status': 'ok' if not missing_all else 'missing'}, open(js, 'w'), indent=1)
        print(f'wrote {js}')
    sys.exit(1 if missing_all else 0)


if __name__ == '__main__':
    main()
