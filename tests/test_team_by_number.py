"""Tests for GET /api/team?n=<team number> (issue #9, plan item 09).

No game or save needed: small fakes stand in for the DB tables (the same
approach as tests/test_league_teams.py, which this file mirrors). One test
spins up the real request handler on an ephemeral loopback port to check the
route end to end, including the 400 validation. The NHL assertions compare
against model.team(tri) run on the same fake, so any drift in the NHL path
shows up here.
"""
import json
import threading
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

import model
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
    """Minimal stand-in for rostermod.DB: players are (dXSB, row indices) pairs."""

    def __init__(self, players, rows):
        self.P = type('P', (), {'n': len(players), 'rec_cnt': len(players)})()
        self.players = players
        self.E = FakeRows(rows)
        self.ef = {f[0]: (f[1], f[2]) for f in self.E.fields}

    def get(self, T, f, r, col):
        if T is self.E:
            return self.E.rows[r].get(col, 0)
        raise AssertionError('unexpected table in d.get')

    def in_use(self, r):                  # rostermod.DB.in_use; the fake has no row whose toWX is 0
        return self.get(self.E, None, r, 'toWX') > 0

    def maps(self):                       # same shape as rostermod.DB.maps: (w2k, k2rows)
        return {}, {}                     # the shared-row leagues (issue 19 follow-up) resolve nothing here

    def player_get(self, i, tag):
        if tag == 'dXSB':
            return self.players[i][0]
        if tag == 'wBIz':
            return 0
        raise AssertionError('unexpected player column %r' % tag)

    def roster_row(self, i, team0=None):     # same signature as rostermod.DB.roster_row
        return self.players[i][1]


def make_model(players, rows, names=None):
    m = model.Model.__new__(model.Model)
    m.d = FakeDB(players, rows)
    names = names or {}
    m.club_name = lambda t: names.get(t, 'Team %d' % t)
    return m


def stub_summary(m, meta_of):
    """Deterministic player summaries. meta_of[i] = (pos, ovr); players not in
    the map get C/70 (the real summary needs the rating tables)."""
    def summary(i):
        pos, ovr = meta_of.get(i, ('C', 70))
        return {'id': i, 'first': 'F%d' % i, 'last': 'L%d' % i, 'team': '', 'age': 30,
                'pos': pos, 'kind': 'S', 'edited': False, 'ovr': ovr,
                'role': 0, 'pot': 'LOW', 'role_name': 'Unknown'}
    m.summary = summary


def combined_fixture():
    """NHL teams (number 1/2) plus AHL teams 37/40 and an empty team 41.

    ANA (team0 0): i0 C 90 dressed, i1 LW 85 not, i2 LD 80 dressed, i3 G 75 dressed.
    WPG (team0 1): i4 on the team without a row (row 4 is toWX 0 anyway).
    team 37: i5 LW 88 dressed, i6 C 85 dressed, i7 LW 90 not, i8 LD 82 dressed,
             i9 G 70 dressed, i10 G 65 row toWX 0 (not dressable).
    team 40: i11 on the team, no rows at all (row 10 is an empty team-40 row).
    team 41: nothing.
    """
    players = [(1, [0]), (1, [1]), (1, [2]), (1, [3]), (2, []),
               (37, [5]), (37, [6]), (37, [7]), (37, [8]), (37, [9]), (37, [10]), (40, [])]
    rows = [{'dXSB': 0, 'toWX': 1, 'ob66': 1},   # 0 i0
            {'dXSB': 0, 'toWX': 1, 'ob66': 0},   # 1 i1
            {'dXSB': 0, 'toWX': 1, 'ob66': 1},   # 2 i2
            {'dXSB': 0, 'toWX': 1, 'ob66': 1},   # 3 i3
            {'dXSB': 1, 'toWX': 0},              # 4 empty WPG row
            {'dXSB': 36, 'toWX': 1, 'ob66': 1},  # 5 i5
            {'dXSB': 36, 'toWX': 1, 'ob66': 1},  # 6 i6
            {'dXSB': 36, 'toWX': 1, 'ob66': 0},  # 7 i7
            {'dXSB': 36, 'toWX': 1, 'ob66': 1},  # 8 i8
            {'dXSB': 36, 'toWX': 1, 'ob66': 1},  # 9 i9
            {'dXSB': 36, 'toWX': 0},             # 10 i10 (toWX 0 -> not dressable)
            {'dXSB': 39, 'toWX': 1, 'ob66': 1}]  # 11 empty team-40 row
    m = make_model(players, rows)
    stub_summary(m, {0: ('C', 90), 1: ('LW', 85), 2: ('LD', 80), 3: ('G', 75),
                     5: ('LW', 88), 6: ('C', 85), 7: ('LW', 90), 8: ('LD', 82),
                     9: ('G', 70), 10: ('G', 65)})
    return m


def test_nhl_number_equals_team_tri_plus_only_new_keys():
    m = combined_fixture()
    for n, tri in ((1, 'ANA'), (2, 'WPG')):
        got = m.team_by_number(n)
        extra = {'number': n, 'name': 'Team %d' % n, 'league': 'nhl', 'league_name': 'NHL', 'info_only': False}
        assert {k: got[k] for k in extra} == extra
        rest = {k: v for k, v in got.items() if k not in extra}
        assert rest == m.team(tri)     # the old payload, untouched (not_dressable included: WPG has i4)


def test_non_nhl_payload_sort_counts_and_keys():
    m = combined_fixture()
    got = m.team_by_number(37)
    assert got['team'] == '37' and got['number'] == 37
    assert got['name'] == 'Team 37' and got['league'] == 'ahl' and got['league_name'] == 'AHL'
    assert got['info_only'] is True
    # issue #12: the measured AHL rules report this team's state (it is broken
    # relative to 18 skaters + 2 goalies)
    assert got['issues'] == ['3 skaters dressed (AHL rule: should be 18)',
                             '1 goalies dressed (AHL rule: should be 2)',
                             'on the team but without a roster row (not dressable): F10 L10']
    assert [(p['id'], p['group'], p['dressed'], p['row']) for p in got['players']] == \
        [(5, 'F', True, 5), (6, 'F', True, 6), (7, 'F', False, 7),
         (8, 'D', True, 8), (9, 'G', True, 9)]   # F/D/G, dressed first, then overall desc
    assert all(set(p) == {'id', 'first', 'last', 'team', 'age', 'pos', 'kind', 'edited',
                          'ovr', 'role', 'pot', 'role_name', 'row', 'dressed', 'slots', 'group'}
               for p in got['players'])
    assert got['dressed_skaters'] == 3 and got['dressed_goalies'] == 1
    assert [p['id'] for p in got['not_dressable']] == [10]     # row with toWX 0 counts as no row


def test_players_but_no_rows_and_empty_team():
    m = combined_fixture()
    g40 = m.team_by_number(40)      # one player on the team, zero roster rows
    assert g40['players'] == [] and g40['dressed_skaters'] == 0 and g40['dressed_goalies'] == 0
    assert [p['id'] for p in g40['not_dressable']] == [11]
    assert g40['info_only'] is True and g40['team'] == '40'
    # issue #12: the AHL rules name the league; the empty team-40 row counts
    assert g40['issues'] == ['0 skaters dressed (AHL rule: should be 18)',
                             '0 goalies dressed (AHL rule: should be 2)',
                             '1 empty roster row(s)',
                             'on the team but without a roster row (not dressable): F11 L11']
    g41 = m.team_by_number(41)      # a shell: no players at all
    assert g41['players'] == [] and g41['not_dressable'] == [] and g41['dressed_skaters'] == 0
    assert g41['issues'] == ['0 skaters dressed (AHL rule: should be 18)',
                             '0 goalies dressed (AHL rule: should be 2)']


def test_unknown_bucket_rejected():
    m = make_model([], [])
    stub_summary(m, {})
    for n in (0, -3, 34, 269, 316, 426, 500, 501, 503, 577, 750, 10000):
        with pytest.raises(ValueError, match='belongs to no league'):
            m.team_by_number(n)
    # band edges of real leagues must NOT be rejected (empty fakes just give empty pages)
    for n in (1, 32, 37, 68, 382, 601):
        g = m.team_by_number(n)
        assert g['players'] == [] and g['league'] != 'unknown'


def test_api_team_route_end_to_end():
    """Real handler on an ephemeral loopback port: ?n= validates like the
    /api/teams?league= whitelist, and /api/team/<tri> stays byte-identical."""
    import server

    m = combined_fixture()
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
        code, ana = get('/api/team/ANA')
        assert code == 200 and ana == m.team('ANA')
        code, byn = get('/api/team?n=1')
        assert code == 200
        assert byn == {**ana, 'info_only': False, 'number': 1, 'name': 'Team 1',
                       'league': 'nhl', 'league_name': 'NHL'}      # old payload + only the new keys
        code, byn = get('/api/team?n=37')
        assert code == 200
        assert byn['team'] == '37' and byn['league'] == 'ahl' and byn['info_only'] is True
        # issue #12: the route returns the same league-named issues as the model
        assert byn['issues'] == ['3 skaters dressed (AHL rule: should be 18)',
                                 '1 goalies dressed (AHL rule: should be 2)',
                                 'on the team but without a roster row (not dressable): F10 L10']
        assert [(p['id'], p['group'], p['dressed']) for p in byn['players']] == \
            [(5, 'F', True), (6, 'F', True), (7, 'F', False), (8, 'D', True), (9, 'G', True)]
        assert byn['dressed_skaters'] == 3 and byn['dressed_goalies'] == 1
        assert [p['id'] for p in byn['not_dressable']] == [10]
        code, byn = get('/api/team?n=40')
        assert code == 200 and byn['players'] == [] and [p['id'] for p in byn['not_dressable']] == [11]
        for bad in ('/api/team', '/api/team?n=', '/api/team?n=abc', '/api/team?n=1.5',
                    '/api/team?n=0', '/api/team?n=-3', '/api/team?n=34', '/api/team?n=426',
                    '/api/team?n=500', '/api/team?n=503', '/api/team?n=10000'):
            code, body = get(bad)
            assert code == 400 and body.get('error'), (bad, code, body)
        code, mtl = get('/api/team/MTL')
        assert code == 200 and mtl == m.team('MTL')        # the NHL tri route is untouched
    finally:
        srv.shutdown()
        srv.server_close()
        server.STATE['m'] = None
