"""Pure core of the AHL roster sync (issue #19).

`plan(m, teams)` is a function of (model state, [SrcTeam]) only - no file I/O,
no network - so the tests run it against the synthetic fixture (tests/synthetic_db.py)
and the GUI / apply path feed it the real AhlSource.fetch_teams() output.

What the plan produces (and what a change set expresses, kinds add / move / note
per the issue #17 contract in sources/base.py):

- adds: a source player nobody in the save matches -> create him on his source
  team with the signed-off #21 policy ratings (ratings_policy.for_new_player);
  he is also listed in `unmatched` so the user checks the creation is the right
  person (a sync never silently invents players);
- moves: a matched player who is on another team / the free agents -> move him
  to his source team (the issue #13 move engine). A save player on an in-file
  team who appears in no source section is left in place with a note, never
  released: a release backfills his row with another unlisted free agent, so
  the next sync would flip the two back and forth. An incoming listed player
  still displaces him through the move engine;
- notes: a source team that maps to no in-game club (its players go to
  `unmatched`, never created), and a player listed on two source sections
  (mid-season trade in the file: the first listing wins, the established
  ahl_apply.Ahl.plan rule);
- unmatched: everything above that needs the user's eye.

Team mapping: a source section name is the source-side club name; the in-game
club is GAME_NAME.get(name, name) (Bridgeport -> Hamilton) and is looked up
against the kOtt club names of every team in the save (for this source that
lands in the AHL band, team numbers 37-68, tool/leagues.py - but the core is
generic, so a player can also be matched from one affiliation to another).
Matching is ahl_match.AhlMatcher (name splits, first-name aliases, birth-year
and position-group guards).
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))   # tool/

import leagues
import sync
import ratings_policy
from ahl_match import GAME_NAME, AhlMatcher
from dfo_match import norm

from . import base, links

# team numbers the game knows (NHL 1-32, AHL 37-68, ECHL 69-96, then the
# CHL / European / national ranges; anything above the kOtt table simply has
# no club name and can never match)
_TEAM_NUMBERS = range(0, 256)


def _team0_of(m, src_name, league='ahl'):
    """The team0 index of the in-game club a source section names, or None when
    no club in the save carries that (GAME_NAME-bridged) name.

    When `league` is given and has defined team number bands (tool/leagues.py),
    search that league's teams first to prevent city-name collisions (e.g. NHL
    Colorado Avalanche vs AHL Colorado Eagles, both named 'Colorado'). If not
    found within the target league, search the remaining team bands."""
    lg = leagues.LEAGUES.get(league)
    if lg and lg.team_numbers:
        league_t0s = [t0 for lo, hi in lg.team_numbers for t0 in range(lo - 1, hi)]
        other_t0s = [t0 for t0 in _TEAM_NUMBERS if t0 not in league_t0s]
        search_order = league_t0s + other_t0s
    else:
        search_order = list(_TEAM_NUMBERS)

    want = norm(src_name)
    for t0 in search_order:
        n = m.club_name(t0 + 1)
        if n and norm(n) == want:
            return t0
    alt = GAME_NAME.get(src_name)
    if alt:
        want_alt = norm(alt)
        for t0 in search_order:
            n = m.club_name(t0 + 1)
            if n and norm(n) == want_alt:
                return t0
    return None


def _where(m, number):
    """Display name of a team number (1-based dXSB), for human details."""
    if number == 0:
        return 'the free agents'
    if 1 <= number <= 32:
        return sync.TEAM_NAME.get(number - 1, 'team %d' % number)
    return m.club_name(number) or 'team %d' % number


def plan(m, teams, source_key='ahl', league='ahl'):
    """The full sync plan for (model state, source teams) - pure, see the module
    docstring. -> {'keep', 'covered', 'moves', 'adds', 'notes', 'unmatched'}
    where `keep` is {team0: set of player ids the source lists on that team}
    (the apply path must never displace them when making room).
    `source_key` selects the search-and-link table consulted as a first-pass
    override before the name matcher (issue #20, sources/links.py);
    `league` selects the #21 policy base table for players the plan creates
    (issue #22: the manual league sources reuse this core with their own
    league key - unknown keys fall back to the 'other' table)."""
    d = m.d
    am = AhlMatcher(m)
    keep, covered, seen_on = {}, {}, {}
    notes, moves, adds, unmatched = [], [], [], []
    for t in teams:
        t0 = _team0_of(m, t.name, league=league)
        if t0 is None:
            notes.append({'team': t.name, 'text': "team '%s' is not in the save (no club with that name) - its listed players need manual action" % t.name})
            for p in t.roster:
                unmatched.append({'team': t.name, 'name': p.name, 'pos': p.pos, 'detail': 'the team itself is not in the save'})
            continue
        covered.setdefault(t0, t.name)
        for p in t.roster:
            i = links.linked_player_id(m, source_key, p.name)   # user's search-and-link choice wins (issue #20)
            if i is None:
                i = am.find(p.name, p.pos, p.dob)
            if i is not None and i in seen_on:
                notes.append({'team': t.name, 'player': p.name, 'id': i,
                              'text': '%s is listed on both %s and %s; kept on %s (first listing wins - a mid-season trade in the file?)' % (p.name, seen_on[i], t.name, seen_on[i])})
                continue
            if i is None:
                r = ratings_policy.for_new_player(p, league, m)
                adds.append({'team': t.name, 't0': t0, 'name': p.name, 'pos': p.pos, 'src': p,
                             'rating': r,
                             'detail': 'not in the save - will be created on %s (overall %d, role %d, potential %s, %s)' % (t.name, r['ovr'], r['role'], r['pot'], r['from'])})
                unmatched.append({'team': t.name, 'name': p.name, 'pos': p.pos,
                                  'detail': 'not in the save - created with policy ratings; check the result'})
                continue
            seen_on[i] = t.name
            keep.setdefault(t0, set()).add(i)
            cur = d.player_get(i, 'dXSB')
            if cur == t0 + 1:
                continue
            tgt = m.club_name(t0 + 1) or t.name
            if cur == 0:
                moves.append({'id': i, 'name': p.name, 'pos': p.pos, 'team': tgt, 'to': t0 + 1,
                              'detail': 'free agent -> %s' % tgt})
            else:
                moves.append({'id': i, 'name': p.name, 'pos': p.pos, 'team': tgt, 'to': t0 + 1,
                              'detail': '%s -> %s' % (_where(m, cur), tgt)})
    # a save player on an in-file team who appears in no source section: the
    # file does not carry him, but he is NEVER released to the free agents here.
    # Releasing hands his roster row to a spare free agent who is not in the file
    # either, so the next sync would release that filler and put the first player
    # back, forever (each Apply flipped the same players). An incoming listed
    # player still displaces an unlisted one through the move engine (the
    # unlisted are the candidates; the listed are in `keep`), so a team ends up
    # right wherever the file has someone to bring in. The rest stay, with a note.
    for t0, tname in covered.items():
        for i in range(d.P.n):
            if not m.names[i][1] or i in seen_on or d.player_get(i, 'dXSB') != t0 + 1:
                continue
            owner = d.player_get(i, 'dbBW')
            name = m.names[i][0] + ' ' + m.names[i][1]
            if 1 <= owner <= 32:     # owned by an NHL club: a veteran or prospect parked on the farm (fix-transfers-multi-team-rows)
                notes.append({'team': tname, 'player': name, 'id': i, 'unlisted': True,   # issue #122: real-roster check offers a release
                              'text': '%s is owned by %s but is not listed in the file, so he is left on %s; move him to %s if he belongs with the NHL club' % (
                                  name, _where(m, owner), m.club_name(t0 + 1) or tname, _where(m, owner))})
                continue
            notes.append({'team': tname, 'player': name, 'id': i,
                          'text': '%s is not listed in the file, so he is left on %s unless a listed player needs his roster row' % (
                              name, m.club_name(t0 + 1) or tname)})
    return {'keep': keep, 'covered': covered, 'moves': moves, 'adds': adds, 'notes': notes, 'unmatched': unmatched}


def changeset(m, teams, as_of='', source_key='ahl', league='ahl'):
    """The plan as an issue #17 ChangeSet (kinds add / move / note; the #17
    contract expresses everything this sync needs). `source_key` / `league`
    are stamped on the change set for the journal and UI (issue #22: the
    manual league sources reuse this core with their own keys)."""
    p = plan(m, teams, source_key=source_key, league=league)
    cs = base.ChangeSet(source=source_key, league=league, as_of=as_of)
    for mv in p['moves']:
        cs.changes.append(base.Change('move', mv['team'], mv['name'], mv['id'], mv['detail']))
    for a in p['adds']:
        cs.changes.append(base.Change('add', a['team'], a['name'], None, a['detail']))
    for n in p['notes']:
        cs.changes.append(base.Change('note', n['team'], n.get('player', ''), n.get('id'), n['text']))
    cs.unmatched = list(p['unmatched'])
    return cs
