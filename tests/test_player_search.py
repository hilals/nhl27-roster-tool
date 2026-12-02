"""Tests for the global player search: index fields, filters, sorting, legacy parity,
index refresh, and the /api/players route (issue #34, plan item 34).

No game or save needed: a small fake player table stands in for the DB (the
same approach as tests/test_league_teams.py). One performance test runs
against a real throwaway save when NHL27_TEST_SAVE points at one (skipped
otherwise, e.g. on CI).
"""
import json
import os
import threading
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

import leagueteams
import model
import searchindex
import sync
import xfactors27
from leagues import league_of


def P(number, dbbw, first, last, gk, grkp, birth, kind=None, ovr=0, role=0, pot=2, xf=()):
    """One fixture player: number=dXSB, dbbw=dbBW (owner), gk=gkKW position
    code, grkp=hand (1=R), birth year, kind 'S'/'G'/None (None = no rating row),
    xf = NHL 27 X-Factors as (code, level) pairs, stored like the game does."""
    rating = None
    if kind:
        rating = {'hFLF': ovr, 'QoMA': role, 'mBef': pot}
        xfactors27.write(rating.__setitem__, xf)
    return {'number': number, 'dbbw': dbbw, 'first': first, 'last': last,
            'gk': gk, 'grkp': grkp, 'birth': birth, 'kind': kind, 'rating': rating}


PLAYERS = [
    P(5, 5, 'Al', 'Ache', 1, 1, 1996, 'S', ovr=92, role=1, pot=1, xf=[(6, 3), (11, 1)]),   # 0 NHL C, 6 at Elite + 11
    P(5, 5, 'Bo', 'Bolt', 2, 0, 1991, 'S', ovr=85, role=2, pot=2, xf=[(12, 2), (13, 2)]),  # 1 NHL LW lefty
    P(10, 10, 'Cy', 'Cone', 1, 1, 2001, 'S', ovr=99, role=1, pot=1, xf=[(6, 1)]),          # 2 NHL C, 6 at Specialist
    P(10, 10, 'De', 'Dee', 6, 1, 1994, 'G', ovr=90, role=1, pot=2, xf=[(29, 3)]),           # 3 NHL goalie, 29 at Elite
    P(37, 5, 'El', 'Edge', 3, 0, 2003, 'S', ovr=74, role=3, pot=2),                   # 4 AHL RW, owned by team #5
    P(40, 10, 'Fa', 'Far', 4, 1, 1999, 'S', ovr=70, role=2, pot=5),                   # 5 AHL LD on team #40
    P(69, 0, 'Gi', 'Gin', 1, 1, 2004, 'S', ovr=66, role=3, pot=2),                    # 6 ECHL, no owner -> other
    P(70, 5, 'Ha', 'How', 3, 0, 2005, 'S', ovr=68, role=3, pot=1),                    # 7 ECHL prospect (owner + young)
    P(0, 5, 'Ivan', 'Ito', 1, 1, 1993, 'S', ovr=65, role=4, pot=5),                   # 8 free agent
    P(0, 0, 'Jo', 'Jee', 6, 0, 2000, 'G', ovr=55, role=5, pot=5),                     # 9 free-agent goalie
    P(379, 0, 'Ka', 'Kay', 2, 1, 1998, 'S', ovr=62, role=3, pot=2),                   # 10 unknown-bucket team
    P(32, 32, 'Lo', 'Low', 1, 1, 1995, kind=None),                                    # 11 NHL player with no rating row
    P(1, 1, 'Mi', 'Max', 4, 0, 1990, 'S', ovr=50, role=5, pot=5),                     # 12 oldest, lowest ovr
    P(37, 5, 'Ni', 'Nor', 6, 1, 2002, 'G', ovr=78, role=2, pot=2, xf=[(29, 1)]),      # 13 AHL goalie, 29 at Specialist
    P(0, 0, 'Ne', 'Wly', 1, 1, 2006, 'S', ovr=60, role=3, pot=2),                     # 14 stands in for a created FA (id >= 56000 in a real save)
    P(0, 0, '', '', 0, 1, 1950, kind=None),                                           # 15 zero-padded record (empty names)
]
CLUBS = {37: 'Alpha', 40: 'Beta', 69: 'Gamma', 70: 'Delta', 379: 'Mystery'}


class FakeDB:
    def __init__(self, players):
        self.players = players
        self.P = type('P', (), {'n': len(players)})()

    def player_get(self, i, tag):
        p = self.players[i]
        if tag == 'dXSB':
            return p['number']
        if tag == 'dbBW':
            return p['dbbw']
        if tag == 'gkKW':
            return p['gk']
        if tag == 'GRkp':
            return p['grkp']
        if tag == 'qFnd':
            return p['birth'] - 1900
        raise AssertionError('unexpected player column %r' % tag)


def make_model(players=None, names=None):
    """Model with a fake DB: real level/age/team_tri/parent_tri/POS code, stubbed
    rating lookup. The search index is built exactly like Model.__init__ does.
    Player dicts are deep-copied so mutations in one test (edits, appends) can
    never leak into the global PLAYERS fixture used by the next test."""
    players = [dict(p) for p in (players if players is not None else PLAYERS)]
    for p in players:
        if p['rating'] is not None:
            p['rating'] = dict(p['rating'])
    m = model.Model.__new__(model.Model)
    m.d = FakeDB(players)
    m.names = names if names is not None else [(p['first'], p['last']) for p in players]
    m.club_name = lambda t: CLUBS.get(t, 'Team %d' % t)
    m.rows = lambda i: (players[i]['kind'], i if players[i]['kind'] else None)
    m.g = lambda kind, r, col: (players[r]['rating'] or {}).get(col, 0)
    m.edited = set()
    m.sidx = searchindex.PlayerIndex(m)
    m.sidx_touched = set()
    m.sidx_stale = False
    return m


@pytest.fixture
def m():
    return make_model()


def ids(res):
    rows = res[0] if isinstance(res, tuple) else res   # m.search returns (rows, total)
    return [r['id'] for r in rows]


def all_levels(m, **kw):
    kw.setdefault('limit', 1000)
    return m.search(lvl='all', **kw)


# ---- index build
def test_index_rows_fields(m):
    r0 = m.sidx.rows[0]
    assert {k: r0[k] for k in ('number', 'team', 'club', 'lvl', 'league', 'pos', 'age', 'hand')} == \
        {'number': 5, 'team': sync.TEAM_NAME[4], 'club': sync.TEAM_NAME[4], 'lvl': 'nhl', 'league': 'nhl',
         'pos': 'C', 'age': 30, 'hand': 'R'}
    assert r0['xf'] == [{'code': 6, 'level': 3}, {'code': 11, 'level': 1}] and r0['ovr'] == 92
    assert r0['namekey'] == 'al ache' and r0['kind'] == 'S' and r0['edited'] is False
    # non-NHL club and league come from the registry, club name from the (fake) kOtt pass
    r6, r7 = m.sidx.rows[6], m.sidx.rows[7]
    assert (r6['league'], r6['club'], r6['lvl']) == ('echl', 'Gamma', 'other')
    assert (r7['league'], r7['club'], r7['lvl'], r7['parent']) == ('echl', 'Delta', 'pros', sync.TEAM_NAME[4])
    # free agent and unknown bucket
    r8, r10 = m.sidx.rows[8], m.sidx.rows[10]
    assert (r8['team'], r8['club'], r8['league']) == ('', 'Free agent', 'unknown')
    assert (r10['league'], r10['club'], r10['league_name'] != '') == ('unknown', 'Mystery', True)
    # hand rule: GRkp 1 -> R else L
    assert m.sidx.rows[1]['hand'] == 'L' and m.sidx.rows[13]['hand'] == 'R'
    # no rating row: kind absent values, never a crash
    r11 = m.sidx.rows[11]
    assert r11['kind'] is None and r11['ovr'] is None and r11['xf'] is None
    assert len(m.sidx.rows) == len(PLAYERS)


def test_index_rows_are_shared_references():
    m = make_model()
    before = m.sidx.rows[2]
    m.search(q='', lvl='all')
    assert m.sidx.rows[2] is before   # search returns the index rows, no copies


# ---- filters, each alone
def test_league_filter(m):
    assert set(ids(all_levels(m, league='ahl'))) == {4, 5, 13}
    assert set(ids(all_levels(m, league='echl'))) == {6, 7}
    assert set(ids(all_levels(m, league='nhl'))) == {0, 1, 2, 3, 12}   # 11 has no rating row
    assert set(ids(all_levels(m, league='unknown'))) == {8, 9, 10, 14}    # FAs/unknown bucket (route rejects the key; model accepts it)


def test_fa_filter(m):
    rows, _ = all_levels(m, fa=True)
    assert set(ids(rows)) == {8, 9, 14}
    assert all(r['number'] == 0 and r['club'] == 'Free agent' for r in rows)


def test_hand_filter(m):
    assert set(ids(all_levels(m, hand='L'))) == {1, 4, 7, 9, 12}
    assert set(ids(all_levels(m, hand='R'))) == {0, 2, 3, 5, 6, 8, 10, 13, 14}


def test_xf_filter(m):
    assert set(ids(all_levels(m, xf=6))) == {0, 2}                      # any level, any slot
    assert set(ids(all_levels(m, xf=6, xflvl=3))) == {0}                # only Elite
    assert set(ids(all_levels(m, xf=6, xflvl=1))) == {2}                # only Specialist
    assert set(ids(all_levels(m, xf=11))) == {0}                        # second slot
    assert set(ids(all_levels(m, xf=29))) == {3, 13}                    # goalies
    assert set(ids(all_levels(m, xf=29, xflvl=2))) == set()
    assert set(ids(all_levels(m, xf=99))) == set()                      # code nobody has
    assert set(ids(all_levels(m, xflvl=3))) == set(ids(all_levels(m)))  # a level without an ability filters nothing


def test_position_filter(m):
    assert set(ids(all_levels(m, pos='G'))) == {3, 9, 13}
    assert set(ids(all_levels(m, pos='D'))) == {5, 12}
    assert set(ids(all_levels(m, pos='F'))) == {0, 1, 2, 4, 6, 7, 8, 10, 14}  # F = C/LW/RW


def test_q_substring(m):
    assert set(ids(all_levels(m, q='e'))) == {0, 2, 3, 4, 9, 14}
    assert ids(all_levels(m, q='kay')) == [10]
    assert ids(all_levels(m, q='; <>&')) == []                          # adversarial: no crash, no match
    assert ids(all_levels(m, q='é')) == []                              # UTF-8 passes through as a substring


def test_age_range(m):
    assert set(ids(all_levels(m, agemin=30))) == {0, 1, 3, 8, 12}       # 11 (age 31) is unrated
    assert set(ids(all_levels(m, agemax=21))) == {7, 14}
    assert set(ids(all_levels(m, agemin=20, agemax=36))) == {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 13, 14}


def test_ovr_range(m):
    assert set(ids(all_levels(m, ovmin=85, ovmax=90))) == {1, 3}        # inclusive both ends
    assert set(ids(all_levels(m, ovmin=99))) == {2}
    assert set(ids(all_levels(m, ovmax=50))) == {12}                     # only Max at 50; Jee is 55


def test_team_filter(m):
    # legacy semantics: on that NHL team, OR non-NHL owned (parent) by that team
    assert set(ids(all_levels(m, team=sync.TEAM_NAME[4]))) == {0, 1, 4, 7, 8, 13}
    assert set(ids(m.search(lvl='nhl', team=sync.TEAM_NAME[9], limit=1000))) == {2, 3}
    assert set(ids(all_levels(m, team='40'))) == {5}                    # non-NHL club by number
    assert set(ids(all_levels(m, team='37'))) == {4, 13}
    assert set(ids(m.search(team='ZebraTeam', lvl='all', limit=1000))) == set()   # nonsense: matches nothing


def test_combined_filters(m):
    assert set(ids(all_levels(m, league='ahl', hand='L'))) == {4}
    assert set(ids(all_levels(m, league='ahl', pos='G', hand='R'))) == {13}
    assert set(ids(all_levels(m, fa=True, q='wly'))) == {14}
    assert set(ids(all_levels(m, league='echl', agemin=30))) == set()
    assert set(ids(all_levels(m, league='nhl', ovmin=95))) == {2}      # only Cone 99 clears 95


def test_empty_ranges_mean_any(m):
    # Review round 1 (#34): default age/ovr ranges must not constrain, or
    # 'Everyone' and name search would hide players whose stored birth year
    # computes to an age over 99 (legends, special records) that the old
    # linear scan showed.
    m2 = make_model(players=list(PLAYERS) + [
        P(0, 0, 'Old', 'Timer', 1, 1, 1900, 'S', ovr=70, role=3, pot=2),   # age 126
    ])
    rows, total = all_levels(m2)
    assert total == 15 and len(rows) == 15                # the 126-year-old is still listed
    assert ids(m2.search(q='timer', lvl='all', limit=100)) == [16]          # ... and name-searchable
    assert 16 not in ids(all_levels(m2, agemax=99))        # explicit bounds still constrain
    assert 16 in ids(all_levels(m2, ovmin=50, ovmax=80))


def test_sandbox_debug_names_hidden():
    # EA sandbox debug placeholders are literally named like SDB_CLASS_NAME_11.
    # Real names never contain an underscore, so underscore-named rows are hidden
    # at QUERY time (issue #34, restoring the #53 guard on the index path) - never
    # in rebuild(), which would break the PlayerIndex.rows[i] == player i invariant.
    m2 = make_model(players=list(PLAYERS) + [
        P(0, 0, 'SDB_CLASS_STRENGTHS_11', 'SDB_CLASS_NAME_11', 1, 1, 1999, 'S', ovr=90, role=1, pot=1),
    ])
    rows, total = all_levels(m2)
    assert total == 14                                     # SDB row hidden; the 14 real players are untouched
    assert 16 not in ids(rows)
    assert ids(m2.search(q='sdb', lvl='all', limit=100)) == []   # not findable by name either
    assert len(m2.sidx.rows) == 17                         # build-time kept it (rows[i] == i preserved)
    assert m2.sidx.rows[16]['first'] == 'SDB_CLASS_STRENGTHS_11'


# ---- sorting and limit
def test_sorts_and_limit(m):
    rows, total = all_levels(m, sort='ovr', desc=True)
    assert total == 14 and len(rows) == 14
    assert [r['ovr'] for r in rows] == [99, 92, 90, 85, 78, 74, 70, 68, 66, 65, 62, 60, 55, 50]
    asc, _ = all_levels(m, sort='ovr', desc=False)
    assert [r['ovr'] for r in asc] == list(reversed([r['ovr'] for r in rows]))

    byname, _ = all_levels(m, sort='name', desc=False)
    assert [r['last'] for r in byname] == ['Ache', 'Bolt', 'Cone', 'Dee', 'Edge', 'Far', 'Gin', 'How',
                                           'Ito', 'Jee', 'Kay', 'Max', 'Nor', 'Wly']

    def nondecreasing(pairs, key):
        vals = [key(p) for p in pairs]
        return all(a <= b for a, b in zip(vals, vals[1:]))

    club, _ = all_levels(m, sort='club', desc=True)
    assert nondecreasing(list(reversed(club)), lambda s: (s['club'].lower(), s['last'].lower()))
    team, _ = all_levels(m, sort='team', desc=False)
    assert nondecreasing(team, lambda s: s['team'])
    age, _ = all_levels(m, sort='age', desc=False)
    assert nondecreasing(age, lambda s: (s['age'], -s['ovr']))
    pos, _ = all_levels(m, sort='pos', desc=False)
    order = {'C': 0, 'LW': 1, 'RW': 2, 'LD': 3, 'RD': 4, 'G': 5}
    assert nondecreasing(pos, lambda s: (order.get(s['pos'], 9), -s['ovr']))
    role, _ = all_levels(m, sort='role', desc=False)
    assert nondecreasing(role, lambda s: (8 - s['role'], s['ovr']))
    pot, _ = all_levels(m, sort='pot', desc=False)
    potorder = {'LOW': 0, 'MED': 1, 'HIGH': 2}
    assert nondecreasing(pot, lambda s: (potorder.get(s['pot'], -1), s['ovr']))

    top5, tot = m.search(lvl='all', limit=5, sort='ovr', desc=True)
    assert len(top5) == 5 and tot == 14
    unknown, _ = m.search(lvl='all', limit=1000, sort='bogus', desc=False)   # unknown sort: ovr fallback
    assert ids(unknown) == ids(all_levels(m, sort='ovr', desc=False))


def test_result_rows_carry_new_keys(m):
    for r in all_levels(m)[0]:
        assert set(r) >= {'number', 'league', 'league_name', 'hand', 'id', 'first', 'last',
                          'team', 'pos', 'age', 'kind', 'edited', 'club'}
        assert isinstance(r['number'], int)


# ---- legacy parity: the index search must agree with the old linear scan,
# replayed here from the raw fixture (independent of model.search).
def legacy_scan(m, q='', team='', pos='', nhl_only=True, limit=200, sort='ovr', desc=True, lvl=None):
    if lvl is None:
        lvl = 'nhl' if nhl_only else 'all'
    POSO = {'C': 0, 'LW': 1, 'RW': 2, 'LD': 3, 'RD': 4, 'G': 5}
    POTO = {'LOW': 0, 'MED': 1, 'HIGH': 2}
    rows = []
    for i, p in enumerate(m.d.players):
        first, last = m.names[i]
        if not last and not first:
            continue
        t = p['number']
        age = 2026 - p['birth']
        lvl_i = 'nhl' if 1 <= t <= 32 else ('ahl' if 37 <= t <= 68
                                            else ('pros' if t >= 69 and p['dbbw'] and age <= 29 else 'other'))
        if lvl != 'all' and lvl_i != lvl:
            continue
        tri = sync.TEAM_NAME.get(t - 1, '') if 1 <= t <= 32 else ''
        par = sync.TEAM_NAME.get(p['dbbw'] - 1, '') if 1 <= p['dbbw'] <= 32 else ''
        if team and tri != team and (lvl_i == 'nhl' or par != team):
            continue
        ql = q.strip().lower()
        if ql and ql not in (first + ' ' + last).lower():
            continue
        kind = p['kind']
        if not kind:
            continue
        ps = model.POS.get(p['gk'], '?')
        if pos and ps != pos and not (pos == 'F' and ps in ('C', 'LW', 'RW')) and not (pos == 'D' and ps in ('LD', 'RD')):
            continue
        rt = p['rating']
        rows.append({'id': i, 'last': last, 'team': tri, 'age': age, 'pos': ps,
                     'role': rt['QoMA'], 'pot': model.pot_tag(rt['mBef']),
                     'club': tri if tri else ('Free agent' if not t else m.club_name(t)),
                     'ovr': rt['hFLF']})
    key = {'name': lambda s: (s['last'].lower(),), 'team': lambda s: (s['team'], s['last'].lower()),
           'club': lambda s: (s['club'].lower(), s['last'].lower()),
           'pos': lambda s: (POSO.get(s['pos'], 9), -s['ovr']), 'age': lambda s: (s['age'], -s['ovr']),
           'role': lambda s: ((8 - s['role'] if s['role'] else -1), s['ovr']),
           'pot': lambda s: (POTO.get(s['pot'], -1), s['ovr']),
           'ovr': lambda s: (s['ovr'], s['last'].lower())}.get(sort) or (lambda s: (s['ovr'], s['last'].lower()))
    rows.sort(key=key, reverse=bool(desc))
    return rows[:limit], len(rows)


@pytest.mark.parametrize('kw', [
    {},
    {'q': 'e'},
    {'team': sync.TEAM_NAME[4]},
    {'pos': 'F'},
    {'lvl': 'all'},
    {'q': '', 'team': sync.TEAM_NAME[9]},
    {'sort': 'name', 'desc': False},
    {'sort': 'ovr', 'desc': False, 'lvl': 'all'},
    {'q': 'a', 'lvl': 'all', 'limit': 5},
])
def test_legacy_no_params_and_call_shapes_match(m, kw):
    got_l, got_n = m.search(**kw)
    ref_l, ref_n = legacy_scan(m, **kw)
    assert (ids(got_l), got_n) == (ids(ref_l), ref_n), kw


# ---- index refresh
def test_edit_patches_row_without_rebuild(m):
    before = m.sidx.rows[0]
    m.d.players[0]['rating']['hFLF'] = 99          # simulate an ovr edit
    m.sidx_touch(0)
    m.search(q='ache', lvl='nhl')
    assert m.sidx.rows[0] is before                # patched in place, no rebuild
    assert before['ovr'] == 99
    top, _ = m.search(lvl='nhl', limit=1000, sort='ovr', desc=True)
    assert ids(top)[:2] == [2, 0]                  # cone (99) then ache (99, name tie-break)


def test_structural_rebuild_sees_new_player(m):
    m.d.players.append(P(0, 0, 'Zed', 'Zap', 1, 0, 2008, 'S', ovr=61, role=3, pot=2))
    m.d.P.n = len(m.d.players)                     # the real DB creates into the zero-pad gap; the fake grows its table
    m.names.append(('Zed', 'Zap'))
    assert ids(m.search(q='zap', lvl='all', limit=100)) == []   # not in the index yet
    m.sidx_structural()
    rows, total = m.search(q='zap', lvl='all', limit=100)
    assert ids(rows) == [16] and total == 1
    r = m.sidx.rows[16]
    assert (r['club'], r['league'], r['kind'], r['ovr'], r['hand']) == ('Free agent', 'unknown', 'S', 61, 'L')


def test_created_player_found_by_name_league_fa(m):
    # player 14 stands in for a tool-created free agent
    assert ids(m.search(q='wly', lvl='all', limit=100)) == [14]
    r = m.sidx.rows[14]
    assert (r['club'], r['league'], r['kind'], r['ovr']) == ('Free agent', 'unknown', 'S', 60)
    assert set(ids(all_levels(m, fa=True))) == {8, 9, 14}


def test_detail_fields_match_index_rows(m):
    for i in (0, 8, 10, 13):
        assert searchindex.detail_fields(m, i) == \
            {k: m.sidx.rows[i][k] for k in ('number', 'league', 'league_name', 'hand')}
    assert searchindex.detail_fields(m, 8)['league'] == 'unknown'
    assert searchindex.detail_fields(m, 13)['league_name'] == league_of(37).name


# ---- route (real handler on an ephemeral loopback port, like test_league_teams)
def test_api_players_route():
    import server

    m = make_model()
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
        code, body = get('/api/players')
        assert code == 200 and set(body) == {'players', 'total'}
        assert body['total'] > 0
        for p in body['players']:
            assert 'number' in p and 'league' in p and 'league_name' in p and 'hand' in p
        code, body = get('/api/players?league=ahl&lvl=all')
        assert code == 200 and all(p['league'] == 'ahl' for p in body['players'])
        code, body = get('/api/players?fa=1&lvl=all')
        assert code == 200 and all(p['number'] == 0 for p in body['players'])
        code, body = get('/api/players?lvl=all&hand=L')
        assert code == 200 and all(p['hand'] == 'L' for p in body['players'])
        code, body = get('/api/players?lvl=all&xf=6')
        assert code == 200 and all(any(a['code'] == 6 for a in p['xf']) for p in body['players'])
        code, body = get('/api/players?lvl=all&xf=6&xflvl=3')
        assert code == 200 and [p['id'] for p in body['players']] == [0]
        code, body = get('/api/players?lvl=all&agemin=&agemax=&ovmin=&ovmax=')
        assert code == 200 and body['total'] == 14        # empty range params = 'any', not a 400
        code, body = get('/api/players?lvl=all&limit=3')
        assert code == 200 and len(body['players']) == 3 and body['total'] == 14
        for bad, frag in (('/api/players?league=bogus', 'unknown league'),
                          ('/api/players?league=unknown', 'unknown league'),   # bucket key is not routable
                          ('/api/players?league=', 'unknown league'),
                          ('/api/players?hand=Q', "hand must be 'R' or 'L'"),
                          ('/api/players?agemin=abc', 'agemin must be a whole number'),
                          ('/api/players?ovmax=xyz', 'ovmax must be a whole number'),
                          ('/api/players?xf=-3', 'xf must be >= 0'),
                          ('/api/players?xf=6&xflvl=4', 'xflvl must be 0 (any) or 1-3'),
                          ('/api/players?xflvl=x', 'xflvl must be a whole number')):
            code, body = get(bad)
            assert code == 400 and frag in body['error'], (bad, code, body)
    finally:
        srv.shutdown()
        srv.server_close()
        server.STATE['m'] = None


# ---- performance on a real throwaway save (skipped unless NHL27_TEST_SAVE is set)
def test_full_save_performance(real_save, capsys):
    real = os.path.realpath(real_save)
    sav, wr = model.SAVES, model.WRITABLE
    model.SAVES = os.path.dirname(real)
    model.WRITABLE = [os.path.basename(real)]          # the fixture copy, named 'slot'
    try:
        import time
        t0 = time.perf_counter()
        m = model.Model(os.path.basename(real))        # index is built in the constructor
        build_ms = (time.perf_counter() - t0) * 1000
        _full_save_performance(m, build_ms)
    finally:
        model.SAVES, model.WRITABLE = sav, wr


def _full_save_performance(m, build_ms):
    import time

    worst = 0.0
    for sort in ('name', 'team', 'club', 'pos', 'age', 'role', 'pot', 'ovr'):
        for _ in range(2):
            t0 = time.perf_counter()
            m.search(lvl='all', limit=1000, sort=sort)
            worst = max(worst, (time.perf_counter() - t0) * 1000)
    assert worst < 300, 'full-DB query took %.0f ms (budget 300 ms)' % worst

    top, _ = m.search(lvl='all', limit=1, sort='ovr')
    i, ovr = top[0]['id'], top[0]['ovr']
    m.edit(i, {'ovr': min(99, ovr + 1)})
    t0 = time.perf_counter()
    m.search(q=top[0]['last'], lvl='all', limit=100)
    patch_ms = (time.perf_counter() - t0) * 1000
    assert patch_ms < 300

    m.sidx_structural()
    t0 = time.perf_counter()
    m.search(lvl='all', limit=1000, sort='name')
    rebuild_ms = (time.perf_counter() - t0) * 1000
    assert rebuild_ms < 300

    print('perf: index %.0f ms over %d records; worst full-DB query %.0f ms; '
          'post-edit query %.0f ms; post-structural rebuild %.0f ms'
          % (build_ms, m.d.P.n, worst, patch_ms, rebuild_ms))
