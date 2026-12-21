"""AHL roster sync change-set tests (issue #19).

The pure core (sources/ahl_sync.plan / changeset) runs on the synthetic
fixture's MoveModel stand-in (tests/test_move_to.py: fresh(), teams 1 / 2 /
37), so nothing needs a save file, data/ahl_rosters.txt or the network.
Source team names match the stand-in's club names ('Club001' / 'Club002' /
'Club037'); every source player has a 1996 birth date, the year the fixture
players carry (qFnd = 96).
"""
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_REPO, "tool"))
sys.path.insert(0, os.path.join(_REPO, "tool", "gui"))
sys.path.insert(0, _HERE)

import lineup
import ops
import server as servermod
from sources import ahl_sync
from sources import base
from test_move_to import binding_of, fresh, fresh_multi, give_intl_row, req, srv


def _sp(name, pos, dob='1996-01-01'):
    return base.SrcPlayer(name=name, pos=pos, dob=dob)


def _players(m, start, end):
    """SrcTeams-ready players of the save block [start, end) (22 per team)."""
    out = []
    for i in range(start, end):
        loc = i % 22
        pos = 'G' if loc in (18, 19) else ('LD' if 12 <= loc <= 17 else 'RW')
        out.append(_sp(m.names[i][0] + ' ' + m.names[i][1], pos))
    return out


def _teams(m, club001, club002, club037):
    """One SrcTeam per given player list (None = no section for that club)."""
    out = []
    if club001 is not None:
        out.append(base.SrcTeam(name='Club001', slug='Club001', roster=club001))
    if club002 is not None:
        out.append(base.SrcTeam(name='Club002', slug='Club002', roster=club002))
    if club037 is not None:
        out.append(base.SrcTeam(name='Club037', slug='Club037', roster=club037))
    return out


def _by_kind(cs, kind):
    return [c for c in cs.changes if c.kind == kind]


# ---------------------------------------------------------------- scenarios

def test_changeset_is_empty_when_the_save_matches_the_file():
    m = fresh()
    cs = ahl_sync.changeset(m, _teams(m, _players(m, 0, 22), _players(m, 22, 44), _players(m, 44, 66)))
    assert (cs.source, cs.league) == ('ahl', 'ahl')
    assert cs.changes == [] and cs.unmatched == []


def test_cross_club_swap_plans_a_move_each_way():
    m = fresh()
    # 44 (Club037) is now with Club001 per the file; 1 (Club001) is with Club037
    t1 = _players(m, 0, 22)
    t1.remove(t1[1]); t1.append(_sp('Test45 Skater45', 'RW'))
    t37 = _players(m, 44, 66)
    t37.remove(t37[0]); t37.append(_sp('Test02 Skater02', 'RW'))
    cs = ahl_sync.changeset(m, _teams(m, t1, _players(m, 22, 44), t37))
    moves = _by_kind(cs, 'move')
    assert len(moves) == 2 and not _by_kind(cs, 'add') and cs.unmatched == []
    got = {c.player_id: (c.detail, c.team) for c in moves}
    assert set(got) == {44, 1}
    assert got[44][0] == 'Club037 -> Club001' and got[44][1] == 'Club001'
    # team 1 is NHL-band: the from-name is the game's NHL tri, not the stand-in's club name
    assert got[1][0].endswith('-> Club037') and got[1][1] == 'Club037'


def test_unlisted_players_on_a_listed_team_are_noted_never_released():
    m = fresh(owner37=0)
    # Club037's file section lists only its two forwards 44 / 45. The farm players
    # here have no NHL owner (owner37=0). They are NOT released to the free agents:
    # a release backfills the row with another free agent the file does not list
    # either, and the next sync would flip the two back (each Apply changed the
    # same players again). They stay, each with a note.
    cs = ahl_sync.changeset(m, _teams(m, _players(m, 0, 22), _players(m, 22, 44), [_sp('Test45 Skater45', 'RW'), _sp('Test46 Skater46', 'RW')]))
    assert _by_kind(cs, 'move') == []
    notes = _by_kind(cs, 'note')
    assert {c.player_id for c in notes} == set(range(44, 66)) - {44, 45}
    assert all('not listed in the file' in c.detail and 'owned by' not in c.detail for c in notes)
    assert not _by_kind(cs, 'add') and cs.unmatched == []


def test_unlisted_players_owned_by_an_nhl_club_are_noted_not_released():
    # fresh()'s farm block is owned by NHL club 1: a file that omits its players
    # must not dump them to the free agents - they are left on the farm team
    # with a note naming their owner (fix-transfers-multi-team-rows).
    m = fresh()
    cs = ahl_sync.changeset(m, _teams(m, _players(m, 0, 22), _players(m, 22, 44), [_sp('Test45 Skater45', 'RW'), _sp('Test46 Skater46', 'RW')]))
    moves = _by_kind(cs, 'move')
    notes = _by_kind(cs, 'note')
    assert moves == []
    assert {c.player_id for c in notes} == set(range(44, 66)) - {44, 45}
    assert all(c.detail.startswith('Test') and 'owned by' in c.detail for c in notes)
    assert not _by_kind(cs, 'add') and cs.unmatched == []


def test_an_nhl_owned_player_with_an_international_row_is_moved_not_blocked():
    # an NHL player who also holds a national team row (the game's 1,905
    # international players) can be synced to his farm team - the plan does not
    # block him and the move engine leaves his national row intact.
    m = fresh_multi()
    d = m.d
    give_intl_row(m, 1, 66)   # 1 (Club001) also holds row 66 on All-Star team 33, the fixture's stand-in for a national row
    t1 = _players(m, 0, 22); t1.remove(t1[1]); t1.append(_sp('Test45 Skater45', 'RW'))
    t37 = _players(m, 44, 66); t37.remove(t37[0]); t37.append(_sp('Test02 Skater02', 'RW'))
    p = ahl_sync.plan(m, _teams(m, t1, _players(m, 22, 44), t37))
    moves = {mv['id']: mv for mv in p['moves']}
    assert set(moves) == {1, 44}
    assert all(mv['to'] != 0 for mv in moves.values()), moves
    assert p['notes'] == []
    ops.move_to(m, 1, 37, keep=p['keep'].get(36, ()))
    assert d.player_get(1, 'dXSB') == 37
    assert binding_of(d)[66] == 1   # the national row survived


def test_a_free_agent_is_brought_in_when_the_file_lists_him_on_a_club():
    m = fresh()
    d = m.d
    lineup.remap_in(lineup.Team(m, 36), 45, 44)          # 44 (Club037) becomes a free agent
    assert d.player_get(44, 'dXSB') == 0
    t37 = _players(m, 44, 66)
    cs = ahl_sync.changeset(m, _teams(m, _players(m, 0, 22), _players(m, 22, 44), t37))
    moves = _by_kind(cs, 'move')
    assert [(c.player_id, c.team) for c in moves] == [(44, 'Club037')]
    assert moves[0].detail == 'free agent -> Club037'


def test_a_missing_player_becomes_an_add_with_policy_ratings():
    m = fresh()
    t2 = _players(m, 22, 44) + [_sp('Zoe Newforward', 'RW', '2007-01-01')]
    cs = ahl_sync.changeset(m, _teams(m, _players(m, 0, 22), t2, _players(m, 44, 66)))
    adds = _by_kind(cs, 'add')
    assert len(adds) == 1
    c = adds[0]
    assert (c.player, c.team, c.player_id) == ('Zoe Newforward', 'Club002', None)
    # 2007-born forward: 62 base - 3 (age 19) = 59, bottom role, HIGH potential
    assert 'overall 59, role 5, potential HIGH, formula' in c.detail
    assert any(u['name'] == 'Zoe Newforward' and u['team'] == 'Club002' for u in cs.unmatched)


def test_an_unmapped_team_is_noted_and_its_players_are_never_created():
    m = fresh()
    stray = base.SrcTeam(name='NoSuchClub', slug='NoSuchClub',
                         roster=[_sp('One Player', 'RW'), _sp('Two Player', 'LD')])
    cs = ahl_sync.changeset(m, _teams(m, _players(m, 0, 22), _players(m, 22, 44), _players(m, 44, 66)) + [stray])
    notes = _by_kind(cs, 'note')
    assert len(notes) == 1 and 'NoSuchClub' in notes[0].detail
    assert not _by_kind(cs, 'add')
    assert {u['name'] for u in cs.unmatched} == {'One Player', 'Two Player'}
    assert all(u['team'] == 'NoSuchClub' for u in cs.unmatched)


def test_the_game_name_bridge_maps_the_source_club_to_the_in_game_club():
    m = fresh()
    m.club_name = lambda t: 'Hamilton' if t == 37 else 'Club%03d' % t
    teams = [base.SrcTeam(name='Bridgeport', slug='Bridgeport', roster=_players(m, 44, 66))]
    cs = ahl_sync.changeset(m, teams)                     # file says Bridgeport, the game says Hamilton
    assert cs.changes == [] and cs.unmatched == []


def test_the_game_name_bridge_maps_hamilton_file_to_bridgeport_game():
    m = fresh()
    m.club_name = lambda t: 'Bridgeport' if t == 37 else 'Club%03d' % t
    teams = [base.SrcTeam(name='Hamilton', slug='Hamilton', roster=_players(m, 44, 66))]
    cs = ahl_sync.changeset(m, teams)                     # file says Hamilton, the game says Bridgeport
    assert cs.changes == [] and cs.unmatched == []


def test_a_player_listed_on_two_teams_keeps_the_first_listing():
    m = fresh()
    # 44 (Club037) appears in Club037's section and again in Club001's (mid-season trade in the file)
    t1 = _players(m, 0, 22) + [_sp('Test45 Skater45', 'RW')]
    teams = [base.SrcTeam(name='Club037', slug='Club037', roster=_players(m, 44, 66)),
             base.SrcTeam(name='Club001', slug='Club001', roster=t1),
             base.SrcTeam(name='Club002', slug='Club002', roster=_players(m, 22, 44))]
    cs = ahl_sync.changeset(m, teams)
    notes = _by_kind(cs, 'note')
    assert len(notes) == 1 and notes[0].player == 'Test45 Skater45'
    assert 'both Club037 and Club001' in notes[0].detail and 'kept on Club037' in notes[0].detail
    assert not _by_kind(cs, 'move') and cs.unmatched == []


# ---------------------------------------------------------------- Apply settles (no flip-flopping)

def _make_spare_free_agents(m):
    """Free one forward (44), one defenceman (57) and one goalie (62) of Club037: each becomes a
    free agent with no roster row, i.e. a 'spare' that release() would hand a vacated row to."""
    for freed, taker in ((44, 45), (57, 56), (62, 63)):
        lineup.remap_in(lineup.Team(m, 36), taker, freed)
    assert all(m.d.player_get(p, 'dXSB') == 0 for p in (44, 57, 62))


def _teams_map(m):
    return [m.d.player_get(i, 'dXSB') for i in range(m.d.P.n)]


def test_apply_twice_changes_nothing_the_second_time_with_spare_free_agents(monkeypatch):
    """The ping-pong bug: the file lists only some of Club037's players. Apply used to release the
    unlisted ones; each took a spare free agent as a backfill, who was unlisted too, so every later
    Apply released the backfills and put the first players back (4 changes forever). Now nobody is
    released on his own: the roster is left alone, and a second Apply is a no-op."""
    from sources import ahl as ahl_mod
    m = fresh(owner37=0)
    _make_spare_free_agents(m)
    listed = _players(m, 46, 54)
    monkeypatch.setattr(ahl_mod, 'load_ahl', lambda path=None: {'Club037': [(p.name, p.pos, p.dob) for p in listed]})
    before = _teams_map(m)
    r1 = ops.ahl_apply(m)
    assert r1['applied'] == 0 and not r1['failed'], r1
    assert _teams_map(m) == before                         # nobody was released or backfilled
    r2 = ops.ahl_apply(m)
    assert r2['applied'] == 0 and _teams_map(m) == before


def test_a_listed_free_agent_displaces_an_unlisted_player_and_the_sync_then_settles(monkeypatch):
    from sources import ahl as ahl_mod
    m = fresh(owner37=0)
    _make_spare_free_agents(m)
    listed = _players(m, 44, 45) + _players(m, 46, 54)      # 44 (a free agent) is listed back on Club037
    monkeypatch.setattr(ahl_mod, 'load_ahl', lambda path=None: {'Club037': [(p.name, p.pos, p.dob) for p in listed]})
    r1 = ops.ahl_apply(m)
    assert r1['applied'] == 1 and not r1['failed'], r1
    assert m.d.player_get(44, 'dXSB') == 37                 # he is back on the club
    after = _teams_map(m)
    r2 = ops.ahl_apply(m)
    assert r2['applied'] == 0 and _teams_map(m) == after   # the player he displaced stays a free agent; nothing flips


# ---------------------------------------------------------------- the matcher

def _matcher(m):
    from ahl_match import AhlMatcher
    return AhlMatcher(m)


def test_the_matcher_is_accent_insensitive():
    m = fresh()
    m.names[6] = ('Rémy', 'Skater07')
    am = _matcher(m)
    assert am.find('Rémy Skater07', 'RW') == 6
    assert am.find('Remy Skater07', 'RW') == 6           # normalisation strips the accent on both sides


def test_the_matcher_resolves_first_name_nicks_and_initials():
    m = fresh()
    m.names[7] = ('Johnjason', 'Skater08')
    am = _matcher(m)
    assert am.find('Jj Skater08', 'RW') == 7             # FIRST_ALIASES: jj -> johnjason
    assert am.find('Johnjason Skater08', 'RW') == 7


def test_the_matcher_requires_the_position_group_to_agree():
    m = fresh()
    am = _matcher(m)
    assert am.find('Test06 Skater06', 'RW') == 5
    assert am.find('Test06 Skater06', 'G') is None       # he is a forward
    assert am.find('Test06 Skater06', 'RW', '2000-01-01') is None   # the birth-year guard still applies


def test_the_matcher_takes_the_stronger_of_two_same_named_players():
    m = fresh()
    m.names[8] = ('Twin', 'Skater09')                    # team 1, overall 78
    m.names[29] = ('Twin', 'Skater09')                   # team 2, overall 70
    assert _matcher(m).find('Twin Skater09', 'RW') == 8  # same year and group: overall breaks the tie


def test_the_source_changeset_delegates_to_the_pure_core():
    from sources import ahl
    m = fresh()
    src = ahl.AhlSource()
    teams = _teams(m, _players(m, 0, 22), _players(m, 22, 44), _players(m, 44, 66))
    cs = src.changeset(m, teams=teams)                    # explicit teams: no data file involved
    assert (cs.source, cs.league, cs.changes, cs.unmatched) == ('ahl', 'ahl', [], [])


# ---------------------------------------------------------------- the server routes (in-memory)

def test_ahl_sync_routes_preview_apply_and_are_idempotent(srv, monkeypatch):
    """GET /api/ahlsync shows the change set and writes nothing; POST /api/ahlsync/apply
    applies it as one undoable 'sync' journal entry; afterwards the file describes the
    open roster exactly (an empty re-preview = idempotent); one Undo restores the bytes."""
    import server as servermod
    from sources import ahl as ahl_mod
    servermod.STATE['m'] = None
    m = fresh()
    servermod.STATE['m'] = m
    d = m.d
    t1 = _players(m, 0, 22)
    t1.remove(t1[1]); t1.append(_sp('Test45 Skater45', 'RW'))     # 44 per the file, 1 per the file
    t37 = _players(m, 44, 66)
    t37.remove(t37[0]); t37.append(_sp('Test02 Skater02', 'RW'))
    monkeypatch.setattr(ahl_mod, 'load_ahl', lambda path=None: {
        'Club001': [(p.name, p.pos, p.dob) for p in t1],
        'Club002': [(p.name, p.pos, p.dob) for p in _players(m, 22, 44)],
        'Club037': [(p.name, p.pos, p.dob) for p in t37]})
    code, r = req(srv, '/api/ahlsync')
    assert code == 200 and r['ok'] and len(r['changes']) == 2 and r['unmatched'] == [], r
    assert {c['player_id'] for c in r['changes']} == {44, 1}
    assert d.player_get(44, 'dXSB') == 37 and d.player_get(1, 'dXSB') == 1   # the preview writes nothing
    assert len(m.journal.entries) == 0
    code, r = req(srv, '/api/ahlsync/apply', {})
    assert code == 200 and r['applied'] == 2 and not r['failed'], r
    assert r['pending'] == 1 and r['edited'] > 0
    assert d.player_get(44, 'dXSB') == 1 and d.player_get(1, 'dXSB') == 37
    code, j = req(srv, '/api/pending')
    assert j['entries'][0]['kind'] == 'sync', j
    # idempotent: the file now describes the open roster exactly
    code, r = req(srv, '/api/ahlsync')
    assert code == 200 and r['ok'] and r['changes'] == [] and r['unmatched'] == [], r
    code, r = req(srv, '/api/journal/undo', {})
    assert code == 200 and r['pending'] == 0
    assert d.player_get(44, 'dXSB') == 37 and d.player_get(1, 'dXSB') == 1

    # issue #15 follow-up: apply is POST-only. A GET is refused (404) and changes
    # nothing; the POST route still applies and undoes as before.
    code, r = req(srv, '/api/ahlsync/apply')
    assert code == 404, code
    assert d.player_get(44, 'dXSB') == 37 and d.player_get(1, 'dXSB') == 1
    code, r = req(srv, '/api/ahlsync/apply', {})
    assert code == 200 and r['applied'] == 2 and not r['failed'], r
    assert r['pending'] == 1 and r['edited'] > 0
    code, r = req(srv, '/api/journal/undo', {})
    assert code == 200 and r['pending'] == 0
    assert d.player_get(44, 'dXSB') == 37 and d.player_get(1, 'dXSB') == 1


def test_ahl_sync_routes_report_missing_data_gracefully(srv, monkeypatch):
    """No static file (or no sections in it): the preview and the apply both say what
    to do instead of failing."""
    import server as servermod
    from sources import ahl as ahl_mod
    servermod.STATE['m'] = None
    m = fresh()
    servermod.STATE['m'] = m
    monkeypatch.setattr(ahl_mod, 'load_ahl', lambda path=None: {})
    code, r = req(srv, '/api/ahlsync')
    assert code == 200 and r['ok'] is False and 'ahl_rosters.txt' in r['error'], r
    code, r = req(srv, '/api/ahlsync/apply', {})
    assert code == 200 and r['applied'] == 0 and r['failed'] and 'ahl_rosters.txt' in r['failed'][0], r


def test_ahl_apply_creates_a_missing_player_with_policy_ratings(real_save, monkeypatch):
    """The create path needs a real model (m.edit / m.sk / detail), so it runs on a tmp
    copy of the user's save (NHL27_TEST_SAVE convention) and skips elsewhere. The file
    is one AHL club's full roster minus one forward (the one displaced) plus
    'Ziggy Testface' (LW, born 2000): apply must create him on that club with the
    policy ratings (62 overall = 62 base, bottom role, MED potential) and must not
    touch any existing player's ratings (Part A, enforced by ahl_apply itself)."""
    import leagues, model, ops
    from ops.common import _has_row
    from sources import ahl as ahl_mod
    orig = model.SAVES
    model.SAVES = os.path.dirname(real_save)
    try:
        m = model.Model(os.path.basename(real_save))
        d = m.d
        FPOS = ('C', 'LW', 'RW')
        n = next((t for t in range(37, 69)
                  if leagues.league_of(t) is not None and leagues.league_of(t).key == 'ahl'
                  and m.club_name(t)
                  and any(m.names[i][1] and d.player_get(i, 'dXSB') == t and _has_row(m, i) and m.summary(i)['pos'] in FPOS
                          for i in range(d.P.n))), None)
        if n is None:
            pytest.skip('the save has no usable AHL club (one with a forward holding a row)')
        x = next(i for i in range(d.P.n)
                 if m.names[i][1] and d.player_get(i, 'dXSB') == n and _has_row(m, i) and m.summary(i)['pos'] in FPOS)
        known = ('C', 'LW', 'RW', 'LD', 'RD', 'G')
        roster = []
        for i in range(d.P.n):
            if i == x or not m.names[i][1] or d.player_get(i, 'dXSB') != n:
                continue
            pos = m.summary(i)['pos']
            if pos not in known:
                continue     # a position the file format cannot express: left unlisted
            roster.append((m.names[i][0] + ' ' + m.names[i][1], pos, '%04d-01-01' % (d.player_get(i, 'qFnd') + 1900)))
        roster.append(('Ziggy Testface', 'LW', '2000-01-01'))
        monkeypatch.setattr(ahl_mod, 'load_ahl', lambda path=None: {m.club_name(n): roster})
        r = ops.ahl_apply(m)
        assert not [f for f in r['failed'] if f.startswith('Ziggy')], r
        z = next(i for i in range(d.P.n) if m.names[i] == ('Ziggy', 'Testface'))
        assert d.player_get(z, 'dXSB') == n
        s = m.summary(z)
        assert (s['ovr'], s['role'], s['pot']) == (62, 5, 'MED')   # LW age 26: 62 + 0; bottom role; MED
    finally:
        model.SAVES = orig


def test_team0_of_prioritizes_target_league_for_shared_city_names():
    """Five pairs of NHL and AHL clubs share identical city/club names:
    Colorado (8/44), Calgary (5/61), Chicago (7/42), San Jose (26/59), Toronto (28/64).
    _team0_of must prioritize the active league so AHL sync never targets NHL clubs."""
    class DummyModel:
        def club_name(self, t):
            names = {
                8: 'Colorado', 44: 'Colorado',
                5: 'Calgary', 61: 'Calgary',
                7: 'Chicago', 42: 'Chicago',
                26: 'San Jose', 59: 'San Jose',
                28: 'Toronto', 64: 'Toronto',
            }
            return names.get(t, '')

    m = DummyModel()
    # For AHL, should resolve to AHL teams (37..68 -> team0 36..67)
    assert ahl_sync._team0_of(m, 'Colorado', league='ahl') == 43
    assert ahl_sync._team0_of(m, 'Calgary', league='ahl') == 60
    assert ahl_sync._team0_of(m, 'Chicago', league='ahl') == 41
    assert ahl_sync._team0_of(m, 'San Jose', league='ahl') == 58
    assert ahl_sync._team0_of(m, 'Toronto', league='ahl') == 63

    # For NHL, should resolve to NHL teams (1..32 -> team0 0..31)
    assert ahl_sync._team0_of(m, 'Colorado', league='nhl') == 7
    assert ahl_sync._team0_of(m, 'Calgary', league='nhl') == 4
    assert ahl_sync._team0_of(m, 'Chicago', league='nhl') == 6
    assert ahl_sync._team0_of(m, 'San Jose', league='nhl') == 25
    assert ahl_sync._team0_of(m, 'Toronto', league='nhl') == 27


def test_plan_does_not_release_nhl_players_when_city_name_collides():
    """When syncing AHL rosters, an AHL club named 'Colorado' must only cover team 44
    (Colorado Eagles) and must never touch team 8 (Colorado Avalanche) or release
    Avalanche players (like Cale Makar) to the free agents."""
    m = fresh()
    # Team 1 (Club001) in fresh() is team0 0. Let's rename team 1 to Colorado (representing Avalanche)
    # and team 37 (Club037, team0 36) to Colorado (representing Eagles).
    m.club_name = lambda t: 'Colorado' if t in (1, 37) else 'Club%03d' % t

    # In fresh(), players 0..21 are on team 1, players 44..65 are on team 37.
    # Name player 0 "Cale Makar" on team 1, and player 44 "Taylor Makar" on team 37.
    m.names[0] = ('Cale', 'Makar')
    m.names[44] = ('Taylor', 'Makar')

    # AHL source lists 'Colorado' with 'Taylor Makar' only
    src_teams = [base.SrcTeam(name='Colorado', slug='Colorado', roster=[_sp('Taylor Makar', 'RW')])]

    p = ahl_sync.plan(m, src_teams, league='ahl')
    # Covered team should be team0 36 (team 37 = AHL), NOT team0 0 (team 1 = NHL)
    assert 36 in p['covered']
    assert 0 not in p['covered']

    # Cale Makar (id 0 on team 1) must NOT be moved to free agents
    cale_moves = [mv for mv in p['moves'] if mv['id'] == 0]
    assert cale_moves == [], "Cale Makar on NHL team was wrongly marked for move/release!"


# --------------------------------------------------------------- route safety

def test_ahlsync_apply_is_post_only_not_get(srv):
    """Issue #15 follow-up: /api/ahlsync/apply changes the open roster, so it must
    not answer a GET. A GET can be fired by an <img src> tag on any web page the
    person has open, which would edit their roster without them pressing anything.
    The GET route is gone (404); the POST route below still works."""
    servermod.STATE['m'] = None
    m = fresh()
    servermod.STATE['m'] = m
    d = m.d
    before = {i: d.player_get(i, 'dXSB') for i in range(d.P.rec_cnt)}

    code, _ = req(srv, '/api/ahlsync/apply')          # body=None -> a GET
    assert code == 404, code                          # the GET route no longer exists
    after = {i: d.player_get(i, 'dXSB') for i in range(d.P.rec_cnt)}
    assert before == after, 'a GET to /api/ahlsync/apply changed the roster'
    assert len(m.journal.entries) == 0, 'a GET to /api/ahlsync/apply opened a journal entry'

    # the POST route is still there and reachable (empty source file -> 200 with 0 applied,
    # or a clear error; either way it is not a 404 "no such route")
    code, _ = req(srv, '/api/ahlsync/apply', {})
    assert code != 404, code
