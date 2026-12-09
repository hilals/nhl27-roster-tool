"""Tests for the Teams tab league listing and the /api/leagues payload (issue #8, plan item 08).

No game or save needed: small fakes stand in for the DB tables (the same
approach as tests/test_model_ovr_edit.py). tests/synthetic_db.py is
deliberately left untouched. One test spins up the real request handler on an
ephemeral loopback port to check the ?league= whitelist end to end.
"""
import json
import threading
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

import leagueteams
import model
from leagues import LEAGUES
from sync import TEAM_NAME


class FakeRows:
    """eGlu-like roster-row table: rows are dicts, plus 67 one-bit columns so the
    dressed-flag derivation (one-bit index 66) matches model._roster_index."""
    def __init__(self, rows):
        self.n = len(rows)
        self.rows = rows
        self.fields = [('dXSB', 0, 8, 3), ('toWX', 8, 8, 3)] + \
                      [('ob%d' % i, 16 + i, 1, 1) for i in range(67)]


class FakeDB:
    """Minimal stand-in for rostermod.DB: players are (dXSB, row indices) pairs.
    w2k/wbiz feed the shared-row leagues (issue 19 follow-up): w2k maps a wBIz
    to its roster-row keys (the shape d.maps() returns), wbiz is the parallel
    list of player wBIz values."""

    def __init__(self, players, rows, w2k=None, wbiz=None):
        self.P = type('P', (), {'n': len(players), 'rec_cnt': len(players)})()
        self.players = players
        self.E = FakeRows(rows)
        self.ef = {f[0]: (f[1], f[2]) for f in self.E.fields}
        self.w2k = w2k or {}
        self.wbiz = wbiz or [0] * len(players)

    def get(self, T, f, r, col):
        if T is self.E:
            return self.E.rows[r].get(col, 0)
        raise AssertionError('unexpected table in d.get')

    def in_use(self, r):                  # rostermod.DB.in_use; the fake has no row whose toWX is 0
        return self.get(self.E, None, r, 'toWX') > 0

    def maps(self):                       # same shape as rostermod.DB.maps: (w2k, k2rows)
        return self.w2k, {}

    def player_get(self, i, tag):
        if tag == 'dXSB':
            return self.players[i][0]
        if tag == 'wBIz':
            return self.wbiz[i]
        if tag == 'qFnd':
            return 96            # born 1996 (issue 23: the national pages read birth years for the junior check)
        raise AssertionError('unexpected player column %r' % tag)

    def roster_row(self, i, team0=None):     # same signature as rostermod.DB.roster_row
        return self.players[i][1]


def make_model(players, rows, names=None, w2k=None, wbiz=None):
    m = model.Model.__new__(model.Model)
    m.d = FakeDB(players, rows, w2k=w2k, wbiz=wbiz)
    names = names or {}
    m.club_name = lambda t: names.get(t, 'Team %d' % t)
    return m


def stub_summary(m, pos_of):
    """Replace the player-summary lookup with deterministic data (the real one
    needs the rating tables; only pos/group matter to the team-view code)."""
    m.summary = lambda i: {'id': i, 'first': 'F%d' % i, 'last': 'L%d' % i, 'team': '',
                           'age': 30, 'pos': pos_of[i], 'kind': 'S', 'edited': False}


def test_league_list_payload_comes_from_registry():
    payload = leagueteams.league_list()
    # issue 19: the "unknown" bucket and the empty-band leagues (NHL 27 has no
    # Top Prospects teams and circuit_9 lost its numbers) are not browsable,
    # so the Teams-tab list and the Players-tab league filter hide them
    assert [e['key'] for e in payload] == [k for k, lg in LEAGUES.items()
                                           if k != 'unknown' and lg.team_numbers]
    assert 'top_prospects' not in [e['key'] for e in payload]
    assert 'circuit_9' not in [e['key'] for e in payload]
    assert 'unknown' not in [e['key'] for e in payload]  # the classification bucket is not a league
    assert payload == leagueteams.league_list()          # deterministic
    for e in payload:
        assert set(e) == {'key', 'name', 'tier', 'playable', 'team_count', 'notes', 'line_editable'}
    by = {e['key']: e for e in payload}
    assert by['nhl']['team_count'] == 32 and by['nhl']['tier'] == 1
    assert by['ahl']['team_count'] == 32 and by['echl']['team_count'] == 30 and by['echl']['tier'] == 3
    assert by['ohl']['team_count'] == 20 and by['ohl']['tier'] is None   # 99-118
    assert by['qmjhl']['team_count'] == 18 and by['whl']['team_count'] == 23
    assert by['shl']['team_count'] == 14 and by['liiga']['team_count'] == 17
    assert by['del']['team_count'] == 14 and by['czech']['team_count'] == 14 and by['swiss_nl']['team_count'] == 14
    assert by['pwhl']['team_count'] == 12 and by['pwhl']['line_editable'] is False  # issue 19: new info-only league
    assert by['circuit']['team_count'] == 121
    for key in ('chel', 'circuit'):
        assert by[key]['playable'] is False
    for key, e in by.items():
        if key not in ('chel', 'circuit'):
            assert e['playable'] is True
    # issue #10: line_editable = the registry leagues that carry roster_rules
    for key, e in by.items():
        assert e['line_editable'] == (LEAGUES[key].roster_rules is not None)
    assert by['nhl']['line_editable'] is True and by['ahl']['line_editable'] is True
    assert by['echl']['line_editable'] is True and by['ohl']['line_editable'] is True
    assert by['classic']['line_editable'] is False and by['chel']['line_editable'] is False


def test_known_keys_whitelist():
    assert leagueteams.KNOWN_KEYS == [k for k in LEAGUES if k != 'unknown']
    assert 'unknown' not in leagueteams.KNOWN_KEYS
    assert leagueteams.KNOWN_KEYS[0] == 'nhl'
    assert all(isinstance(k, str) and k for k in leagueteams.KNOWN_KEYS)


def test_teams_nhl_envelope_and_values_unchanged():
    # team 1 (team0 0): 2 players on rows (skater dressed, goalie not)
    # team 2 (team0 1): 1 player without a row, 1 empty row
    # teams 3-32: empty
    m = make_model([(1, [0]), (1, [1]), (2, [])],
                   [{'dXSB': 0, 'toWX': 1, 'ob66': 1},
                    {'dXSB': 0, 'toWX': 1, 'ob66': 0},
                    {'dXSB': 1, 'toWX': 0}])
    stub_summary(m, {0: 'C', 1: 'G', 2: 'C'})
    exp = []
    for t in range(32):
        if t == 0:
            entry = {'team': TEAM_NAME[0], 'index': 0, 'roster': 2, 'dressed_skaters': 1, 'dressed_goalies': 0,
                     'ok': False, 'issues': ['1 skaters dressed (should be 18)', '0 goalies dressed (should be 2)']}
        elif t == 1:
            entry = {'team': TEAM_NAME[1], 'index': 1, 'roster': 0, 'dressed_skaters': 0, 'dressed_goalies': 0,
                     'ok': False,
                     'issues': ['0 skaters dressed (should be 18)', '0 goalies dressed (should be 2)',
                                'on the team but without an NHL roster row (not dressable): F2 L2']}
        else:
            entry = {'team': TEAM_NAME[t], 'index': t, 'roster': 0, 'dressed_skaters': 0, 'dressed_goalies': 0,
                     'ok': False, 'issues': ['0 skaters dressed (should be 18)', '0 goalies dressed (should be 2)']}
        exp.append(entry)
    got = m.teams()
    assert got == exp
    assert got == m.teams(league='nhl')   # explicit key == no-arg behaviour
    assert set(got[0]) == {'team', 'index', 'roster', 'dressed_skaters', 'dressed_goalies', 'ok', 'issues'}


def test_league_teams_ahl_fake():
    # team 37: 3 players (2 with rows, 1 without); team 40: 1 player, no rows
    # (circuit_9-style: players exist but cannot take rows); team 41+: shells.
    m = make_model([(37, [0, 1]), (37, [1]), (40, []), (37, []), (0, [])],
                   [{'dXSB': 36, 'toWX': 1, 'ob66': 1},
                    {'dXSB': 36, 'toWX': 1, 'ob66': 0},
                    {'dXSB': 36, 'toWX': 0}],
                   names={37: 'Alpha', 40: 'Beta'})
    stub_summary(m, {0: 'C', 1: 'G', 2: 'C', 3: 'C', 4: 'C'})
    out = m.teams(league='ahl')
    assert [e['number'] for e in out] == list(range(37, 69))   # ascending, shells included
    assert all(e['info_only'] for e in out)
    assert all(set(e) == {'team', 'number', 'name', 'players', 'roster_rows', 'roster', 'dressed',
                          'issues', 'info_only'} for e in out)
    e37, e40, e41 = out[0], out[3], out[4]
    assert (e37['team'], e37['name'], e37['players'], e37['roster_rows'], e37['roster'], e37['dressed']) == \
        ('37', 'Alpha', 3, 2, 2, 1)                            # players > roster: one without a row
    # issue #12: the measured AHL rules name the league in the messages
    assert e37['issues'] == ['1 skaters dressed (AHL rule: should be 18)',
                             '0 goalies dressed (AHL rule: should be 2)',
                             'on the team but without a roster row (not dressable): F3 L3']
    assert (e40['team'], e40['name'], e40['players'], e40['roster_rows'], e40['roster'], e40['dressed']) == \
        ('40', 'Beta', 1, 0, 0, 0)                             # players but no roster rows
    assert e40['issues'] == ['0 skaters dressed (AHL rule: should be 18)',
                             '0 goalies dressed (AHL rule: should be 2)',
                             'on the team but without a roster row (not dressable): F2 L2']
    assert (e41['team'], e41['players'], e41['roster_rows'], e41['dressed']) == ('41', 0, 0, 0)
    assert e41['name'] == 'Team 41'                            # fake has no kOtt name -> placeholder
    # shells: the rule check still runs (a 0/0 dressed team is not 18/2)
    assert all(e['issues'] == ['0 skaters dressed (AHL rule: should be 18)',
                               '0 goalies dressed (AHL rule: should be 2)'] for e in out[4:])


def test_shared_row_league_lists_players_of_other_clubs():
    """Issue 19 follow-up: a national team's roster rows hold players of other
    clubs. Team 320 (team0 319): rows 0 and 1 hold players whose own dXSB is an
    NHL club; row 2 is held by TWO player records sharing one wBIz - both are
    listed - and is dressed, and the dressed counts are per row, so the team
    shows 2 dressed skaters, not 3. Row 3 has no toWX: not a roster row."""
    m = make_model([(1, [0]), (2, [1]), (5, [2]), (6, [2])],
                   [{'dXSB': 319, 'toWX': 1, 'XSWT': 100, 'ob66': 1},
                    {'dXSB': 319, 'toWX': 1, 'XSWT': 200, 'ob66': 0},
                    {'dXSB': 319, 'toWX': 1, 'XSWT': 300, 'ob66': 1},
                    {'dXSB': 319, 'toWX': 0, 'XSWT': 400}],
                   names={320: 'Canada'},
                   w2k={10: [100], 20: [200], 30: [300]},   # wBIz -> row keys, as d.maps() returns
                   wbiz=[10, 20, 30, 30])                    # players 2 and 3 share wBIz 30
    stub_summary(m, {0: 'C', 1: 'G', 2: 'C', 3: 'C'})
    page = leagueteams.roster_for(m, 320)
    assert [p['id'] for p in page['players']] == [0, 2, 3, 1]   # F dressed, F dressed (shared pair), G undressed
    assert [p['club'] for p in page['players']] == ['ANA', 'CGY', 'CAR', 'WPG']
    assert (page['dressed_skaters'], page['dressed_goalies']) == (2, 0)   # per row: rows 0 + 2, not 3 entries
    assert page['not_dressable'] == [] and page['info_only'] and page['line_editable']   # issue 22: lines editable from the rows
    assert page['from_rows'] is True
    assert len(page['notes']) == 1 and 'roster rows' in page['notes'][0]
    lst = {e['number']: e for e in leagueteams.league_teams(m, 'national')}
    assert (lst[320]['players'], lst[320]['roster_rows'], lst[320]['dressed']) == (4, 3, 2)
    assert lst[319]['players'] == 0 and lst[319]['roster_rows'] == 0      # neighbouring shells stay empty


def test_club_league_page_payload_unchanged():
    """The club-league page keeps the own-player code path exactly (issue 19
    follow-up): same payload keys, same entry keys, no club / shared_row /
    notes additions, and the same values as before the shared-row work."""
    m = make_model([(37, [0]), (37, [1])],
                   [{'dXSB': 36, 'toWX': 1, 'ob66': 1, 'ob0': 3},
                    {'dXSB': 36, 'toWX': 1, 'ob66': 0}],
                   names={37: 'Alpha'})
    stub_summary(m, {0: 'C', 1: 'C'})
    page = leagueteams.roster_for(m, 37)
    assert set(page) == {'team', 'players', 'not_dressable', 'dressed_skaters', 'dressed_goalies',
                         'issues', 'info_only', 'line_editable'}
    base = {'id': None, 'first': None, 'last': None, 'team': '', 'age': 30, 'pos': 'C',
            'kind': 'S', 'edited': False}
    assert page['players'] == [
        dict(base, id=0, first='F0', last='L0', row=0, dressed=True, slots=3, group='F'),
        dict(base, id=1, first='F1', last='L1', row=1, dressed=False, slots=0, group='F')]
    assert page['not_dressable'] == []
    assert (page['dressed_skaters'], page['dressed_goalies']) == (1, 0)
    assert page['issues'] == ['1 skaters dressed (AHL rule: should be 18)',
                              '0 goalies dressed (AHL rule: should be 2)']
    assert page['info_only'] and page['line_editable']


def test_wbiz_zero_rows_count_as_empty():
    """Issue 19 follow-up: wBIz 0 is the "no game id" bucket (thousands of
    players share it), so a row whose key resolves to wBIz 0 cannot name one
    player: it counts as empty - no entry on the page, still counted in
    roster_rows, and not counted in the dressed counts even with the dressed
    bit set (the list's dressed column keeps counting the bit, exactly as it
    does for a dressed row without players in the club leagues)."""
    m = make_model([(1, [0]), (0, [])],
                   [{'dXSB': 319, 'toWX': 1, 'XSWT': 100, 'ob66': 1},   # a real player, dressed
                    {'dXSB': 319, 'toWX': 1, 'XSWT': 200, 'ob66': 1}],   # bucket row, dressed bit set
                   names={320: 'Canada'},
                   w2k={10: [100], 0: [200]},                            # wBIz 0 owns key 200
                   wbiz=[10, 0])                                          # player 1 sits in the wBIz 0 bucket
    stub_summary(m, {0: 'C', 1: 'C'})
    page = leagueteams.roster_for(m, 320)
    assert [p['id'] for p in page['players']] == [0]
    assert (page['dressed_skaters'], page['dressed_goalies']) == (1, 0)   # the dressed bucket row is not counted
    lst = {e['number']: e for e in leagueteams.league_teams(m, 'national')}
    assert (lst[320]['players'], lst[320]['roster_rows'], lst[320]['dressed']) == (1, 2, 2)


def test_rule_less_league_stays_info_only():
    # issue #12: classic has no measured rules, so the listing must stay info
    # only and never report a problem - even for a team that would produce
    # issues in the AHL fake above (no dressed goalie, an empty row, a player
    # without a row). Issue 19 follow-up: classic is a shared-row league, so
    # the rows resolve to players through the inverted maps.
    m = make_model([(285, [0]), (285, [])],
                   [{'dXSB': 284, 'toWX': 1, 'XSWT': 500, 'ob66': 1},
                    {'dXSB': 284, 'toWX': 1, 'XSWT': 501}],
                   names={285: 'Legends'},
                   w2k={10: [500], 11: [501]},
                   wbiz=[10, 11])
    stub_summary(m, {0: 'C', 1: 'C'})
    out = m.teams(league='classic')
    assert [e['number'] for e in out] == list(range(279, 316))
    assert all(e['info_only'] for e in out)
    assert all(e['issues'] == [] for e in out)
    e = next(e for e in out if e['number'] == 285)   # the fixture's team
    assert (e['players'], e['roster_rows'], e['roster'], e['dressed']) == (2, 2, 1, 1)


def test_unknown_league_key_rejected():
    m = make_model([], [])
    for key in ('nope', 'unknown', '', '37', 'NHL', 'a\\..b'):
        with pytest.raises(ValueError, match='unknown league'):
            m.teams(league=key)


def test_api_teams_route_whitelist():
    """End to end (real handler, ephemeral loopback port): league is validated
    against the registry keys; anything else 400s; nhl/no-param is unchanged."""
    import server

    m = make_model([], [])
    stub_summary(m, {})
    server.STATE['m'] = m
    srv = ThreadingHTTPServer(('127.0.0.1', 0), server.H)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def get(path):
        try:
            with urlopen('http://127.0.0.1:%d%s' % (port, path)) as r:
                return r.status, json.loads(r.read())
        except HTTPError as e:
            return e.code, json.loads(e.read())

    try:
        code, body = get('/api/leagues')
        assert code == 200 and body['leagues'] == leagueteams.league_list()
        code, body = get('/api/teams')
        assert code == 200 and set(body) == {'teams'} and len(body['teams']) == 32
        code, body = get('/api/teams?league=nhl')
        assert code == 200 and set(body) == {'teams'}
        for bad in ('/api/teams?league=unknown', '/api/teams?league=',
                    '/api/teams?league=37', '/api/teams?league=..%2fserver.py'):
            code, body = get(bad)
            assert code == 400 and 'unknown league' in body['error'], (bad, code, body)
    finally:
        srv.shutdown()
        srv.server_close()
        server.STATE['m'] = None
