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
    where `keep` is {team0: set of player ids that must stay on that team: the ones the source lists there, plus real
    NHL players parked there (after a real-roster check)}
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
    real = getattr(m, '_real', None) or {}     # {player id: NHL tri} from the real-roster check, when one has run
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
                twin = _same_name_in_save(m, p.name)
                if twin is not None:
                    # create() refuses a name that is already in the save, so this could never be applied. The matcher did
                    # not take him (another birth year, or no birth year, or two namesakes): the user decides.
                    s2 = m.summary(twin); born = d.player_get(twin, 'qFnd') + 1900
                    where = _where(m, d.player_get(twin, 'dXSB'))
                    why = ('a player with this exact name is already in the save (%s, born %d, %s) but the file has him born %s as %s - '
                           'not created. If he is the same person, link him in Sync (all sources); if not, change one name.'
                           % (s2['pos'], born, where, (p.dob or '?')[:4], p.pos))
                    notes.append({'team': t.name, 'player': p.name, 'id': twin, 'text': '%s: %s' % (p.name, why)})
                    unmatched.append({'team': t.name, 'name': p.name, 'pos': p.pos, 'detail': why})
                    continue
                r = ratings_policy.for_new_player(p, league, m)
                adds.append({'team': t.name, 't0': t0, 'name': p.name, 'pos': p.pos, 'src': p,
                             'rating': r,
                             'detail': 'not in the save - will be created on %s (overall %d, role %d, potential %s, %s)' % (t.name, r['ovr'], r['role'], r['pot'], r['from'])})
                unmatched.append({'team': t.name, 'name': p.name, 'pos': p.pos,
                                  'detail': 'not in the save - created with policy ratings; check the result'})
                continue
            seen_on[i] = t.name
            cur = d.player_get(i, 'dXSB')
            tri = real.get(i)
            if tri and t0 + 1 > 32 and cur != t0 + 1 and tri in sync.TRI_TEAM0:
                # The real NHL list has him on an NHL club and the file puts him on a farm club. The roster check would only
                # move him straight back (and the next sync down again, forever), so the real list wins and the user decides.
                why = ('%s is on the real NHL list of %s but the file lists him on %s, so he is not moved there (the real-roster '
                       'check would move him straight back). If he really was sent down, wait for the NHL list to catch up.' % (p.name, tri, t.name))
                notes.append({'team': t.name, 'player': p.name, 'id': i, 'text': why})
                unmatched.append({'team': t.name, 'name': p.name, 'pos': p.pos, 'detail': why})
                continue
            keep.setdefault(t0, set()).add(i)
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
    # A real NHL player parked on a farm club (his NHL club has no free roster row) is not the file's to displace: a listed
    # player taking his row would release him to the free agents, and the real-roster check could not bring him back.
    # Pinning him in `keep` makes the move engine pick another victim, or refuse the move when there is none.
    for t0 in covered:
        if t0 + 1 <= 32: continue
        for i in real:
            if m.names[i][1] and d.player_get(i, 'dXSB') == t0 + 1:
                keep.setdefault(t0, set()).add(i)
    moves = _drop_blocked_moves(m, moves, keep, notes, unmatched)
    moves, adds = _drop_what_does_not_fit(m, covered, keep, moves, adds, notes, unmatched)
    return {'keep': keep, 'covered': covered, 'moves': moves, 'adds': adds, 'notes': notes, 'unmatched': unmatched}


def _same_name_in_save(m, full):
    """The id of a player already in the save under this name (the way create() splits it: the last word is the last
    name), or None. First and last name are compared the way the matcher compares names (dfo_match.norm: accents, case
    and punctuation ignored), so the feed's 'Mikul\u00e1\u0161 Hovorka' finds the save's 'Mikulas Hovorka' instead of becoming
    a second player. An exact spelling wins over an accent-folded one."""
    parts = full.split()
    if len(parts) < 2: return None
    want = (' '.join(parts[:-1]), parts[-1])
    exact = next((i for i in range(m.d.P.n) if m.names[i] == want), None)
    if exact is not None: return exact
    wf, wl = norm(want[0]), norm(want[1])
    if not wl: return None
    return next((i for i in range(m.d.P.n) if m.names[i][1] and norm(m.names[i][1]) == wl and norm(m.names[i][0]) == wf), None)


_GROUP_NOUN = {'F': 'forward', 'D': 'defenceman', 'G': 'goalie'}


def _drop_blocked_moves(m, moves, keep, notes, unmatched):
    """A move the engine refuses because the save's own roster rows are inconsistent for that player (a second row on a junior or
    European team, or a record without a row) can never be applied here: it is a note, not a change. Uses the engine's own
    dry run (plan_move writes nothing), so the preview and the apply agree."""
    from ops.transfers import plan_move
    out = []
    for mv in moves:
        pm = plan_move(m, mv['id'], mv['to'], keep.get(mv['to'] - 1, ()))
        if not pm['ok'] and 'fix the roster problems first' in pm['message']:
            notes.append({'team': mv['team'], 'player': mv['name'], 'id': mv['id'],
                          'text': '%s cannot be moved to %s: %s (Tools > Fix roster problems)' % (mv['name'], mv['team'], pm['message'])})
            unmatched.append({'team': mv['team'], 'name': mv['name'], 'pos': mv['pos'], 'detail': pm['message']})
            continue
        out.append(mv)
    return out


def _drop_what_does_not_fit(m, covered, keep, moves, adds, notes, unmatched):
    """Which of the planned moves and creates have a roster row to go to. A player coming from another NHL or farm club brings his
    own row when the limits allow it (transfers.plan_carry), so he needs none here. Everyone else needs a row of the club: a club
    has a fixed number per position group (an AHL club: about 14 forwards, 9 defencemen, 3 goalies), and they only swap who sits in
    it. When the file lists more players of a group than that, the surplus can never all be placed: they become notes, not
    changes. Those who go are the creates first (a created player must never push out a real one), then the lowest-rated moves.
    Players already on the club keep their row."""
    from ops.common import _has_row, G_
    from ops.transfers import _empty_row_count, plan_carry
    d = m.d
    rows = {}                                                   # (team0, group) -> roster rows the club has in that group
    for i in range(d.P.n):
        t = d.player_get(i, 'dXSB')
        if m.names[i][1] and t - 1 in covered and _has_row(m, i):
            k = (t - 1, G_(m.summary(i)['pos'])); rows[k] = rows.get(k, 0) + 1
    spots = {}                                                  # team0 -> roster spots, kept up to date move by move
    for r in range(d.E.n):
        if d.in_use(r):
            t0 = d.get(d.E, d.ef, r, 'dXSB'); spots[t0] = spots.get(t0, 0) + 1
    carried = set()
    for mv in moves:                                            # in the order the apply runs them
        src = d.player_get(mv['id'], 'dXSB') - 1
        if src >= 0 and plan_carry(m, mv['id'], mv['to'], spots)['ok']:
            carried.add(mv['id']); spots[src] -= 1; spots[mv['to'] - 1] = spots.get(mv['to'] - 1, 0) + 1
            if src in covered:                                  # his row leaves that club with him
                k = (src, G_(m.summary(mv['id'])['pos'])); rows[k] = rows.get(k, 0) - 1
    listed = {}                                                 # (team0, group) -> players the file lists there who need a row
    for t0, ids in keep.items():
        for i in ids:
            if i in carried: continue
            k = (t0, G_(m.summary(i)['pos'])); listed[k] = listed.get(k, 0) + 1
    for a in adds:
        k = (a['t0'], ratings_policy.group_of(a['pos'])); listed[k] = listed.get(k, 0) + 1
    empty = {t0: _empty_row_count(m, t0 + 1) for t0 in covered}   # an empty row can take a player of any group (the engine's claim)
    drop = set()
    for (t0, g), n in sorted(listed.items(), key=lambda kv: (kv[0][0], 'FDG'.index(kv[0][1]))):
        over = n - rows.get((t0, g), 0)
        if over > 0 and empty.get(t0, 0):
            used = min(over, empty[t0]); empty[t0] -= used; over -= used
        if over <= 0 or t0 not in covered: continue
        cands = sorted([('a', a['name']) for a in adds if a['t0'] == t0 and ratings_policy.group_of(a['pos']) == g], key=lambda x: x[1])
        cands += [('m', mv['id']) for mv in sorted((x for x in moves if x['id'] not in carried and x['to'] - 1 == t0 and G_(m.summary(x['id'])['pos']) == g),
                                                  key=lambda x: (m.summary(x['id']).get('ovr', 0), x['name']))]
        for kind, ref in cands[:over]:
            drop.add((kind, ref, t0, g, n, rows.get((t0, g), 0)))
    gone_a = {r for k, r, *_ in drop if k == 'a'}; gone_m = {r for k, r, *_ in drop if k == 'm'}
    for kind, ref, t0, g, n, r in sorted(drop, key=lambda x: (x[2], x[3], str(x[1]))):
        club = m.club_name(t0 + 1) or covered.get(t0, '?')
        item = next(a for a in adds if a['name'] == ref) if kind == 'a' else next(mv for mv in moves if mv['id'] == ref)
        name = item['name']
        why = ('does not fit: %s has only %d %s roster rows and the file lists %d %ss, so %s' %
               (club, r, _GROUP_NOUN[g], n, _GROUP_NOUN[g], 'he is not created' if kind == 'a' else 'he is not moved there'))
        notes.append({'team': club, 'player': name, 'id': None if kind == 'a' else ref, 'text': '%s %s' % (name, why)})
        if kind == 'a':
            for u in unmatched:
                if u['name'] == name and u['team'] == item['team']: u['detail'] = why
        else:
            unmatched.append({'team': club, 'name': name, 'pos': item['pos'], 'detail': why})
    return [mv for mv in moves if mv['id'] not in gone_m], [a for a in adds if a['name'] not in gone_a]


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
