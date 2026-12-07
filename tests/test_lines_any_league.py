"""Any-league lines editor tests (issue #10, plan item 10).

Runs ops.lines_state / ops.set_lines on the deterministic synthetic DB
(tests/synthetic_db.py) with five team blocks - two NHL clubs (team
numbers 1 and 2) plus one AHL (37), one ECHL (69) and one CHL/OHL (99)
club - covering: the lines_state payload for each league (league key,
line_editable, name, issues, the auto guess), the unchanged NHL tri
path, the set_lines byte round trip (re-writing the current lines is a
no-op, a change is visible, restoring the original is byte-identical),
the auto-fill applied through set_lines, the pre-save rejections (a
player picked in two or more slots, the wrong position group, wrong
counts, nulls, the registry "unknown" bucket, unplayable leagues and
the rule-less cross-held ones), and the /api/lines/<segment> routes on
a throwaway 127.0.0.1 server including the 400s. Nothing touches a save
file; in-game verification on a test slot (RC5/RC6) is the remaining
step, per docs/verification.md.
"""
import json
import os
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

# Add repo directories to sys.path (unittest discover does not run conftest.py)
_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_REPO, "tool"))
sys.path.insert(0, os.path.join(_REPO, "tool", "gui"))

import journal
import leagues
import ops
import server as servermod
from rostermod import DB
from synthetic_db import make_synthetic_db

POS = {1: 'C', 2: 'LW', 3: 'RW', 4: 'LD', 5: 'RD', 6: 'G'}


class FixtureDB(DB):
    """The synthetic fixture lacks a few tags the lines code reads (gkKW
    position code, qFnd birth year): hand back the values the fixture
    layout implies - position from the row's role block (0-11 forward,
    12-17 defence, 18-19 goalie, the two scratch rows count as centres)
    and everyone born in 1996."""

    def player_get(self, i, tag):
        if tag == 'gkKW':
            loc = i % 22
            if 0 <= loc <= 3: return 1
            if 4 <= loc <= 7: return 2
            if 8 <= loc <= 11: return 3
            if 12 <= loc <= 14: return 4
            if 15 <= loc <= 17: return 5
            if loc in (18, 19): return 6
            return 1
        if tag == 'qFnd':
            return 96                          # born 1996
        try:
            return super().player_get(i, tag)
        except KeyError:
            return 0


class LinesModel:
    """Stand-in for model.Model: the real synthetic DB (and journal when
    given), a deterministic summary (position from the row's role block,
    overall 70 + i % 29) and no rating tables. The NHL branch of
    lines_state additionally needs _roster_index / _team_state, copied
    from model.Model (the real class would also need self.sk and the
    rating tables, which the synthetic DB has none of)."""

    slot = 'RosterCustom5'   # like the other test models: the server's status() reads it

    def __init__(self, d, journal_=None):
        self.d = d
        self.journal = journal_
        self.edited = set()
        self.log = []
        self.names = {i: (d.first(i), d.last(i)) for i in range(d.P.n)}
        self.ovr = {i: 70 + i % 29 for i in range(d.P.n)}
        self.sidx_touched = set(); self.sidx_stale = False

    def summary(self, i):
        return {'id': i, 'first': self.names[i][0], 'last': self.names[i][1],
                'team': '', 'age': 30,
                'pos': POS.get(self.d.player_get(i, 'gkKW'), '?'),
                'kind': 'S', 'edited': i in self.edited, 'ovr': self.ovr.get(i, 70),
                'role': 0, 'pot': 'LOW', 'role_name': 'Unknown'}

    def rows(self, i):
        return ('S', i)

    def club_name(self, t):
        return 'Club%03d' % t

    def sidx_structural(self):
        self.sidx_stale = True

    def sidx_touch(self, i):
        self.sidx_touched.add(i)

    def _roster_index(self):
        # copied from model.Model: the NHL blocks over t in range(32)
        d = self.d; E = d.E
        bits = [f[0] for f in E.fields if f[3] == 1]; on = bits[66]
        blocks = {t: [] for t in range(32)}
        for r in range(E.n):
            t = d.get(E, d.ef, r, 'dXSB')
            if t < 32 and d.get(E, d.ef, r, 'toWX') > 0:
                blocks[t].append(r)
        occ = {}; norow = {t: [] for t in range(32)}
        for i in range(d.P.n):
            t = d.player_get(i, 'dXSB')
            if not 1 <= t <= 32:
                continue
            rs = [r for r in d.roster_row(i) if d.get(E, d.ef, r, 'toWX') > 0]
            if not rs:
                norow[t - 1].append(i)
            for r in rs:
                occ.setdefault(r, []).append(i)
        return blocks, occ, norow, on, [b for b in bits if b != on]

    def _team_state(self, t, idx, rules=None):
        # copied from model.Model (the NHL rules when rules is None)
        blocks, occ, norow, on, slots = idx; d = self.d; E = d.E
        players = []; empty = 0
        for r in blocks[t]:
            ps = occ.get(r) or []
            if not ps:
                empty += 1; continue
            for p in ps:
                s = self.summary(p)
                s['row'] = r; s['dressed'] = bool(d.get(E, d.ef, r, on))
                s['slots'] = sum(d.get(E, d.ef, r, b) for b in slots)
                s['group'] = 'G' if s['pos'] == 'G' else ('D' if s['pos'] in ('LD', 'RD') else 'F')
                players.append(s)
        dsk = sum(1 for s in players if s['dressed'] and s['group'] != 'G')
        dg = sum(1 for s in players if s['dressed'] and s['group'] == 'G')
        nr = [self.summary(i) for i in norow[t]]
        if rules is None:
            rules = leagues.NHL_ROSTER_RULES
        issues = leagues.health_issues(rules, dsk, dg, empty,
                                       [x['first'] + ' ' + x['last'] for x in nr], len(players))
        return players, dsk, dg, issues, nr

    def on_journal_commit(self, entry, players=None):
        if players is None:
            # like model.Model: the players of an entry are the player rows it touched
            players = sorted({f['row'] for f in entry['fields'] if f['table'] == 'ubPc'})
        entry['players'] = list(players)
        entry['names'] = ['%s %s' % self.names[i] for i in entry['players']]

    def on_journal_apply(self, action, entries):
        pass


def fresh(journal_=False):
    """A synthetic DB with one player/roster block per team0 in
    (0, 1, 36, 68, 98): team numbers 1 and 2 (NHL), 37 (AHL), 69 (ECHL)
    and 99 (OHL, the CHL band)."""
    d = FixtureDB(make_synthetic_db(teams=(0, 1, 36, 68, 98)))
    m = LinesModel(d)
    if journal_:
        m.journal = journal.Journal(d, m)
    return m


# ---- the payload: every line-editable league, plus the unchanged NHL tri path

def test_lines_state_payloads_for_the_other_leagues():
    m = fresh()
    # the fixture lays the blocks out in the teams-tuple order (0, 1, 36, 68, 98),
    # so the player ids of team 37 / 69 / 99 start at 44 / 66 / 88
    for number, key, club, base in ((37, 'ahl', 'Club037', 44),
                                    (69, 'echl', 'Club069', 66),
                                    (99, 'ohl', 'Club099', 88)):
        st = ops.lines_state(m, number)
        assert st['team'] == number and st['league'] == key, (number, st['team'], st['league'])
        assert st['line_editable'] is True and st['name'] == club
        assert st['issues'] == [] and st['real_lines'] is True and st['lines_problem'] == ''
        assert st['modes'] is not None
        ids = set(range(base, base + 22))
        assert {p['id'] for p in st['players']} == ids
        a = st['auto']
        assert len(a['F']) == 12 and len(a['D']) == 6 and len(a['G']) == 2
        assert all(x is not None for x in a['F'] + a['D'] + a['G'])
        assert len(set(a['F'] + a['D'] + a['G'])) == 20
        assert set(a['F'] + a['D'] + a['G']) <= ids
        # a digit string resolves the same way (the UI posts team numbers)
        st2 = ops.lines_state(m, str(number))
        assert st2['league'] == key and st2['team'] == number and st2['auto'] == a


def test_nhl_tri_path_is_unchanged():
    m = fresh()
    st = ops.lines_state(m, 'ANA')
    assert st['team'] == 'ANA' and st['league'] == 'nhl' and 'name' not in st
    assert st['line_editable'] is True and st['issues'] == [] and st['real_lines'] is True
    assert st['modes'] is not None and len(st['players']) == 22


# ---- set_lines: the byte round trip and the auto-fill

def test_set_lines_byte_round_trip_for_a_non_nhl_team():
    m = fresh()
    d = m.d
    st = ops.lines_state(m, 37)
    F, D, G = st['default']['F'], st['default']['D'], st['default']['G']
    orig = bytes(d.db)
    msg = ops.set_lines(m, 37, F, D, G)
    assert msg == '37 lines set: 12 F, 6 D, 2 G dressed.'
    assert bytes(d.db) == orig            # re-writing the current lines is a no-op
    assert set(F + D + G) <= m.edited and ('Lines 37' in [w for _, w, _ in m.log])
    F2 = F[1:] + F[:1]                    # the same 12 players in different slots
    ops.set_lines(m, 37, F2, D, G)
    assert bytes(d.db) != orig
    st2 = ops.lines_state(m, 37)
    assert st2['default']['F'] == F2      # the editor reads back exactly what was written
    ops.set_lines(m, 37, F, D, G)
    assert bytes(d.db) == orig            # restoring the original lines is byte-identical


def test_auto_fill_is_applied_through_set_lines():
    m = fresh()
    for number in (37, 69, 99):
        st = ops.lines_state(m, number)
        a = st['auto']
        ops.set_lines(m, number, a['F'], a['D'], a['G'])
        st2 = ops.lines_state(m, number)
        assert st2['default'] == {'F': a['F'], 'D': a['D'], 'G': a['G']}, number


# ---- the pre-save checks: illegal states are rejected before any write

def test_illegal_picks_are_rejected_before_any_write():
    m = fresh()
    d = m.d
    st = ops.lines_state(m, 37)
    F, D, G = st['default']['F'], st['default']['D'], st['default']['G']
    orig = bytes(d.db)
    dup = F[:]; dup[0] = dup[1]           # the same player in two slots
    with pytest.raises(ValueError, match='two or more slots'):
        ops.set_lines(m, 37, dup, D, G)
    d_player = next(p['id'] for p in st['players'] if p['group'] == 'D')
    Df = F[:]; Df[0] = d_player           # a defenceman in a forward slot
    D2 = D[:]; D2[0] = F[0]               # the forward trades into the pair, so no duplicate masks the group check
    with pytest.raises(ValueError, match='wrong group'):
        ops.set_lines(m, 37, Df, D2, G)
    with pytest.raises(ValueError, match='not enough players'):
        ops.set_lines(m, 37, F[:11] + [None], D, G)
    with pytest.raises(ValueError, match='pick 12 different'):
        ops.set_lines(m, 37, F[:11], D, G)
    assert bytes(d.db) == orig            # none of the rejections wrote anything


def test_read_only_leagues_are_rejected():
    m = fresh()
    d = m.d
    orig = bytes(d.db)
    for number, frag in ((33, 'no league'), (397, 'game cannot use')):
        with pytest.raises(ValueError, match=frag):
            ops.lines_state(m, number)
        F = list(range(1, 13)); D = list(range(13, 19)); G = [19, 20]
        with pytest.raises(ValueError, match=frag):
            ops.set_lines(m, number, F, D, G)
    with pytest.raises(ValueError, match='NHL team code or a team number'):
        ops.lines_state(m, 'abc')
    assert bytes(d.db) == orig


# ---- the /api/lines/<segment> routes on a throwaway server

def req(base, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    r = urllib.request.Request(base + path, data=data, method='POST' if data is not None else 'GET')
    r.add_header('X-NHL27-Editor', '1')   # issue #15: the API only answers the editor page
    if data is not None:
        r.add_header('Content-Type', 'application/json')
    try:
        with urllib.request.urlopen(r, timeout=10) as f:
            return f.status, json.loads(f.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


@pytest.fixture
def srv():
    old = servermod.STATE['m']
    t = None
    try:
        httpd = ThreadingHTTPServer(('127.0.0.1', 0), servermod.H)
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        yield 'http://127.0.0.1:%d' % httpd.server_address[1]
    finally:
        servermod.STATE['m'] = old
        httpd.shutdown()
        httpd.server_close()
        if t is not None:
            t.join(5)


def test_lines_routes_for_any_league(srv):
    servermod.STATE['m'] = None
    m = fresh(journal_=True)
    servermod.STATE['m'] = m
    d = m.d
    st = ops.lines_state(m, 37)
    F, D, G = st['default']['F'], st['default']['D'], st['default']['G']
    orig = bytes(d.db)
    code, r = req(srv, '/api/lines/37')
    assert code == 200 and r['league'] == 'ahl' and r['line_editable'] is True and r['name'] == 'Club037', r
    code, r = req(srv, '/api/lines/ANA')
    assert code == 200 and r['league'] == 'nhl' and r['team'] == 'ANA'   # the NHL tri route is untouched
    F2 = F[1:] + F[:1]
    code, r = req(srv, '/api/lines/37', {'F': F2, 'D': D, 'G': G})
    assert code == 200 and r['pending'] == 1, r
    assert bytes(d.db) != orig
    code, j = req(srv, '/api/pending')
    e = j['entries'][0]
    assert e['kind'] == 'lines' and e['players'] == F2 + D + G, e
    code, r = req(srv, '/api/journal/undo', {})
    assert code == 200 and r['pending'] == 0 and bytes(d.db) == orig
    code, body = req(srv, '/api/lines/33')
    assert code == 400 and 'no league' in body['error'], (code, body)
    # issue 22: a classic team (lines read from its rows) is accepted, but this synthetic team has no
    # readable line spots and no players on its rows, so the write is refused without the statistical fallback
    code, body = req(srv, '/api/lines/285', {'F': F, 'D': D, 'G': G})
    assert code == 400 and ("mixed up" in body['error'] or 'roster row' in body['error']), (code, body)
    assert bytes(d.db) == orig            # the rejected write touched nothing
