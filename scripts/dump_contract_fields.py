"""Read-only contract-field dump for the contract-fields spike (issue #29).

Usage:
  python scripts/dump_contract_fields.py <TEST slot folder> "Last" ["First" ...]
      dump the named candidate fields for every player whose name run contains
      the given substring (case-insensitive), one block per player
  python scripts/dump_contract_fields.py <TEST slot folder> --all-nhl
      every player assigned to an NHL team (dXSB 1..32), one line per player
  python scripts/dump_contract_fields.py <TEST slot folder> --created
      every created/generated player (wBIz >= 56000)

Safety: refuses the Main slot (RosterCustom4); copies the slot to a temp folder
and only reads the copy; never calls save(). Output is field tags + numeric
values only (plus the names given on the command line), so it is safe to paste
into docs. No ratings, no EA data.

Import hygiene: the top level imports stdlib only; nhlsave/rostermod are
imported inside functions, so importing this module (e.g. from tests) never
needs the game and never runs model.configure().  #29 / plan item 29
"""
import os, shutil, sys, tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'tool'))

# Candidate contract fields (off/bits from the RC5 ubPc inventory), offset order,
# plus the known context fields.  These are the fields docs/contracts.md tests;
# if the in-game verification protocol (docs/contracts.md, Open questions) turns
# up a field outside this list, add it here and re-dump.
CANDS = [
    'fwFd',          # 48  16b  UNKNOWN (wBIz+1 on created players)
    'QvxI',          # 160 8b
    'oENT',          # 808 8b  birth-year derived, ruled out
    'sNZW',          # 816 8b
    'BXgY',          # 832 8b
    'GKKz',          # 1064 8b  birth-year derived, ruled out
    'eYRz',          # 1072 8b  derived, ruled out
    'uGEA',          # 1080 4b  status enum candidate
    'YVhA',          # 1084 4b  uGEA mirror
    'tvcB',          # 1098 4b  ruled out as term
    'LoVD',          # 1102 1b
    'IhDG',          # 1115 4b
    'RAXG',          # 1119 11b
    'ofxH',          # 1130 1b
    'KlrI',          # 1131 4b  ruled out as term (82-player subset)
    'vRzI',          # 1135 14b  same 82-player subset as KlrI, salary-shaped
    'SvcL',          # 1149 1b
    'AEHM',          # 1150 6b  status enum candidate
    'VpIM',          # 1156 2b
    'CCKM',          # 1158 13b  ruled out as salary (hash-like)
    'AQdN',          # 1172 3b
    'JOpO',          # 1176 4b
    'DKUP',          # 1180 2b
    'ypBQ',          # 1182 5b
    'KTDQ',          # 1187 4b
    'GowQ',          # 1192 3b
    'YQMS',          # 1195 7b  status sub-field candidate
    'FwSS',          # 1202 2b
    'ROYS',          # 1211 7b
    'BQVU',          # 1218 1b
    'SZeY',          # 1254 10b
    'nLzZ',          # 1266 25b  open lead (80 players near 900k)
    'vjla',          # 1291 3b
    'Uyza',          # 1294 5b
    'kKhd',          # 1299 14b  LEADING SALARY candidate
    'yhnf',          # 1313 9b  binary status candidate (256/510)
    'tmHg',          # 1322 1b
    'oUIh',          # 1323 4b
    'hJVh',          # 1327 1b
    'Kswi',          # 1328 5b
    'ytAj',          # 1333 7b
    'Zufj',          # 1340 4b
    'gZCm',          # 1344 3b
    'lUHp',          # 1347 2b
    'JKLp',          # 1349 4b
    'QOur',          # 1354 3b
    'vgWu',          # 1374 6b
    'qgwv',          # 1393 3b
    'NDxv',          # 1396 3b
    'Jodx',          # 1399 1b
    'zQrx',          # 1400 7b
    'ZbNy',          # 1407 10b  open lead (sporadic ~100-158)
    'Upwy',          # 1418 5b
    # context (known from earlier work): id, team, owner, position, birth year
    'wBIz', 'dXSB', 'dbBW', 'gkKW', 'qFnd',
]

def load_db(slot_dir):
    """Copy `slot_dir` to a temp folder and open the copy read-only. #29"""
    import nhlsave, rostermod
    tmp = tempfile.mkdtemp(prefix='dump_contract_')
    copy = os.path.join(tmp, os.path.basename(os.path.normpath(slot_dir)))
    shutil.copytree(slot_dir, copy)
    return rostermod.DB(nhlsave.Roster(copy).db), tmp


def values_line(d, i, tags):
    """'tag=value' pairs for the tags that exist on this table. #29"""
    return '  '.join(f'{t}={d.player_get(i, t)}' for t in tags if t in d.pf)


def player_name(d, i):
    """'First Last' from the ubPc inline name strings (rostermod.pstr). #29"""
    name = f'{d.first(i)} {d.last(i)}'.strip()
    return name or '<no name>'


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    mode = '--all-nhl' if '--all-nhl' in sys.argv else \
           '--created' if '--created' in sys.argv else None
    if not args:
        sys.exit(__doc__)
    slot = os.path.realpath(args[0])
    if 'rostercustom4' in slot.lower():
        sys.exit('Refusing to open the Main slot (RosterCustom4).')
    missing = [f for f in ('DATA', 'INDEX', 'NAME') if not os.path.isfile(os.path.join(slot, f))]
    if missing:
        sys.exit(f'not a save slot folder (missing {", ".join(missing)}): {slot}')
    names = args[1:]
    d, tmp = load_db(slot)
    try:
        fields = [t for t in CANDS if t in d.pf]
        unknown = [t for t in CANDS if t not in d.pf]
        print(f'slot={os.path.basename(slot)}  players(ubPc)={d.P.n}  '
              f'fields_dumped={len(fields)}'
              + (f'  MISSING_FROM_TABLE={unknown}' if unknown else ''))
        if mode == '--all-nhl':
            sel = [i for i in range(d.P.n) if 1 <= d.player_get(i, 'dXSB') <= 32]
            for i in sel:
                print(f'{player_name(d, i)}  {values_line(d, i, fields)}')
        elif mode == '--created':
            sel = [i for i in range(d.P.n) if d.player_get(i, 'wBIz') >= 56000]
            for i in sel:
                print(f'{player_name(d, i)}  {values_line(d, i, fields)}')
        else:
            hits = 0
            for i in range(d.P.n):
                # skip the 3,420 wBIz=0 stub records (team 512): they carry
                # placeholder names and none of the real contract fields
                if d.player_get(i, 'wBIz') == 0:
                    continue
                low = f'{d.first(i)} {d.last(i)}'.lower()
                if any(n.lower() in low for n in names):
                    hits += 1
                    print(f'== {player_name(d, i)}')
                    print(f'   {values_line(d, i, fields)}')
            if not hits:
                print(f'no player matched {names!r}')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
