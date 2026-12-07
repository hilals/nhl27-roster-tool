"""Lines editor state: candidate players, the default line guess and the real line slots (issue #3: moved from ops.py).

Issue #10: the team id may be an NHL tri code or a team number (dXSB =
team0 + 1) of any line-editable league; lines are resolved through
lineup.Team(m, team0), which works for every league. Line writing is
restricted to the registry leagues that carry roster_rules (issue #12 / the
issue #51 spike: the 14 own-held leagues) - the cross-held classic /
national blocks are shared with other teams' players and the unplayable
leagues have no usable roster, so their lines stay read-only (see
docs/leagues.md, "Roster rules").
"""
import sync
import lineup
import leagues
from .common import G_, _label, _mark

SLOT_LABELS = {
    'PP1': ['Top (C)', 'Left (LD)', 'Centre (LW)', 'Right (RW)', 'Bottom (RD)'], 'PP2': ['Top (C)', 'Left (LD)', 'Centre (LW)', 'Right (RW)', 'Bottom (RD)'],
    'PP4A': ['Top (C)', 'Left (LW)', 'Right (RD)', 'Bottom (LD)'], 'PP4B': ['Top (C)', 'Left (LW)', 'Right (RD)', 'Bottom (LD)'],
    'PK1': ['Top (C)', 'Centre (LW)', 'Bottom left (LD)', 'Bottom right (RD)'], 'PK2': ['Top (C)', 'Centre (LW)', 'Bottom left (LD)', 'Bottom right (RD)'],
    'PK3': ['Top (C)', 'Centre (LW)', 'Bottom left (LD)', 'Bottom right (RD)'],
    'PM1': ['Top (C)', 'Bottom left (LD)', 'Bottom right (RD)'], 'PM2': ['Top (C)', 'Bottom left (LD)', 'Bottom right (RD)'], 'PM3': ['Top (C)', 'Bottom left (LD)', 'Bottom right (RD)'],
    'V41': ['Left (LW)', 'Right (C)', 'Bottom left (LD)', 'Bottom right (RD)'], 'V42': ['Left (LW)', 'Right (C)', 'Bottom left (LD)', 'Bottom right (RD)'],
    'V43': ['Left (LW)', 'Right (C)', 'Bottom left (LD)', 'Bottom right (RD)'],
    'V31': ['Left (LW)', 'Right (C)', 'Bottom (RD)'], 'V32': ['Left (LW)', 'Right (C)', 'Bottom (RD)'], 'V33': ['Left (LW)', 'Right (C)', 'Bottom (RD)'],
    'XA': ['Extra attacker 1', 'Extra attacker 2'], 'SO': ['Shooter 1', 'Shooter 2', 'Shooter 3', 'Shooter 4', 'Shooter 5']}

def resolve_team(team_id):
    """(team0, league) for a team id: an NHL tri code, or a team number
    (int or digit string, dXSB = team0 + 1) of any league (issue #10).

    Lines are editable for the leagues with roster rules (the club leagues)
    and, since issue 22, for the leagues whose roster rows hold players of
    other clubs (classic, national, PWHL: leagues.lines_from_rows). Those
    teams' lines are markers on their own rows, so writing them touches no
    other team; the slot players are read from the rows (lineup._who). The
    unplayable leagues and the "unknown" bucket stay rejected up front, for
    opening the lines editor as for writing.
    """
    if isinstance(team_id, str) and team_id in sync.TRI_TEAM0:
        return sync.TRI_TEAM0[team_id], leagues.league_of(sync.TRI_TEAM0[team_id] + 1)
    try:
        number = int(team_id)
    except (TypeError, ValueError):
        raise ValueError('the team id must be an NHL team code or a team number (a whole number), got %r' % (team_id,))
    lg = leagues.league_of(number)
    if lg is None or lg.key == 'unknown':
        raise ValueError('team number %d belongs to no league (the registry "unknown" bucket), so its lines cannot be edited' % number)
    if not lg.playable:
        raise ValueError('lines of %s are read-only: the game cannot use that league' % lg.name)
    if not leagues.lines_editable(lg):
        raise ValueError("lines of %s can't be edited here" % lg.name)
    return leagues.team0_of(number), lg

def _one_team_index(m, t0):
    """Single-team version of model._roster_index() for team0 t0 (issue #10):
    (rows, occ, norow, on, slots). _roster_index() is NHL-only (it builds
    blocks for t in range(32)); this mirrors its semantics for one block of
    any league so non-NHL lines_state needs no NHL state: the team's roster
    rows, row -> occupants (a player's rows count wherever they sit, the
    cross-held case included), team players without any row, the dressed
    on-flag (one-bit index 66) and the slot columns."""
    d = m.d; E = d.E
    bits = [f[0] for f in E.fields if f[3] == 1]
    on = bits[66]
    rows = [r for r in range(E.n) if d.get(E, d.ef, r, 'dXSB') == t0 and d.get(E, d.ef, r, 'toWX') > 0]
    occ = {}; norow = []
    for i in range(d.P.n):
        if d.player_get(i, 'dXSB') != t0 + 1:
            continue
        rs = [r for r in d.roster_row(i) if d.get(E, d.ef, r, 'toWX') > 0]
        if not rs:
            norow.append(i)
        for r in rs:
            occ.setdefault(r, []).append(i)
    return rows, occ, norow, on, [b for b in bits if b != on]

def _team_lines_state(m, t0, rules):
    """One non-NHL team's players + health under `rules` (issue #10): the
    same shape as model._team_state without the NHL index - players (summary
    + row / dressed / slots / group, in the team's eGlu row order) and the
    league-named issues from tool/leagues.py (issue #12)."""
    rows, occ, norow, on, slots = _one_team_index(m, t0)
    d = m.d; E = d.E
    players = []; empty = 0
    for r in rows:
        ps = occ.get(r) or []
        if not ps:
            empty += 1
            continue
        for p in ps:
            s = m.summary(p)
            s['row'] = r
            s['dressed'] = bool(d.get(E, d.ef, r, on))
            s['slots'] = sum(d.get(E, d.ef, r, b) for b in slots)
            s['group'] = 'G' if s['pos'] == 'G' else ('D' if s['pos'] in ('LD', 'RD') else 'F')
            players.append(s)
    dsk = sum(1 for s in players if s['dressed'] and s['group'] != 'G')
    dg = sum(1 for s in players if s['dressed'] and s['group'] == 'G')
    nr = [m.summary(i) for i in norow]
    issues = leagues.health_issues(rules, dsk, dg, empty,
                                   [x['first'] + ' ' + x['last'] for x in nr], len(players))
    return players, dsk, dg, issues, nr

def lines_state(m, team_id):
    """Candidate players for the lines editor and a default 12F/6D/2G guess from the dressed rows.

    `team_id` = an NHL tri code (the pre-issue-10 call shape: the NHL branch
    keeps running model._roster_index / _team_state byte for byte) or a team
    number (int or digit string) of any other line-editable league
    (issue #10): the other branch mirrors _roster_index for the one team
    block and checks the health against the league's roster rules from
    tool/leagues.py (issue #12). Additive payload keys: league,
    line_editable, auto (the ovr/position guess before the real slots
    overwrite it - the non-NHL Auto-fill button, issue #10) and, for the
    non-NHL leagues, name (the kOtt club name)."""
    t0, lg = resolve_team(team_id)
    if lg.key == 'nhl':
        idx = m._roster_index()
        players, dsk, dg, issues, nr = m._team_state(t0, idx)
    elif lg.lines_from_rows:
        # issue 22: the players on the team's rows (a national team's NHL players), not the players whose club it is
        import leagueteams
        r = leagueteams.roster_for(m, t0 + 1)
        players, dsk, dg, issues, nr = r['players'], r['dressed_skaters'], r['dressed_goalies'], [], []
    else:
        players, dsk, dg, issues, nr = _team_lines_state(m, t0, lg.roster_rules)
    ov = lambda s: s.get('ovr', 0)
    dr = [s for s in players if s['dressed']]
    def top(pos, n, pool):
        c = sorted([s for s in pool if s['pos'] == pos], key=lambda s: -ov(s)); return c[:n]
    F = [s for s in dr if s['group'] == 'F']; Dd = [s for s in dr if s['group'] == 'D']; Gd = sorted([s for s in dr if s['group'] == 'G'], key=lambda s: -ov(s))
    Cs = top('C', 4, F); LWs = top('LW', 4, F); RWs = top('RW', 4, F)
    rest = [s for s in F if s not in Cs + LWs + RWs]
    def fill(lst, n, pos_pref):
        lst = list(lst)
        while len(lst) < n and rest: lst.append(rest.pop(0))
        return lst
    Cs = fill(Cs, 4, 'C'); LWs = fill(LWs, 4, 'LW'); RWs = fill(RWs, 4, 'RW')
    Fo = []
    for k in range(4):
        for L in (LWs, Cs, RWs): Fo.append(L[k]['id'] if k < len(L) else None)
    LDs = sorted([s for s in Dd if s['pos'] == 'LD'], key=lambda s: -ov(s)); RDs = sorted([s for s in Dd if s['pos'] == 'RD'], key=lambda s: -ov(s))
    Do = []
    for k in range(3): Do += [LDs[k]['id'] if k < len(LDs) else None, RDs[k]['id'] if k < len(RDs) else None]
    def uniq(lst, grp, n):
        seen = set(); out = []
        for x in lst:
            out.append(x if x is not None and x not in seen else None)
            if x is not None: seen.add(x)
        extra = [s['id'] for s in sorted((s for s in players if s['group'] == grp), key=lambda s: (not s['dressed'], -ov(s))) if s['id'] not in seen]
        return [x if x is not None else (extra.pop(0) if extra else None) for x in out][:n] + [None] * max(0, n - len(out))
    Fo = uniq(Fo, 'F', 12); Do = uniq(Do, 'D', 6); Go = uniq([s['id'] for s in Gd[:2]] + [None] * (2 - len(Gd[:2])), 'G', 2)
    auto = {'F': Fo, 'D': Do, 'G': Go}   # the ovr/position guess (issue #10 Auto-fill button); `real` below overrides the guess with the roster's own lines
    # The forwards and goalies are read from the roster's real line slots; only the defence pairs are still a guess.
    real = None; allr = None
    try: real = lineup.read_lines(m, t0); allr = lineup.read_all(m, t0)
    except Exception: real = None
    try: problem = '' if real else lineup.explain_unreadable(m, t0)
    except Exception: problem = ''
    if real: Fo, Do, Go = real['F'], real['D'], real['G']
    modes = [{'key': k, 'label': lineup.MODE[k][0], 'slots': SLOT_LABELS[k], 'values': allr[k]} for k in lineup.MODE_ORDER if k not in ('EVF', 'EVD')] if (real and allr) else None
    out = {'team': team_id if lg.key == 'nhl' else t0 + 1, 'league': lg.key, 'line_editable': True,
           'players': [{'id': s['id'], 'name': s['first'] + ' ' + s['last'] + (' (%s)' % s['club'] if s.get('club') and lg.lines_from_rows else ''), 'pos': s['pos'], 'ovr': s.get('ovr'), 'group': s['group'], 'dressed': s['dressed'], 'hand': 'R' if m.d.player_get(s['id'], 'GRkp') == 1 else 'L'} for s in players],
           'default': {'F': Fo, 'D': Do, 'G': Go}, 'issues': issues, 'real_lines': bool(real), 'lines_problem': problem, 'modes': modes,
           'auto': auto}
    if lg.key != 'nhl':
        out['name'] = m.club_name(t0 + 1)
    return out

def _readable_check(s):
    """One lineup.check_team finding in plain words ('column EfuP held 2x' -> 'Line 2 centre is held by 2 players')."""
    import re
    g = re.match(r'column (\w+) held (\d+)x$', s)
    if g:
        n = int(g.group(2))
        return '%s is held by %s' % (lineup.slot_name(g.group(1)), 'nobody' if n == 0 else '%d players' % n)
    g = re.match(r'(\d+) dressed rows$', s)
    return '%s players would be dressed instead of 20' % g.group(1) if g else s

def set_lines(m, team_id, F, D, G, special=None):
    """Write F (12) / D (6) / G (2) as the team's dressed lineup plus any
    special lines (issue #10: `team_id` = an NHL tri code or a team number of
    any line-editable league - resolve_team rejects the read-only leagues
    before anything is touched). Every pre-save check runs before the first
    write: the counts, a player picked in two or more slots (named, so the
    UI says exactly what is wrong), the position group of every pick, and
    afterwards that every slot column is still held exactly once
    (lineup.check_team)."""
    t0, lg = resolve_team(team_id)
    if any(x is None for x in list(F) + list(D) + list(G)):
        raise ValueError('not enough players with an NHL roster row to fill 12 forwards, 6 defencemen and 2 goalies (this team has too few rows)'
                         if lg.key == 'nhl' else
                         'not enough players with a roster row to fill 12 forwards, 6 defencemen and 2 goalies (this team has too few rows)')
    F, D, G = [int(x) for x in F], [int(x) for x in D], [int(x) for x in G]
    if len(F) != 12 or len(D) != 6 or len(G) != 2: raise ValueError('pick 12 different forwards, 6 defencemen and 2 goalies')
    if len(set(F + D + G)) != 20:
        seen, dup = set(), []
        for i in F + D + G:
            if i in seen and i not in dup: dup.append(i)
            seen.add(i)
        raise ValueError('the same player is picked in two or more slots: ' + ', '.join(_label(m, i) for i in dup))
    for ids, grp in ((F, 'F'), (D, 'D'), (G, 'G')):
        for i in ids:
            if G_(m.summary(i)['pos']) != grp: raise ValueError(_label(m, i) + ' is in the wrong group')
    if special:
        special = {k: [None if x in (None, '') else int(x) for x in v] for k, v in special.items() if k in lineup.MODE and k not in ('EVF', 'EVD')}
    # Write, check, and on any failure put every byte back: a refused lineup must not leave half-written
    # line spots in the open roster (it did: two failed Fix lines on OTT left 300 changed fields behind).
    was = lineup.explain_unreadable(m, t0)
    j = getattr(m.d, 'journal', None); mk = j.mark() if j is not None else None
    snap = bytes(m.d.db) if mk is None else None
    try:
        if lg.lines_from_rows:
            # issue 22: these teams' rows hold players of other clubs, so the statistical fallback of set_lineup
            # (which deals the team's bundles by column statistics) must not run: write the exact lines or nothing
            if lineup.set_all(m, t0, F, D, G, special, log=lambda s: None) is None:
                raise ValueError(("this team's line spots are mixed up in the roster, so its lines can't be set. " + was) if was else
                                 "a picked player doesn't hold exactly one roster row on this team, so its lines can't be set")
        else:
            lineup.set_lineup(m, t0, F, D, G, log=lambda s: None, special=special)
        bad = lineup.check_team(m, t0)
        if bad:
            raise ValueError(("this team's line spots are mixed up in the roster, so its lines can't be set. " + was) if was else
                             'the new lines would leave line spots mixed up: ' + '; '.join(_readable_check(b) for b in bad[:3]))
    except Exception:
        if mk is not None: j.rollback_to(mk)
        else: m.d.db[:] = snap
        m.d._maps = None
        raise
    # str() on the NHL side: callers may pass a team number (the #11 repair
    # does) as well as a tri code, and the label is only ever used in strings
    label = str(team_id) if lg.key == 'nhl' else str(t0 + 1)
    _mark(m, F + D + G, 'Lines ' + label, 'dressed lineup changed')
    return f'{label} lines set: {len(F)} F, {len(D)} D, {len(G)} G dressed.'
