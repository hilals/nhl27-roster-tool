"""Read-only league dump: which dXSB team numbers belong to which league.

Usage: python scripts/dump_leagues.py <path to a TEST slot folder, e.g. ...\\RosterCustom5> [--json out.json]

Safety: refuses the Main slot (RosterCustom4); copies the slot to a temp folder
and only reads the copy; never calls save(). Output is team names + aggregate
counts only (no player names, no ratings), so it is safe to paste into docs.

Import hygiene: the top level imports stdlib only; nhlsave/rostermod are
imported inside functions, so importing this module (e.g. from tests) never
needs the game and never runs model.configure().  #6 / plan item 06
"""
import collections, json, os, re, shutil, sys, tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'tool'))

# Baseline team-number (dXSB = index + 1) ranges from issue #6.
# These are claims to VERIFY against the save, not facts.
BASELINE_RANGES = [
    ('NHL', 1, 32),
    ('AHL', 37, 68),
    ('ECHL', 69, 96),
    ('OHL', 99, 116),
    ('QMJHL', 117, 134),
    ('WHL', 135, 156),
    ('Top Prospects', 157, 158),
    ('Swedish 2nd tier', 163, 172),
    ('SHL', 173, 186),
    ('Liiga', 187, 201),
    ('DEL', 202, 215),
    ('Czech', 216, 229),
    ('Swiss NL', 230, 243),
    ('Austrian/other', 244, 268),
    ('classic/legends/all-time', 271, 304),
    ('national teams', 305, 379),
    ('misc 382', 382, 382),
    ('misc 394-396', 394, 396),
    ('misc 501-502', 501, 502),
    ('misc 603+', 603, 1 << 30),
]

_RUNS = re.compile(rb'[ -~]{3,}')

def printable_runs(rec):
    """Printable (latin1) runs of >= 3 chars in a raw record, in order. #6"""
    return [m.decode('latin1') for m in _RUNS.findall(rec)]

def classify(t, ranges=BASELINE_RANGES):
    """Baseline band label for a dXSB value, or None when it falls in a gap. #6"""
    for name, lo, hi in ranges:
        if lo <= t <= hi:
            return name
    return None

def summarize(values):
    """min/avg/max over a list of counts; None for an empty list. #6"""
    vs = list(values)
    if not vs:
        return None
    return {'min': min(vs), 'max': max(vs), 'avg': sum(vs) / len(vs)}

def pick_sample_teams(teams, ranges=BASELINE_RANGES):
    """One kOtt team per baseline band, closest to the band's middle.

    `teams` = iterable of existing team indexes (0-based). Deterministic: ties
    go to the smaller index. Used to show full kOtt records. #6
    """
    have = sorted(set(teams))
    out = []
    for name, lo, hi in ranges:
        inband = [t for t in have if lo - 1 <= t <= hi - 1]
        if not inband:
            continue
        mid = (lo + hi) / 2 - 1
        out.append(min(inband, key=lambda t: (abs(t - mid), t)))
    return out

def load_db(slot_dir):
    """Copy `slot_dir` to a temp folder and open the copy read-only. #6"""
    import nhlsave, rostermod
    tmp = tempfile.mkdtemp(prefix='dump_leagues_')
    copy = os.path.join(tmp, os.path.basename(os.path.normpath(slot_dir)))
    shutil.copytree(slot_dir, copy)
    return rostermod.DB(nhlsave.Roster(copy).db), tmp

def team_table(d):
    """Per team index: name, kOtt runs, player/owner/roster-row counts. #6

    dXSB = index + 1. players = ubPc.dXSB == index+1; owner = ubPc.dbBW == index+1
    (owner NHL club, see rostermod.swap_players); rows = eGlu.dXSB == index with
    toWX > 0 (see lineup.Team.rows).
    """
    K = d.tabs['kOtt']
    players = collections.Counter()
    owners = collections.Counter()
    for i in range(d.P.n):
        players[d.player_get(i, 'dXSB')] += 1
        owners[d.player_get(i, 'dbBW')] += 1
    rows = collections.Counter()
    for r in range(d.E.n):
        if d.get(d.E, d.ef, r, 'toWX') > 0:
            rows[d.get(d.E, d.ef, r, 'dXSB')] += 1
    teams = []
    for t in range(K.n):
        rec = bytes(d.db[K.rec0 + t * K.rs:K.rec0 + (t + 1) * K.rs])
        runs = printable_runs(rec)
        tnum = t + 1
        pn = players.get(tnum, 0)
        rn = rows.get(t, 0)
        teams.append({
            'index': t, 'dXSB': tnum, 'band': classify(tnum),
            'name': runs[0] if runs else '', 'runs': runs,
            'players': pn, 'owner': owners.get(tnum, 0), 'rows': rn,
            'shell': bool(runs) and pn == 0 and rn == 0,          # named, but no players and no roster rows
            'nameless': not runs,                                  # no readable name at all
        })
    return teams, players, owners, rows

def band_summary(teams, ranges=BASELINE_RANGES):
    """Per baseline band: team counts, players/team over ACTIVE teams, rows. #6

    Active = at least one player on the team (empty shells would drag the
    min to 0 and are counted separately instead).
    """
    bands = []
    for name, lo, hi in ranges:
        inb = [t for t in teams if lo <= t['dXSB'] <= hi]
        active = [t['players'] for t in inb if t['players'] > 0]
        bands.append({
            'name': name, 'lo': lo, 'hi': hi,
            'teams': len(inb),
            'named': sum(1 for t in inb if t['name']),
            'active': len(active),
            'players': summarize(active),
            'rows': sum(t['rows'] for t in inb),
            'teams_with_rows': sum(1 for t in inb if t['rows'] > 0),
        })
    gaps = sorted({t['dXSB'] for t in teams if t['band'] is None})
    return bands, gaps

def report(slot, d, teams, players, owners, rows, bands, gaps):
    out = []
    a = out.append
    bbits = d.pf['dbBW'][3]
    a(f"slot={slot}  players(ubPc)={d.P.n}  roster_rows(eGlu)={d.E.n}  kOtt_records={d.tabs['kOtt'].n}")
    a(f"field widths: dXSB={d.pf['dXSB'][3]}b  dbBW={bbits}b (max value {2 ** bbits - 1})  toWX={d.ef['toWX'][3]}b")
    a(f"free agents (dXSB=0): {players.get(0, 0)} players")
    a("")
    a("== TABLES (52) ==")
    for T in d.tabs.values():
        a(f"{T.tag}  records={T.n} recsize={T.rs} fields=" + ' '.join(f'{f[0]}:{f[3]}' for f in T.fields))
    a("")
    a("== kOtt FULL RECORD DUMP (one sample team per baseline band; all printable runs) ==")
    sample = set(pick_sample_teams(range(d.tabs['kOtt'].n)))
    for t in teams:
        if t['index'] in sample:
            a(f"index={t['index']:4d} dXSB={t['dXSB']:4d} band={t['band'] or 'GAP'}  runs={t['runs']}")
    a("")
    a("== BAND SUMMARY ==")
    for b in bands:
        p = b['players']
        ps = 'none' if p is None else f"min={p['min']} avg={p['avg']:.1f} max={p['max']}"
        a(f"{b['name']:<24} dXSB {b['lo']}-{b['hi'] if b['hi'] < (1 << 30) else 99999}: teams={b['teams']:3d} named={b['named']:3d} "
          f"active={b['active']:3d} players/team {ps}  rows={b['rows']} teams_with_rows={b['teams_with_rows']}")
    a(f"teams outside every baseline range (gaps): {gaps}")
    a("")
    a("== TEAMS (per team index) ==")
    a("dXSB  band                      name                        players  owner(dbBW)  rows  flags")
    for t in teams:
        flags = []
        if t['shell']: flags.append('SHELL')
        if t['nameless']: flags.append('NO-NAME')
        a(f"{t['dXSB']:4d}  {t['band'] or 'GAP':<25} {t['name'][:25]:<25} {t['players']:7d} {t['owner']:12d} {t['rows']:5d}  {' '.join(flags)}")
    return '\n'.join(out)

def collect(slot, d):
    teams, players, owners, rows = team_table(d)
    bands, gaps = band_summary(teams)
    return teams, players, owners, rows, bands, gaps

def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if not args:
        sys.exit(__doc__)
    slot = os.path.realpath(args[0])
    if 'rostercustom4' in slot.lower():
        sys.exit('Refusing to open the Main slot (RosterCustom4).')
    missing = [f for f in ('DATA', 'INDEX', 'NAME') if not os.path.isfile(os.path.join(slot, f))]
    if missing:
        sys.exit(f'not a save slot folder (missing {", ".join(missing)}): {slot}')
    d, tmp = load_db(slot)
    try:
        teams, players, owners, rows, bands, gaps = collect(slot, d)
        print(report(os.path.basename(slot), d, teams, players, owners, rows, bands, gaps))
        if '--json' in sys.argv:
            js = sys.argv[sys.argv.index('--json') + 1]
            data = {
                'slot': os.path.basename(slot),
                'players_total': d.P.n, 'rows_total': d.E.n, 'kOtt_records': d.tabs['kOtt'].n,
                'free_agents': players.get(0, 0),
                'field_widths': {'dXSB': d.pf['dXSB'][3], 'dbBW': d.pf['dbBW'][3], 'toWX': d.ef['toWX'][3]},
                'tables': [{'tag': T.tag, 'records': T.n, 'recsize': T.rs,
                            'fields': [{'tag': f[0], 'type': f[1], 'off': f[2], 'bits': f[3]} for f in T.fields]}
                           for T in d.tabs.values()],
                'teams': teams, 'bands': bands, 'gaps': gaps,
            }
            json.dump(data, open(js, 'w'), indent=1, ensure_ascii=False)
            print(f'wrote {js}')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

if __name__ == '__main__':
    main()
