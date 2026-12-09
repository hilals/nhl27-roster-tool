"""Tests for tool/gui/compare.py and the POST /api/compare/* routes (issue #25).

No game or save needed: small fakes stand in for the DB tables (mirroring
tests/test_team_by_number.py, whose team fixture this file reuses for the
team-side tests). compare_players' input is driven by stubbed rows()/detail()
so the diff semantics (including N/A-never-forces-a-diff) are testable
without the rating tables. One test spins the real request handler up on an
ephemeral loopback port to check both routes end to end, including the 400
validation battery.
"""
import json
import threading
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

import compare
import model


class FakeRows:
    """eGlu-like roster-row table (same shape as in test_team_by_number.py):
    67 one-bit columns so the dressed-flag derivation (one-bit index 66)
    matches model._roster_index."""
    def __init__(self, rows):
        self.n = len(rows)
        self.rows = rows
        self.fields = [('dXSB', 0, 8, 3), ('toWX', 8, 8, 3)] + \
                      [('ob%d' % i, 16 + i, 1, 1) for i in range(67)]


class FakeDB:
    """Minimal stand-in for rostermod.DB: players are (dXSB, row indices) pairs."""

    def __init__(self, players, rows):
        self.P = type('P', (), {'n': len(players)})()
        self.players = players
        self.E = FakeRows(rows)
        self.ef = {f[0]: (f[1], f[2]) for f in self.E.fields}

    def get(self, T, f, r, col):
        if T is self.E:
            return self.E.rows[r].get(col, 0)
        raise AssertionError('unexpected table in d.get')

    def in_use(self, r):                  # rostermod.DB.in_use; the fake has no row whose toWX is 0
        return self.get(self.E, None, r, 'toWX') > 0

    def player_get(self, i, tag):
        if tag == 'dXSB':
            return self.players[i][0]
        raise AssertionError('unexpected player column %r' % tag)

    def roster_row(self, i, team0=None):     # same signature as rostermod.DB.roster_row
        return self.players[i][1]


def make_model(players, rows, names=None):
    m = model.Model.__new__(model.Model)
    m.d = FakeDB(players, rows)
    names = names or [('F%d' % i, 'L%d' % i) for i in range(len(players))]
    m.names = list(names)
    m.club_name = lambda t: 'Team %d' % t
    return m


def stub_summary(m, meta_of):
    """Deterministic player summaries (same shape as the real model.summary)."""
    def summary(i):
        pos, ovr = meta_of.get(i, ('C', 70))
        return {'id': i, 'first': m.names[i][0], 'last': m.names[i][1], 'team': '', 'age': 30,
                'pos': pos, 'kind': 'S', 'edited': False, 'ovr': ovr,
                'role': 0, 'pot': 'LOW', 'role_name': 'Unknown'}
    m.summary = summary


def team_fixture():
    """Same layout as test_team_by_number.combined_fixture():

    ANA (team0 0): i0 C 90 dressed, i1 LW 85 not, i2 LD 80 dressed, i3 G 75 dressed.
    WPG (team0 1): i4 on the team without a usable row.
    team 37: i5 LW 88 dressed, i6 C 85 dressed, i7 LW 90 not, i8 LD 82 dressed,
             i9 G 70 dressed, i10 G 65 row toWX 0 (not dressable).
    team 40: i11 on the team, no usable rows.
    """
    players = [(1, [0]), (1, [1]), (1, [2]), (1, [3]), (2, []),
               (37, [5]), (37, [6]), (37, [7]), (37, [8]), (37, [9]), (37, [10]), (40, [])]
    rows = [{'dXSB': 0, 'toWX': 1, 'ob66': 1},
            {'dXSB': 0, 'toWX': 1, 'ob66': 0},
            {'dXSB': 0, 'toWX': 1, 'ob66': 1},
            {'dXSB': 0, 'toWX': 1, 'ob66': 1},
            {'dXSB': 1, 'toWX': 0},
            {'dXSB': 36, 'toWX': 1, 'ob66': 1},
            {'dXSB': 36, 'toWX': 1, 'ob66': 1},
            {'dXSB': 36, 'toWX': 1, 'ob66': 0},
            {'dXSB': 36, 'toWX': 1, 'ob66': 1},
            {'dXSB': 36, 'toWX': 1, 'ob66': 1},
            {'dXSB': 36, 'toWX': 0},
            {'dXSB': 39, 'toWX': 1, 'ob66': 1}]
    m = make_model(players, rows)
    stub_summary(m, {0: ('C', 90), 1: ('LW', 85), 2: ('LD', 80), 3: ('G', 75),
                     5: ('LW', 88), 6: ('C', 85), 7: ('LW', 90), 8: ('LD', 82),
                     9: ('G', 70), 10: ('G', 65)})
    return m


# detail() is a model method that needs the rating tables; stub it with
# per-player overrides on top of one shared base, and stub rows() so the
# "has a rating row" check is driven by the RATED set instead of wBIz.
_RATED = {0, 1, 2, 6, 8}
_BASE = {'ovr': 70, 'age': 25, 'pos': 'C', 'hand': 'R', 'pot': 'MED', 'role': 2,
         'role_name': 'Two-way', 'number': 10, 'team': '', 'club': 'ANA',
         'league': 'nhl', 'league_name': 'NHL', 'kind': 'S', 'edited': False,
         'bio': {'number': 10, 'birth_year': 1999, 'draft_year': 2017,
                 'draft_round': 1, 'draft_pick': 1},
         'xf': [], 'attrs': {'sk1': 80, 'sk2': 80}}
_DETAIL = {
    0: {'ovr': 90, 'pos': 'C', 'hand': 'L', 'number': 97, 'club': 'ANA',
        'xf': [{'code': 6, 'level': 3}, {'code': 1, 'level': 2}], 'attrs': {'sk1': 90, 'sk2': 70}},
    1: {'ovr': 85, 'pos': 'LW', 'age': 26, 'club': 'ANA',
        'attrs': {'sk1': 85, 'sk2': 80}},
    2: {'ovr': 75, 'pos': 'G', 'kind': 'G', 'age': 28, 'club': 'ANA',
        'attrs': {'go1': 60, 'go2': 70}},
    6: {'ovr': 88, 'pos': 'LW', 'hand': 'L', 'pot': 'HIGH', 'number': 7,
        'club': 'Team 37', 'league': 'ahl', 'league_name': 'AHL',
        'attrs': {'sk1': 88, 'sk2': 76}},
    8: {'ovr': 82, 'pos': 'LD', 'club': 'Team 37', 'league': 'ahl',
        'league_name': 'AHL', 'attrs': {'sk1': 82, 'sk2': 79}},
}


def player_fixture():
    m = team_fixture()

    def detail(i):
        d = {k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v)
             for k, v in _BASE.items()}
        d.update(_DETAIL.get(i, {}))
        d['id'] = i
        d['first'], d['last'] = m.names[i]
        return d

    m.detail = detail
    m.rows = lambda i: ('S', 0) if i in _RATED else (None, None)
    return m


# ---------------------------------------------------------------- players

def test_compare_players_ok_and_diff_fields():
    m = player_fixture()
    out = compare.compare_players(m, [0, 1])
    assert [p['id'] for p in out['players']] == [0, 1]
    # differing: ovr/age/pos/hand/number + X-Factors + both attribute rows
    # equal: pot, role, club, league, birth/draft year
    assert set(out['diff_fields']) == \
        {'ovr', 'age', 'pos', 'hand', 'number', 'xf',
         'attr:sk1', 'attr:sk2'}


def test_skater_goalie_mixin_attribute_union():
    m = player_fixture()
    out = compare.compare_players(m, [0, 2])
    # both attribute sets are reported, but each key exists on only one
    # player, so N/A never forces a difference
    assert not any(k.startswith('attr:') for k in out['diff_fields'])
    assert set(out['diff_fields']) == \
        {'ovr', 'age', 'pos', 'hand', 'number', 'xf'}
    # the goalie's detail carries his own attribute set in the payload
    assert out['players'][1]['attrs'] == {'go1': 60, 'go2': 70}


def test_cross_league_players_compare_freely():
    m = player_fixture()
    out = compare.compare_players(m, [6, 8])     # two AHL players
    assert 'club' not in out['diff_fields']      # same farm club
    assert 'league' not in out['diff_fields']
    assert {'ovr', 'pos', 'hand', 'pot', 'number', 'attr:sk1', 'attr:sk2'} \
        == set(out['diff_fields'])


def test_compare_players_validation_errors():
    m = player_fixture()
    with pytest.raises(ValueError, match='2 to 4'):
        compare.compare_players(m, [0, 1, 2, 6, 8])
    with pytest.raises(ValueError, match='2 to 4'):
        compare.compare_players(m, [0])
    with pytest.raises(ValueError, match='once'):
        compare.compare_players(m, [0, 0, 1])
    # True == 1, so the duplicate check catches the bool before the id check
    with pytest.raises(ValueError, match='once'):
        compare.compare_players(m, [True, 1])
    for bad in (['x', 1], [0, 999999], [True, 2], 7):
        with pytest.raises(ValueError) as e:
            compare.compare_players(m, bad)
        if bad != 7:
            assert 'not a player of the loaded roster' in str(e.value)
        else:
            assert 'not a list' in str(e.value)


def test_unrated_player_refused_with_name():
    m = player_fixture()     # i4 has no rating row
    with pytest.raises(ValueError, match='has no ratings') as e:
        compare.compare_players(m, [0, 4])
    assert m.names[4][1] in str(e.value)


# ---------------------------------------------------------------- teams

def test_compare_teams_group_stats_and_diff_rows():
    m = team_fixture()
    out = compare.compare_teams(m, 'ahl', [37, 40])
    assert out['league'] == 'ahl' and out['league_name'] == 'AHL'
    t37, t40 = out['teams']
    assert (t37['team'], t37['name'], t37['dressed_skaters'], t37['dressed_goalies']) == \
        ('37', 'Team 37', 3, 1)
    assert t37['groups'] == {
        'F': {'count': 3, 'dressed': 2, 'ovr_sum': 173, 'ovr_avg': 86.5, 'age_avg': 30.0},
        'D': {'count': 1, 'dressed': 1, 'ovr_sum': 82, 'ovr_avg': 82.0, 'age_avg': 30.0},
        'G': {'count': 1, 'dressed': 1, 'ovr_sum': 70, 'ovr_avg': 70.0, 'age_avg': 30.0},
    }
    assert t37['norow_n'] == 1 and t37['issues_n'] == 3   # issue #12: the AHL rules report 3 problems
    # team 40 has players on the team but none with a roster row: zeros/None
    assert t40['dressed_skaters'] == 0 and t40['dressed_goalies'] == 0
    assert all(v == {'count': 0, 'dressed': 0, 'ovr_sum': 0, 'ovr_avg': None,
                     'age_avg': None} for v in t40['groups'].values())
    assert t40['norow_n'] == 1 and t40['issues_n'] == 4   # 0/0 dressed + the empty row
    # everything group- and dressing-related differs; the norow counts are
    # equal, but the issue counts now differ (issue #12: the measured AHL
    # rules report both teams' broken states, 3 vs 4 issues)
    for key in ('name', 'dsk', 'dg', 'F_count', 'F_dressed', 'F_ovr_sum',
                'F_ovr_avg', 'F_age_avg', 'D_count', 'D_ovr_sum', 'G_count',
                'G_ovr_sum', 'G_ovr_avg'):
        assert key in out['diff_rows'], key
    assert 'norow_n' not in out['diff_rows']
    assert 'issues_n' in out['diff_rows']


def test_compare_teams_nhl_payload_has_no_name_key():
    m = team_fixture()
    out = compare.compare_teams(m, 'nhl', ['ANA', 'WPG'])
    assert out['league_name'] == 'NHL'
    ana, wpg = out['teams']
    assert ana['team'] == 'ANA' and wpg['team'] == 'WPG'
    assert ana['dressed_skaters'] == 2 and ana['dressed_goalies'] == 1
    assert wpg['dressed_skaters'] == 0 and wpg['dressed_goalies'] == 0
    assert ana['groups']['F'] == {'count': 2, 'dressed': 1, 'ovr_sum': 90,
                                  'ovr_avg': 90.0, 'age_avg': 30.0}
    assert wpg['groups']['F']['ovr_avg'] is None
    assert 'name' in out['diff_rows'] and 'norow_n' in out['diff_rows']


def test_compare_teams_validation_errors():
    m = team_fixture()
    with pytest.raises(ValueError, match='Unknown league'):
        compare.compare_teams(m, 'nah', ['ANA', 'WPG'])
    # 'unknown' is not a known league key, so it is rejected there first;
    # the dedicated "no teams" branch guards a known league with no teams
    with pytest.raises(ValueError, match='Unknown league'):
        compare.compare_teams(m, 'unknown', [37, 40])
    with pytest.raises(ValueError, match='2 to 4'):
        compare.compare_teams(m, 'nhl', ['ANA', 'WPG', 'MTL', 'CHI', 'BOS'])
    with pytest.raises(ValueError, match='2 to 4'):
        compare.compare_teams(m, 'nhl', ['ANA'])
    with pytest.raises(ValueError, match='once'):
        compare.compare_teams(m, 'nhl', ['ANA', 'ANA', 'WPG'])
    with pytest.raises(ValueError, match='not a list'):
        compare.compare_teams(m, 'nhl', 'ANA')
    with pytest.raises(ValueError, match='not a team of the loaded NHL roster'):
        compare.compare_teams(m, 'nhl', ['NOPE', 'WPG'])
    with pytest.raises(ValueError, match='not a team of the loaded NHL roster'):
        compare.compare_teams(m, 'nhl', ['ANA', 37])
    with pytest.raises(ValueError, match='not a ahl one'):
        compare.compare_teams(m, 'ahl', [1, 37])
    with pytest.raises(ValueError, match='not a number'):
        compare.compare_teams(m, 'ahl', ['xx', 37])
    # league_of never returns None (gaps land in the "unknown" bucket), so an
    # out-of-range number is reported by the cross-league check instead
    with pytest.raises(ValueError, match='not a ahl one'):
        compare.compare_teams(m, 'ahl', [10000, 37])


def test_numeric_string_team_numbers_accepted():
    m = team_fixture()
    out = compare.compare_teams(m, 'ahl', ['37', '40'])     # as the UI sends them
    assert [t['team'] for t in out['teams']] == ['37', '40']


# ---------------------------------------------------------------- routes

def test_compare_routes_end_to_end():
    """Real handler on an ephemeral loopback port: both POST routes return the
    same payloads the payload tests check, and every validation error maps to
    a 400 with a human message."""
    import server

    m = player_fixture()
    server.STATE['m'] = m
    srv = ThreadingHTTPServer(('127.0.0.1', 0), server.H)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def post(path, body):
        req = Request('http://127.0.0.1:%d%s' % (port, path),
                      data=json.dumps(body).encode(),
                      headers={'Content-Type': 'application/json', 'X-NHL27-Editor': '1'})   # issue #15
        try:
            with urlopen(req) as r:
                return r.status, json.loads(r.read())
        except HTTPError as e:
            return e.code, json.loads(e.read())

    try:
        code, body = post('/api/compare/players', {'ids': [0, 1]})
        assert code == 200
        assert [p['id'] for p in body['players']] == [0, 1]
        assert 'diff_fields' in body
        code, body = post('/api/compare/teams', {'league': 'ahl', 'teams': [37, 40]})
        assert code == 200
        assert body['league_name'] == 'AHL' and len(body['teams']) == 2
        assert 'groups' in body['teams'][0] and 'diff_rows' in body
        code, body = post('/api/compare/teams', {'league': 'nhl', 'teams': ['ANA', 'WPG']})
        assert code == 200 and body['league'] == 'nhl' and len(body['teams']) == 2

        for payload, want in (
                ({'ids': [0, 1, 2, 6, 8]}, '2 to 4'),
                ({'ids': [0]}, '2 to 4'),
                ({'ids': [0, 0, 1]}, 'once'),
                ({'ids': ['x', 1]}, 'not a player of the loaded roster'),
                ({'ids': [0, 999999]}, 'not a player of the loaded roster'),
                ({'ids': [0, 4]}, 'has no ratings'),
                ({}, 'not a list'),
                ({'ids': 7}, 'not a list'),
                ({'league': 'nah', 'teams': ['ANA', 'WPG']}, 'Unknown league'),
                ({'league': 'unknown', 'teams': [37, 40]}, 'Unknown league'),
                ({'league': 'nhl', 'teams': ['ANA', 'WPG', 'MTL', 'CHI', 'BOS']}, '2 to 4'),
                ({'league': 'nhl', 'teams': ['ANA', 'ANA', 'WPG']}, 'once'),
                ({'league': 'nhl', 'teams': 'ANA'}, 'not a list'),
                ({'league': 'nhl', 'teams': ['NOPE', 'WPG']}, 'not a team of the loaded NHL roster'),
                ({'league': 'nhl', 'teams': ['ANA', 37]}, 'not a team of the loaded NHL roster'),
                ({'league': 'ahl', 'teams': [1, 37]}, 'not a ahl one'),
                ({'league': 'ahl', 'teams': ['xx', 37]}, 'not a number'),
        ):
            path = '/api/compare/players' if 'ids' in payload or payload == {} or payload == {'ids': 7} \
                else '/api/compare/teams'
            code, body = post(path, payload)
            assert code == 400 and want in body.get('error', ''), (payload, code, body)
    finally:
        srv.shutdown()
        srv.server_close()
        server.STATE['m'] = None


def test_xf_level_difference_counts_as_a_difference():
    m = player_fixture()
    base = m.detail
    def detail(i):
        d = base(i)
        if i in (0, 1):
            d.update({'ovr': 90, 'pos': 'C', 'hand': 'L', 'number': 97, 'age': 25, 'attrs': {'sk1': 90, 'sk2': 70},
                      'xf': [{'code': 6, 'level': 3 if i == 0 else 2}]})
        return d
    m.detail = detail
    assert compare.compare_players(m, [0, 1])['diff_fields'] == ['xf']
