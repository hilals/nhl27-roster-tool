"""Generalised cross-league move tests (issue #13, plan item 13).

Runs ops.move_to / ops.plan_move on the deterministic synthetic DB
(tests/synthetic_db.py) with three team blocks - two NHL clubs and one AHL
club (team numbers 1, 2 and 37) - covering: a cross-league swap (rows keep
their slot columns, occupants trade; the undressed victim beats a closer-
overall dressed one), a free agent joining a farm team (remap), a move onto
an empty row with a spare free agent backfilling the row left behind, the
no-room rejection, target validation and the record-vs-rows guard, a
release to the free agents, the one-Undo byte round trip, and the
/api/move + /api/move/preview routes on a throwaway 127.0.0.1 server.
Nothing touches a save file; in-game verification on a test slot (RC5/RC6)
is the remaining step, per docs/verification.md.

fix-transfers-multi-team-rows adds an international team block to the
fixture: an All-Star division team (team 33, team0 32). The fixture's 8-bit
team fields cannot hold a national team number (305-378), so the All-Star
band (t0 32-35) stands in for it - the move guard classifies both bands the
same. Players who hold a club row and an international row at once - the
game's 1,905 international players - can be moved, released and signed on
again, their international rows left intact, while two pro-league rows still
read as a roster problem and block the move.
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
import lineup
import ops
import server as servermod
import sync
from rostermod import DB
from synthetic_db import make_synthetic_db

POS = {1: 'C', 2: 'LW', 3: 'RW', 4: 'LD', 5: 'RD', 6: 'G'}


class FixtureDB(DB):
    """The synthetic fixture stores the real-save tags the move and offseason
    code reads - gkKW position, qFnd birth year, the draft record (issue #28,
    plan item 28: fa08c4f) - with the same values the old stand-ins stubbed
    (position from the row's role block; everyone born 1996, which passes the
    spare-free-agent age filter in ops.common._spare_fas), so player_get works
    unmodified and per-player overrides land. The only fallback is the
    legacy KeyError -> 0 for a table the blob lacks."""

    def player_get(self, i, tag):
        try:
            return super().player_get(i, tag)
        except KeyError:
            return 0


class MoveModel:
    """Stand-in for model.Model: the real synthetic DB (and journal when
    given), a deterministic summary (position from the row's role block,
    overall 70 + i % 29, overridable via m.ovr), and no rating tables."""

    slot = 'RosterCustom5'

    def __init__(self, d, journal_=None):
        self.d = d
        self.journal = journal_
        self.edited = set()
        self.log = []
        self.names = {i: (d.first(i), d.last(i)) for i in range(d.P.n)}
        self.ovr = {i: 70 + i % 29 for i in range(d.P.n)}
        self.sidx_touched = set(); self.sidx_stale = False

    def summary(self, i):
        return {'pos': POS.get(self.d.player_get(i, 'gkKW'), '?'),
                'ovr': self.ovr.get(i, 70)}

    def rows(self, i):
        return ('S', i)

    def club_name(self, t):
        return 'Club%03d' % t

    def sidx_structural(self):
        self.sidx_stale = True

    def sidx_touch(self, i):
        self.sidx_touched.add(i)

    def on_journal_commit(self, entry, players=None):
        if players is None:
            # like model.Model: the players of an entry are the player rows it touched
            players = sorted({f['row'] for f in entry['fields'] if f['table'] == 'ubPc'})
        entry['players'] = list(players)
        entry['names'] = ['%s %s' % self.names[i] for i in entry['players']]

    def on_journal_apply(self, action, entries):
        pass


@pytest.fixture
def no_spare_spots(monkeypatch):
    """No club may give up a roster spot, so a move cannot take one along: the engine's swap fallback is what runs."""
    monkeypatch.setattr(ops.transfers, 'SPOTS_MIN', 99)


def fresh(teams=(0, 1, 36), journal_=True, owner37=1):
    """A synthetic DB with one player/roster block per team0 index in
    `teams` (players 0-21 / 22-43 / 44-65 on team numbers 1 / 2 / 37),
    the farm club's parent set to `owner37` BEFORE the journal is
    attached, so the setup is not part of any undoable entry."""
    d = FixtureDB(make_synthetic_db(teams))
    for i in range(d.P.n):
        if d.player_get(i, 'dXSB') == 37:
            d.player_put(i, 'dbBW', owner37)
    m = MoveModel(d)
    if journal_:
        m.journal = journal.Journal(d, m)
    return m


def binding_of(d):
    """{eGlu row: player} for every in-use row (toWX > 0), through the ZBac
    keys: the row's XSWT key, its ykFq game id, and the player with that id
    (None when the key is bound to nobody = an empty row)."""
    L = d.L
    z = {d.get(L, d.lf, zi, 'vfEq'): zi for zi in range(L.rec_cnt)}
    w2p = {d.player_get(i, 'wBIz'): i for i in range(d.P.n)}
    out = {}
    for r in range(d.E.n):
        if d.get(d.E, d.ef, r, 'toWX') <= 0:
            continue
        k = d.get(d.E, d.ef, r, 'XSWT')
        w = d.get(L, d.lf, z[k], 'ykFq') if k and k in z else 0
        out[r] = w2p.get(w) if w else None
    return out


# ---- fix-transfers-multi-team-rows: an international team block in the fixture

INTL0 = 32    # team 33: an All-Star division team. It stands in for a national team row (the national band, t0 >= 304, cannot fit the fixture's 8-bit team fields); the move guard ignores both bands.

def fresh_multi():
    """Like fresh(), plus an international team block: players 66-87 are on
    All-Star team 33, so a club player can be given one of their rows and
    hold a club row and an international row at once (the game's
    international players)."""
    d = FixtureDB(make_synthetic_db((0, 1, 36, INTL0)))
    for i in range(d.P.n):
        if d.player_get(i, 'dXSB') == 37:
            d.player_put(i, 'dbBW', 1)
    m = MoveModel(d)
    m.journal = journal.Journal(d, m)
    return m

def give_intl_row(m, pid, row):
    """Bind `row` (a row of the international block) to `pid`, so the player
    holds his club row and the international row at once. The team player the
    row came from keeps his record on that team without a row."""
    d = m.d
    d.put(d.L, d.lf, row, 'ykFq', d.player_get(pid, 'wBIz'))
    d._maps = None

def is_intl(t0):
    """The move guard's rule (ops.transfers._intl_block): national / All-Star
    / tournament team blocks a player may hold alongside his club row."""
    return 32 <= t0 <= 35 or t0 >= 304

def assert_move_consistent_intl(d, before):
    """Issue #13 acceptance, relaxed for international rows: a row that was
    occupied before the move is still occupied; a player holds at most one
    row on pro-league teams (national / All-Star / tournament rows may ride
    along); a player who holds a row is recorded on a team that holds one of
    his rows."""
    rows = binding_of(d)
    for r, p in before.items():
        if p is not None:
            assert rows.get(r) is not None, 'row %d was left empty by the move' % r
    blocks = {}
    for r, p in rows.items():
        if p is None:
            continue
        blocks.setdefault(p, set()).add(d.get(d.E, d.ef, r, 'dXSB'))
    for p, bs in blocks.items():
        pro = {b for b in bs if not is_intl(b)}
        assert len(pro) <= 1, \
            'player %d holds roster rows on %d pro teams: %s' % (p, len(pro), sorted(b + 1 for b in pro))
        t = d.player_get(p, 'dXSB')
        if t == 0:
            assert not pro, \
                'free agent %d still holds a pro row on %s' % (p, sorted(b + 1 for b in pro))
        else:
            assert t - 1 in bs, \
                'player %d is recorded on team %d but his rows are on %s' % (p, t, sorted(b + 1 for b in bs) or 'nowhere')


def assert_move_consistent(d, before):
    """Issue #13 acceptance: a row that was occupied before the move is
    still occupied (no orphaned row), no player holds roster rows on two
    team blocks, and a player who holds a row is recorded on that row's
    team (0 = free agent is fine only when he holds no row)."""
    rows = binding_of(d)
    for r, p in before.items():
        if p is not None:
            assert rows.get(r) is not None, 'row %d was left empty by the move' % r
    blocks = {}
    for r, p in rows.items():
        if p is None:
            continue
        blocks.setdefault(p, set()).add(d.get(d.E, d.ef, r, 'dXSB'))
    for p, bs in blocks.items():
        assert len(bs) <= 1, \
            'player %d holds roster rows on %d teams: %s' % (p, len(bs), sorted(b + 1 for b in bs))
        t = d.player_get(p, 'dXSB')
        assert t == 0 or t - 1 in bs, \
            'player %d is recorded on team %d but his row is on team %s' % (p, t, sorted(b + 1 for b in bs))


# ---- a cross-league swap: NHL club -> AHL farm club

def test_cross_league_swap_trades_rows_and_keeps_owner_clubs_consistent(no_spare_spots):
    m = fresh()
    d = m.d
    before = binding_of(d)
    tm0, tm36 = lineup.Team(m, 0), lineup.Team(m, 36)
    f5, f64 = set(tm0.flags(5)), set(tm36.flags(64))      # row 5 (team 1) / row 64 (team 37)
    plan = ops.plan_move(m, 5, 37)
    assert plan['ok'] and plan['action'] == 'swap' and plan['victim'] == 64, plan
    assert 'Club037' in plan['message']
    msg = ops.move_to(m, 5, 37)
    assert d.player_get(5, 'dXSB') == 37 and d.player_get(5, 'dbBW') == 1   # owner = the farm's parent club
    assert d.player_get(64, 'dXSB') == 1 and d.player_get(64, 'dbBW') == 1
    # the rows themselves did not move: each keeps its team and its slot
    # columns; only the occupants (and the jerseys) traded (issue #13)
    assert set(tm0.flags(5)) == f5 and set(tm36.flags(64)) == f64
    rows = binding_of(d)
    assert rows[5] == 64 and rows[64] == 5                # the occupant on row 5 / 64
    assert 'moves to Club037' in msg
    assert_move_consistent(d, before)


def test_swap_displaces_the_undressed_player_before_a_closer_overall(no_spare_spots):
    # 55 is dressed with overall 96 = 5's overall; 64 is undressed with 76.
    # The victim rule must pick 64: undressed before dressed, then closest
    # overall - never drag a dressed player out of a lineup for a scratch.
    m = fresh()
    m.ovr[44] = m.ovr[5]                                 # a dressed candidate at delta 0 too
    plan = ops.plan_move(m, 5, 37)
    assert plan['ok'] and plan['victim'] == 64, plan


# ---- a free agent joins a farm team (remap: takes a candidate's row)

def test_free_agent_moved_to_a_farm_team_takes_a_candidates_row():
    m = fresh()
    d = m.d
    lineup.remap_in(lineup.Team(m, 1), 33, 25)           # 33 (team 2) takes 25's row; 25 is a free agent
    assert d.player_get(25, 'dXSB') == 0
    before = binding_of(d)
    plan = ops.plan_move(m, 25, 37)
    assert plan['ok'] and plan['action'] == 'remap' and plan['victim'] == 65, plan
    ops.move_to(m, 25, 37)
    assert d.player_get(25, 'dXSB') == 37 and d.player_get(25, 'dbBW') == 1
    assert d.player_get(65, 'dXSB') == 0 and d.player_get(65, 'dbBW') == 0   # the victim is released
    rows = binding_of(d)
    assert rows[65] == 25 and rows[25] == 33             # 25 took row 65; 33 keeps 25's old row
    assert_move_consistent(d, before)


# ---- the mover takes an empty row; a spare free agent backfills the row left behind

def test_move_onto_an_empty_row_backfills_with_a_spare_free_agent():
    m = fresh()
    d = m.d
    lineup.remap_in(lineup.Team(m, 0), 19, 18)           # 19 (team 1) takes 18's row; 18 is a spare goalie FA
    d.put(d.L, d.lf, 62, 'ykFq', 0); d.put(d.L, d.lf, 63, 'ykFq', 0)   # two empty rows on team 37
    for p in (62, 63):
        d.player_put(p, 'dXSB', 0); d.player_put(p, 'dbBW', 0)
    d._maps = None
    m.ovr[62] = m.ovr[63] = 70                           # the moved goalies are far away in overall, so 18 is the spare
    before = binding_of(d)
    plan = ops.plan_move(m, 40, 37)                      # 40: a goalie on team 2, dressed
    assert plan['ok'] and plan['action'] == 'claim' and plan['fa'] == 18, plan
    ops.move_to(m, 40, 37)
    assert d.player_get(40, 'dXSB') == 37 and d.player_get(40, 'dbBW') == 1
    assert d.player_get(18, 'dXSB') == 2 and d.player_get(18, 'dbBW') == 2
    rows = binding_of(d)
    assert rows[62] == 40                                # 40 claimed the empty row
    assert rows[40] == 18                                # the spare FA backfilled the row 40 left
    assert_move_consistent(d, before)


# ---- no room: no same-position candidate with a row and no empty row

def test_move_to_a_team_with_no_room_is_rejected():
    m = fresh()
    d = m.d
    # team 37's two goalie rows are (re)occupied by forwards and its goalies
    # hold no row, so a goalie has neither a candidate to displace nor an
    # empty row to claim. Plan-only state: the move is rejected, so nothing
    # is written.
    d.put(d.L, d.lf, 62, 'ykFq', d.player_get(44, 'wBIz'))
    d.put(d.L, d.lf, 63, 'ykFq', d.player_get(45, 'wBIz'))
    for p in (62, 63):
        d.player_put(p, 'dXSB', 0); d.player_put(p, 'dbBW', 0)
    d._maps = None
    plan = ops.plan_move(m, 40, 37)                      # 40: a goalie on team 2
    assert not plan['ok'] and plan['action'] is None
    assert 'no room' in plan['message'] and 'goalie' in plan['message'], plan
    with pytest.raises(ValueError, match='no room'):
        ops.move_to(m, 40, 37)


# ---- target validation and no-ops

def test_move_targets_are_validated_and_same_team_is_a_noop():
    m = fresh()
    p = ops.plan_move(m, 5, 33)                          # in no league: gap between NHL (1-32) and AHL (37-68)
    assert not p['ok'] and 'no league' in p['message'], p
    p = ops.plan_move(m, 5, 397)                         # chel: a league, but not playable in game
    assert not p['ok'] and 'not playable' in p['message'], p
    p = ops.plan_move(m, 5, 1)                           # already on that team
    assert p['ok'] and p['action'] == 'none' and 'already on' in p['message'], p
    d = m.d
    lineup.remap_in(lineup.Team(m, 1), 33, 25)           # 25 becomes a free agent
    p = ops.plan_move(m, 25, 0)
    assert p['ok'] and p['action'] == 'none' and 'already a free agent' in p['message'], p


# ---- the record and the rows must agree before a move

def test_record_and_rows_disagreement_blocks_the_move():
    m = fresh()
    d = m.d
    d.player_put(7, 'dXSB', 3); d.player_put(7, 'dbBW', 3)   # record says team 3, rows are on team 1
    p = ops.plan_move(m, 7, 37)
    assert not p['ok'] and 'fix the roster problems' in p['message'], p
    d.player_put(7, 'dXSB', 1); d.player_put(7, 'dbBW', 1)   # team 1, but with no row at all
    d.put(d.L, d.lf, 7, 'ykFq', 0); d._maps = None
    p = ops.plan_move(m, 7, 37)
    assert not p['ok'] and 'fix the roster problems' in p['message'], p


# ---- fix-transfers-multi-team-rows: club moves with international rows

def test_club_player_with_an_international_row_moves_to_another_club(no_spare_spots):
    # 5 (team 1) also holds row 66 on All-Star team 33 (the fixture's stand-in
    # for a national row): the international row must not make the move read as
    # a two-team roster problem, and it must survive the move untouched.
    m = fresh_multi()
    d = m.d
    give_intl_row(m, 5, 66)
    before = binding_of(d)
    plan = ops.plan_move(m, 5, 37)
    assert plan['ok'] and plan['action'] == 'swap' and plan['victim'] == 64, plan
    msg = ops.move_to(m, 5, 37)
    assert d.player_get(5, 'dXSB') == 37 and d.player_get(5, 'dbBW') == 1
    assert d.player_get(64, 'dXSB') == 1
    rows = binding_of(d)
    assert rows[5] == 64 and rows[64] == 5 and rows[66] == 5   # the national row stayed with 5
    assert 'moves to Club037' in msg
    assert_move_consistent_intl(d, before)

def test_club_player_with_an_international_row_is_released_to_the_free_agents():
    # releasing 5 hands his club row to a spare free agent; his international
    # row is left alone, so he can still be signed on by a club afterwards.
    m = fresh_multi()
    d = m.d
    lineup.remap_in(lineup.Team(m, 0), 4, 3)             # 3 (team 1, a centre) becomes a spare free agent
    give_intl_row(m, 5, 66)
    before = binding_of(d)
    plan = ops.plan_move(m, 5, 0)
    assert plan['ok'] and plan['action'] == 'release' and plan['fa'] == 3, plan
    msg = ops.move_to(m, 5, 0)
    assert d.player_get(5, 'dXSB') == 0 and d.player_get(5, 'dbBW') == 0
    rows = binding_of(d)
    assert rows[5] == 3 and rows[66] == 5                # the spare took the club row, not the international one
    assert 'free agent' in msg
    assert_move_consistent_intl(d, before)

def test_a_free_agent_with_an_international_row_joins_a_club():
    # a released player keeps his international row: moving him on again must
    # not be blocked by it. He holds no pro row, so he takes a row on the club
    # he joins (remap) and no spare free agent backfills anything.
    m = fresh_multi()
    d = m.d
    lineup.remap_in(lineup.Team(m, 0), 4, 3)             # 3 becomes a free agent
    give_intl_row(m, 3, 66)
    before = binding_of(d)
    plan = ops.plan_move(m, 3, 37)
    assert plan['ok'] and plan['action'] == 'remap' and plan['victim'] == 64, plan
    ops.move_to(m, 3, 37)
    assert d.player_get(3, 'dXSB') == 37
    rows = binding_of(d)
    assert rows[66] == 3                                 # the international row stayed with him
    assert_move_consistent_intl(d, before)

def test_two_pro_rows_still_block_even_with_an_international_row():
    # the guard was relaxed for international rows, not for real roster
    # problems: a second pro-league row still blocks the move.
    m = fresh_multi()
    d = m.d
    give_intl_row(m, 5, 66)
    d.put(d.L, d.lf, 22, 'ykFq', d.player_get(5, 'wBIz'))  # a second PRO row (on team 2) is a real problem
    d._maps = None
    p = ops.plan_move(m, 5, 37)
    assert not p['ok'] and 'fix the roster problems' in p['message'] and 'also holds a roster row on 2' in p['message'], p
    p = ops.plan_move(m, 5, 0)
    assert not p['ok'] and 'fix the roster problems' in p['message'], p

# ---- moving to the free agents: release with a spare free agent backfill

def test_moving_to_the_free_agents_releases_with_a_spare_backfill():
    m = fresh()
    d = m.d
    lineup.remap_in(lineup.Team(m, 0), 4, 3)             # 3 (team 1, a centre) becomes a spare forward FA
    before = binding_of(d)
    plan = ops.plan_move(m, 5, 0)
    assert plan['ok'] and plan['action'] == 'release' and plan['fa'] == 3, plan
    msg = ops.move_to(m, 5, 0)
    assert d.player_get(5, 'dXSB') == 0 and d.player_get(5, 'dbBW') == 0
    assert d.player_get(3, 'dXSB') == 1 and d.player_get(3, 'dbBW') == 1
    rows = binding_of(d)
    assert rows[5] == 3                                  # the spare free agent took the released row
    assert 'free agent' in msg
    assert_move_consistent(d, before)


# ---- one journal entry: one Undo takes the whole move back (issue #23)

def test_move_is_one_journal_entry_and_undo_restores_the_bytes():
    m = fresh()
    d = m.d
    orig = bytes(d.db)
    m.journal.begin('move')
    ops.move_to(m, 5, 37)
    e = m.journal.commit(label='Test06 Skater06 -> Club037', players=[5, 64])
    assert e is not None and e['revertible'] and e['kind'] == 'move'
    assert bytes(d.db) != orig
    assert d.player_get(5, 'dXSB') == 37
    m.journal.undo()
    assert bytes(d.db) == orig
    assert d.player_get(5, 'dXSB') == 1 and d.player_get(64, 'dXSB') == 37
    m.journal.redo()
    assert bytes(d.db) != orig
    assert d.player_get(5, 'dXSB') == 37


# ---- the /api/move routes on a throwaway server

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


def test_move_routes_preview_apply_and_undo(srv, no_spare_spots):
    servermod.STATE['m'] = None
    m = fresh()
    servermod.STATE['m'] = m
    d = m.d
    code, r = req(srv, '/api/move/preview', {'id': 5, 'target': 37})
    assert code == 200 and r['ok'] and r['action'] == 'swap' and r['victim'] == 64, r
    assert d.player_get(5, 'dXSB') == 1                 # a preview writes nothing
    code, r = req(srv, '/api/move', {'id': 5, 'target': 37})
    assert code == 200 and r['pending'] == 1, r
    assert d.player_get(5, 'dXSB') == 37 and d.player_get(64, 'dXSB') == 1
    code, j = req(srv, '/api/pending')
    assert j['entries'][0]['kind'] == 'move' and j['entries'][0]['players'] == [5, 64]
    code, r = req(srv, '/api/journal/undo', {})
    assert code == 200 and r['pending'] == 0
    assert d.player_get(5, 'dXSB') == 1 and d.player_get(64, 'dXSB') == 37


def test_move_routes_accept_an_nhl_team_code_and_reject_bad_targets(srv):
    servermod.STATE['m'] = None
    m = fresh()
    servermod.STATE['m'] = m
    d = m.d
    tri = next(iter(sync.TRI_TEAM0))                    # any NHL team code
    code, r = req(srv, '/api/move/preview', {'id': 5, 'target': tri})
    assert code == 200 and r['target'] == sync.TRI_TEAM0[tri] + 1, r
    code, r = req(srv, '/api/move', {'id': 5, 'target': 'ZZZ'})
    assert code == 400 and 'target must be a team number' in r['error']
    assert d.player_get(5, 'dXSB') == 1                 # the bad target wrote nothing
