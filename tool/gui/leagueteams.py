"""League team listings for the Teams tab (issue #8, plan item 08).

Read-only. For a non-NHL league this produces one entry per team NUMBER in
the league's registry band (tool/leagues.py is the source of truth), empty
shells included, counting the same things model._roster_index() counts for
the NHL (rows with toWX > 0, the dressed flag at one-bit index 66).

The NHL path is deliberately NOT routed through here: model.teams() keeps its
own code path for league='nhl', so NHL output and cost are untouched by this
module (issue #8).
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, TOOL)
from leagues import LEAGUES, RosterRules, health_issues, league_of, lines_editable  # noqa: E402  registry (issue #7) is the source of truth; rules (issue #12)
from sync import TEAM_NAME  # noqa: E402  team0 -> NHL tri code, for the club column of shared-row pages

#: Leagues whose roster rows are shared with players of other clubs (issue 19
#: follow-up): a national team's roster is eGlu rows pointing at players whose
#: own dXSB is another club (320 Canada holds 28 rows of Crosby, McDavid ...),
#: the classic and PWHL bands work the same way. Their pages are built from the
#: team's own roster rows, not from own players; club leagues keep the
#: own-player code path untouched.
SHARED_ROW_LEAGUES = ('national', 'classic', 'pwhl')

# Keys the GUI accepts as the ?league= value: the registry keys minus the
# explicit "unknown" bucket. "unknown" classifies team numbers that belong to
# no league (issue 06), so it must never be offered or accepted as a league
# (issue #8) - the route whitelists against this list and 400s anything else.
KNOWN_KEYS = [key for key in LEAGUES if key != 'unknown']

#: Explicit "no rules" value for the `rules` parameter (issue #12): a caller
#: that wants the pure listings without any health checks passes it instead of
#: a rule set. The issue #51 spike script uses it: its stub model has no
#: ratings (summary() is a deliberate trap), and its Teams-tab cross-check
#: compares the counts only.
NO_RULES = RosterRules(league='', name='', dressed_skaters=None, dressed_goalies=None)


def league_list():
    """Payload of GET /api/leagues: one entry per browsable league, in registry order.

    Entries carry key, name, tier, playable, team_count (teams in the band,
    shells included), the registry notes (the UI shows them as a banner for
    unplayable / empty leagues) and line_editable (issue #10: whether the
    lines editor can open for this league's teams - the leagues that carry
    roster_rules in the registry). The "unknown" bucket is left out on
    purpose, and so is any league whose band is empty (issue 19: NHL 27 has
    no Top Prospects teams and the old circuit_9 numbers lost their names;
    the keys stay in the registry for callers that reference them by name,
    but the Teams-tab list and the Players-tab league filter hide them -
    there is nothing to browse).
    """
    out = []
    for key in KNOWN_KEYS:
        lg = LEAGUES[key]
        count = sum(hi - lo + 1 for lo, hi in lg.team_numbers)
        if not count:
            continue                        # empty band: nothing to browse (issue 19)
        out.append({'key': key, 'name': lg.name, 'tier': lg.tier, 'playable': lg.playable,
                    'team_count': count,
                    'notes': lg.notes,
                    'line_editable': lg.roster_rules is not None})
    return out


def _row_players(d):
    """(k2w, w2p) for the shared-row leagues (issue 19 follow-up): k2w inverts
    the cached d.maps() w2k (row key -> wBIz) and w2p maps a wBIz to the player
    ids carrying it, so a roster row resolves to its players without walking
    every player's roster_row(). w2p is built over d.P.rec_cnt, not d.P.n: the
    records past the table's record count are leftovers with broken names (on
    the RC1 copy 4355 of them, first name a control character, last name empty)
    and must never land on a page or in a count (issue 19 follow-up). Built
    once per call, never cached on the model: every edit path resets d._maps,
    and a stale inverse would name the wrong players."""
    w2k, _ = d.maps()
    k2w = {k: w for w, ks in w2k.items() for k in ks}
    w2p = {}
    for i in range(d.P.rec_cnt):
        w2p.setdefault(d.player_get(i, 'wBIz'), []).append(i)
    return k2w, w2p


def _shared_roster(model, lg, number, t0, rules, on, slots):
    """Page for a league whose roster rows are shared with players of other
    clubs (issue 19 follow-up): built from the team's own eGlu rows (dXSB ==
    t0, toWX > 0), each row resolved through the inverted maps (row key ->
    wBIz -> player ids), so a national team lists the club players its rows
    hold. Each entry is the player's summary plus row, dressed, slots, group
    and his own club (NHL tri for teams 1-32, club name above that, '' for a
    free agent). Players past d.P.rec_cnt are leftovers and never reach a page
    or a count (_row_players). The dressed counts are per row, not per entry,
    so a team never shows more dressed players than it has rows. A row whose
    key resolves to wBIz 0 (the no-game-id bucket) counts as empty, exactly
    like a row with no player: no entry, and no dressed count even with the
    dressed bit set. info_only (no roster rules), line_editable from the
    registry (True for these leagues since issue 22: their lines are read and
    written on the team's own rows), from_rows marks the page for the UI (club
    in brackets), and the notes say where the roster comes from."""
    d = model.d
    E, ef = d.E, d.ef
    k2w, w2p = _row_players(d)
    players, row_of = [], {}
    for r in range(E.n):
        if d.get(E, ef, r, 'dXSB') != t0 or d.get(E, ef, r, 'toWX') <= 0:
            continue
        w = k2w.get(d.get(E, ef, r, 'XSWT'))
        if w == 0:
            continue        # wBIz 0 is the "no game id" bucket (4109 players on the RC1 copy:
                            # free agents and the Liiga-club players 195-197): the row cannot
                            # name one of them, so it counts as empty - no entry, no dressed
                            # count, even with the dressed bit set (issue 19 follow-up)
        for i in w2p.get(w, ()):
            s = model.summary(i)
            s['row'] = r
            s['dressed'] = bool(d.get(E, ef, r, on))
            s['slots'] = sum(d.get(E, ef, r, b) for b in slots)
            s['group'] = 'G' if s['pos'] == 'G' else ('D' if s['pos'] in ('LD', 'RD') else 'F')
            own = d.player_get(i, 'dXSB')
            s['club'] = TEAM_NAME[own - 1] if 1 <= own <= 32 else (model.club_name(own) if own else '')
            players.append(s)
            row_of.setdefault(r, []).append(s)
    order = {'F': 0, 'D': 1, 'G': 2}
    players.sort(key=lambda s: (order[s['group']], not s['dressed'], -s.get('ovr', 0)))
    junior = None
    if lg.key == 'national':
        from ops import national    # issue 23: a World Juniors team marks the players too old for the next one
        if national.is_junior(model, [s['id'] for s in players]):
            junior = {'year': national.JUNIOR_YEAR, 'born_from': national.BORN_FROM}
            for s in players:
                s['born'] = national.born(model, s['id'])
                s['too_old'] = s['born'] < national.BORN_FROM
    dsk = dg = 0
    for es in row_of.values():            # dressed counts per row, not per entry
        if es[0]['dressed']:
            if es[0]['group'] == 'G':
                dg += 1
            else:
                dsk += 1
    issues = []
    if rules is not None:
        empty = sum(1 for r in range(E.n)
                    if d.get(E, ef, r, 'dXSB') == t0 and d.get(E, ef, r, 'toWX') > 0 and r not in row_of)
        issues = health_issues(rules, dsk, dg, empty, [], len(players))
    return {'team': str(number), 'players': players, 'not_dressable': [],
            'dressed_skaters': dsk, 'dressed_goalies': dg, 'issues': issues, 'info_only': True,
            'line_editable': lines_editable(lg), 'from_rows': True,   # issue 22: lines editable from the rows
            'junior': junior, 'can_replace': True,                     # issue 23: Replace players on this team
            'notes': ["The roster is read from the team's roster rows; each player's club is shown in brackets."]}


def league_teams(model, league_key, rules=None):
    """One entry per team number of `league_key` (team-number ascending, shells
    included), for a loaded Model. Read-only.

    Entry keys: team (the team number as a string - the UI identifies teams by
    strings), number, name (kOtt via model.club_name), players (players with
    dXSB == number; for the shared-row leagues - national, classic, PWHL - the
    distinct players on the team's roster rows, issue 19 follow-up),
    roster_rows (eGlu rows with dXSB == number-1 and toWX > 0),
    roster (players who have a roster row), dressed (roster rows with the
    dressed flag), issues and info_only (True: the listing cannot edit lines,
    whatever the issues say).

    `rules` is the league's roster rules (issue #12, plan item 12): None (the
    default) uses the league's own rules from the tool/leagues.py registry,
    which is None for the rule-less leagues (classic, national, chel,
    circuit, circuit_9) - those keep issues == [] (info only, no false
    problems, no invented limits). NO_RULES turns the health checks off
    entirely for a caller that only wants the counts (issue #12). A league
    with rules gets the same checks as the NHL page: dressed skaters /
    goalies against the rule values (the messages name the league), empty
    roster rows, and team players without a roster row.

    Only players and rows of the asked league are scanned (roster_row() is
    called for league players only), so this cannot slow down the NHL path.
    Raises ValueError for any key outside KNOWN_KEYS (the route turns that
    into a 400 with a clear message).
    """
    if league_key not in KNOWN_KEYS:
        raise ValueError(f'unknown league {league_key!r}; known keys: {", ".join(KNOWN_KEYS)}')
    lg = LEAGUES[league_key]
    if rules is NO_RULES:  # the caller opted out of the health checks (issue #12)
        rules = None
    elif rules is None:
        rules = lg.roster_rules  # the registry default; None for the rule-less leagues
    d = model.d
    E, ef = d.E, d.ef
    bits = [f[0] for f in E.fields if f[3] == 1]
    on = bits[66]  # dressed flag: same derivation as model._roster_index (lineup.py reads one-bit index 66)
    band0 = set()
    for lo, hi in lg.team_numbers:
        band0.update(range(lo - 1, hi))  # team0 = team number - 1
    rows_by, dressed_by, team_rows = {}, {}, {}
    for r in range(E.n):
        t0 = d.get(E, ef, r, 'dXSB')
        if t0 in band0 and d.get(E, ef, r, 'toWX') > 0:
            rows_by[t0] = rows_by.get(t0, 0) + 1
            team_rows.setdefault(t0, []).append(r)
            if d.get(E, ef, r, on):
                dressed_by[t0] = dressed_by.get(t0, 0) + 1
    players_by, roster_by, norow_by = {}, {}, {}
    occ = {} if rules is not None else None  # row -> league players on it (row-based, like model._roster_index)
    for i in range(d.P.n):
        t = d.player_get(i, 'dXSB')
        if not lg.has(t):
            continue
        t0 = t - 1
        players_by[t] = players_by.get(t, 0) + 1
        rs = [r for r in d.roster_row(i) if d.get(E, ef, r, 'toWX') > 0]
        if rs:
            roster_by[t] = roster_by.get(t, 0) + 1
            if occ is not None:
                for r in rs:
                    if d.get(E, ef, r, 'dXSB') == t0:
                        occ.setdefault(r, []).append(i)
        else:
            norow_by.setdefault(t, []).append(i)
    # issue 19 follow-up: the shared-row leagues count the players on the team's
    # rows (the rows hold players of other clubs), built once for the whole call
    shared = lg.key in SHARED_ROW_LEAGUES
    k2w = w2p = None
    if shared:
        k2w, w2p = _row_players(d)
    pos_of = {}
    def pos(i):  # positions are looked up once per player (the rule checks need skater/goalie)
        if i not in pos_of:
            pos_of[i] = model.summary(i)['pos']
        return pos_of[i]
    out = []
    for lo, hi in lg.team_numbers:
        for number in range(lo, hi + 1):
            t0 = number - 1
            issues = []
            if rules is not None:
                dsk = dg = 0
                for r in team_rows.get(t0, ()):
                    if not d.get(E, ef, r, on):
                        continue
                    for i in occ.get(r, ()):
                        if pos(i) == 'G':
                            dg += 1
                        else:
                            dsk += 1
                empty = sum(1 for r in team_rows.get(t0, ()) if not occ.get(r))
                names = []
                for i in norow_by.get(number, ()):
                    s = model.summary(i)
                    names.append(s['first'] + ' ' + s['last'])
                issues = health_issues(rules, dsk, dg, empty, names, roster_by.get(number, 0))
            out.append({'team': str(number), 'number': number,
                        'name': model.club_name(number),
                        'players': len({i for r in team_rows.get(t0, ())
                                        for w in [k2w.get(d.get(E, ef, r, 'XSWT'))]
                                        if w for i in w2p.get(w, ())}) if shared
                                   else players_by.get(number, 0),
                        'roster_rows': rows_by.get(t0, 0),
                        'roster': roster_by.get(number, 0),
                        'dressed': dressed_by.get(t0, 0),
                        'issues': issues, 'info_only': True})
    return out


def roster_for(model, number, rules=None):
    """Roster payload for one non-NHL team number (issue #9, plan item 09).

    Same keys as model.team() (team, players, not_dressable, dressed_skaters,
    dressed_goalies, issues) with team = the number as a string and
    info_only = True (plus line_editable, issue #10: whether the lines
    editor can open for this team - True for the leagues that carry
    roster_rules, the 14 own-held leagues). `rules` (issue #12, plan item 12):
    None (the default) uses the league's own rules from the tool/leagues.py
    registry; a league without rules keeps issues == [] (info only - no false
    problems, no invented limits); NO_RULES turns the checks off entirely.

    A player is on the roster when he holds a row of this team (eGlu dXSB =
    number - 1, toWX > 0 - the same predicate league_teams() counts, so the
    page agrees with the Teams list); each such row yields one entry:
    model.summary plus row, dressed (the same one-bit index 66 as
    model._roster_index), slots (count of set slot columns) and group
    (G / D for LD,RD / F). Team players without such a row go to
    not_dressable. Players are sorted exactly like the NHL page (F, D, G,
    dressed first, then overall descending).

    The shared-row leagues (SHARED_ROW_LEAGUES: national, classic, PWHL) are
    the exception: their rows hold players of other clubs, so the page is
    built from the team's own rows instead - see _shared_roster.
    """
    lg = league_of(number)
    if rules is NO_RULES:  # the caller opted out of the health checks (issue #12)
        rules = None
    elif rules is None:
        rules = lg.roster_rules if lg is not None else None
    d = model.d
    E, ef = d.E, d.ef
    bits = [f[0] for f in E.fields if f[3] == 1]
    on = bits[66]          # dressed flag: same derivation as model._roster_index
    slots = [b for b in bits if b != on]
    t0 = number - 1
    if lg is not None and lg.key in SHARED_ROW_LEAGUES:
        return _shared_roster(model, lg, number, t0, rules, on, slots)   # issue 19 follow-up: rows, not own players
    players, norow = [], []
    used_rows = set()
    for i in range(d.P.n):
        if d.player_get(i, 'dXSB') != number:
            continue
        rs = [r for r in d.roster_row(i) if d.get(E, ef, r, 'dXSB') == t0 and d.get(E, ef, r, 'toWX') > 0]
        if not rs:
            norow.append(model.summary(i))
            continue
        used_rows.update(rs)
        for r in rs:
            s = model.summary(i)
            s['row'] = r
            s['dressed'] = bool(d.get(E, ef, r, on))
            s['slots'] = sum(d.get(E, ef, r, b) for b in slots)
            s['group'] = 'G' if s['pos'] == 'G' else ('D' if s['pos'] in ('LD', 'RD') else 'F')
            players.append(s)
    order = {'F': 0, 'D': 1, 'G': 2}
    players.sort(key=lambda s: (order[s['group']], not s['dressed'], -s.get('ovr', 0)))
    dsk = sum(1 for s in players if s['dressed'] and s['group'] != 'G')
    dg = sum(1 for s in players if s['dressed'] and s['group'] == 'G')
    issues = []
    if rules is not None:
        empty = 0
        for r in range(E.n):
            if d.get(E, ef, r, 'dXSB') == t0 and d.get(E, ef, r, 'toWX') > 0 and r not in used_rows:
                empty += 1  # a roster row of this team with no own player on it
        names = [s['first'] + ' ' + s['last'] for s in norow]
        issues = health_issues(rules, dsk, dg, empty, names, len(players))
    return {'team': str(number), 'players': players, 'not_dressable': norow,
            'dressed_skaters': dsk, 'dressed_goalies': dg, 'issues': issues, 'info_only': True,
            'line_editable': bool(lg is not None and lg.roster_rules is not None)}
