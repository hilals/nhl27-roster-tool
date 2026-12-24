"""Bulk edit tests (issue #24).

Part 1 runs ops.bulk_edit on a fake model (fake rating table, no save
needed - the same stand-in pattern as test_model_ovr_edit.py): validation,
the clamped count, and that one bad player never aborts the rest.
Part 2 runs move_team on the deterministic synthetic DB
(tests/synthetic_db.py): the already-on / swap / free-agent / rows-vs-record
disagree paths plus the journal byte round-trip (one Undo undoes the whole
batch). Part 3 drives POST /api/bulk on a throwaway 127.0.0.1 server and
runs the issue's 500-player-under-5-seconds acceptance check on a real
test slot (skipped when NHL27_TEST_SAVE is unset).
"""
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from test_move_to import no_spare_spots  # noqa: F401  (fixture)

import pytest

# Add repo directories to sys.path (unittest discover does not run conftest.py)
_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_REPO, "tool"))
sys.path.insert(0, os.path.join(_REPO, "tool", "gui"))

import eaattr
import journal
import lineup
import model
import ops
import server as servermod
import sync
from rostermod import DB
from synthetic_db import KEY_ID0, make_synthetic_db


# ---- part 1: ops.bulk_edit on a fake model (no save, no rating tables on disk)

class FakeD:
    def __init__(self, vals, pos, w=0, byname=None):
        self.vals = vals; self.pos = pos; self.w = w; self.db = bytearray(64)
        self.byname = byname or {}          # attribute name -> field tag

    def get(self, T, f, r, col): return self.vals.get(self.byname.get(col, col), 0)
    def put(self, T, f, r, col, v): self.vals[col] = v
    def player_get(self, i, tag):
        if tag == 'wBIz': return self.w
        return self.pos if tag == 'gkKW' else 0
    def player_put(self, i, tag, v): self.vals[tag] = v


class FakeT:
    rec0 = 0; rs = 8


def make(pos_code=1, kind='S', ovr=83, attr_value=75, ids=(0, 1), w=0):
    cols = eaattr.GOALIE if kind == 'G' else eaattr.SKATER
    vals = {c: attr_value for c in cols.values()}; vals['hFLF'] = ovr
    m = model.Model.__new__(model.Model)
    m.d = FakeD(vals, pos_code, w, cols); m.snap = {}; m.edited = set(); m.log = []
    m.names = {i: ('Test%02d' % (i + 1), 'Skater%02d' % (i + 1)) for i in ids}
    m.sidx = None; m.sidx_touched = set(); m.sidx_stale = False   # the fake never searches
    m.rows = lambda i: (kind, 0)
    m.table = lambda k: (FakeT(), {})
    return m, vals, cols


def test_unknown_op_rejected():
    m, _, _ = make()
    with pytest.raises(ValueError):
        ops.bulk_edit(m, 'nuke', [0])


def test_empty_selection_rejected():
    m, _, _ = make()
    with pytest.raises(ValueError):
        ops.bulk_edit(m, 'hand', [], {'hand': 'L'})


def test_attr_set_applies_to_every_player_and_dedupes():
    m, vals, cols = make()
    key = next(iter(cols))
    r = ops.bulk_edit(m, 'attr_set', [0, 0, 1], {'attr': key, 'value': 88})
    assert r['applied'] == 2 and not r['failed']                    # 0, 0, 1 -> 0, 1
    assert vals[cols[key]] == 88
    assert 'set' in r['message'] and 'player(s)' in r['message']


def test_attr_set_out_of_range_fails_for_each_player():
    m, vals, cols = make()
    key = next(iter(cols))
    r = ops.bulk_edit(m, 'attr_set', [0, 1], {'attr': key, 'value': 0})
    assert r['applied'] == 0 and len(r['failed']) == 2
    assert 'could not be done' in r['message']


def test_attr_add_clamps_and_reports_the_count():
    m, vals, cols = make(attr_value=97)                             # +10 -> 107 -> 99
    key = next(iter(cols))
    r = ops.bulk_edit(m, 'attr_add', [0, 1], {'attr': key, 'value': 10})
    assert r['applied'] == 2 and r['clamped'] == 2
    assert 'clamped to the 1-99 range' in r['message']
    m2, vals2, _ = make(attr_value=2)                               # -5 -> -3 -> 1
    r2 = ops.bulk_edit(m2, 'attr_add', [0], {'attr': key, 'value': -5})
    assert r2['clamped'] == 1 and vals2[cols[key]] == 1


def test_attr_add_unknown_attribute_fails():
    m, _, _ = make()
    r = ops.bulk_edit(m, 'attr_add', [0], {'attr': 'notAnAttribute', 'value': 5})
    assert r['applied'] == 0 and len(r['failed']) == 1
    assert 'unknown attribute' in r['failed'][0]


def test_one_bad_player_does_not_abort_the_rest():
    m, vals, cols = make()
    m.rows = lambda i: (None, None) if i == 1 else ('S', 0)         # player 2 has no rating row
    key = next(iter(cols))
    r = ops.bulk_edit(m, 'attr_set', [0, 1], {'attr': key, 'value': 80})
    assert r['applied'] == 1 and len(r['failed']) == 1
    assert 'no rating row' in r['failed'][0]


def test_xf_set_is_not_available_for_nhl27_yet():
    # NHL 27 abilities carry a level (tool/xfactors27.py); bulk X-Factor edits are a follow-up
    m, vals, _ = make()
    before = dict(vals)
    with pytest.raises(ValueError, match='not available for NHL 27 yet'):
        ops.bulk_edit(m, 'xf_set', [0], {'xf': 5})
    assert vals == before and not m.edited


def test_hand_sets_the_field_and_marks_the_players_edited():
    m, vals, _ = make()
    r = ops.bulk_edit(m, 'hand', [0, 1], {'hand': 'L'})
    assert vals['GRkp'] == 0 and m.edited == {0, 1}
    assert r['applied'] == 2 and 'Left-handed' in r['message']
    ops.bulk_edit(m, 'hand', [0], {'hand': 'R'})
    assert vals['GRkp'] == 1


def test_portrait_reset_without_a_portrait_is_skipped_not_failed():
    m, _, _ = make(w=499999000)                                    # wBIz far above any real player: no portrait file can exist
    r = ops.bulk_edit(m, 'portrait_reset', [0])
    assert r['applied'] == 0 and len(r['skipped']) == 1 and not r['failed']
    assert 'no custom portrait' in r['skipped'][0]
    assert 'skipped' in r['message']


# ---- part 2: move_team on the synthetic DB

def pos_of(i):
    """Position matching how synthetic_db.py deals role tags onto the rows:
    local 0-11 and 20-21 hold forward tags, 12-17 defence, 18-19 goalie."""
    loc = i % 22
    return 'G' if loc in (18, 19) else ('D' if 12 <= loc <= 17 else 'C')


def ovr_of(i):
    return 70 + i % 29


class MoveModel:
    """Stand-in for model.Model: the real synthetic DB (and journal when given),
    a deterministic summary, and no rating tables (bulk move never touches them)."""

    slot = 'RosterCustom5'

    def __init__(self, d, journal_=None):
        self.d = d
        self.journal = journal_
        self.edited = set()
        self.log = []
        self.names = {i: (d.first(i), d.last(i)) for i in range(d.P.n)}
        self.sidx_touched = set(); self.sidx_stale = False

    def summary(self, i):
        return {'pos': pos_of(i), 'ovr': ovr_of(i)}

    def sidx_structural(self):
        self.sidx_stale = True

    def sidx_touch(self, i):
        self.sidx_touched.add(i)

    def on_journal_commit(self, entry, players=None):
        entry['players'] = list(players or [])
        entry['names'] = ['%s %s' % self.names[i] for i in (players or [])]

    def on_journal_apply(self, action, entries):
        pass


def move_model(journal_=True):
    d = DB(make_synthetic_db())
    m = MoveModel(d)
    if journal_:
        m.journal = journal.Journal(d, m)
    return m


def test_move_player_already_on_the_team_is_a_noop_record_fix():
    m = move_model()
    d = m.d
    r = ops.bulk_edit(m, 'move_team', [27], {'team': 2})           # 27 is on team 2 (team0 1)
    assert r['applied'] == 1 and not r['failed']
    assert any('already on' in l for l in r['lines'])              # the detail rides in lines
    assert d.player_get(27, 'dXSB') == 2


def test_move_swaps_rows_with_the_best_same_position_candidate(no_spare_spots):
    m = move_model()
    d = m.d
    tm2 = lineup.Team(m, 1)
    # candidate pool BEFORE the move: a centre on team 2 with the overall closest to 5's
    pool = [p for p in range(d.P.n) if d.player_get(p, 'dXSB') == 2 and pos_of(p) == 'C'
            and tm2.row_of(p, 1) is not None]
    best = min(pool, key=lambda p: abs(ovr_of(p) - ovr_of(5)))
    r = ops.bulk_edit(m, 'move_team', [5], {'team': 2})            # 5 = C on team 1
    assert r['applied'] == 1 and not r['failed'], r
    assert d.player_get(5, 'dXSB') == 2 and d.player_get(5, 'dbBW') == 2
    assert d.player_get(best, 'dXSB') == 1 and d.player_get(best, 'dbBW') == 1
    z = d.get(d.E, d.ef, tm2.row_of(5), 'XSWT')
    assert z == KEY_ID0 + 5                                # 5's ZBac key now rides on team 2
    assert tm2.row_of(5) is not None and lineup.Team(m, 0).row_of(best) is not None


def test_move_free_agent_takes_a_candidates_row_and_releases_him():
    m = move_model()
    d = m.d
    # manufacture a free agent: 33 (team 1) takes 25's row on team 2, 25 is released
    lineup.remap_in(lineup.Team(m, 1), 33, 25)
    assert d.player_get(25, 'dXSB') == 0
    pool = [p for p in range(d.P.n) if d.player_get(p, 'dXSB') == 2 and pos_of(p) == 'C'
            and lineup.Team(m, 1).row_of(p, 1) is not None]
    best = min(pool, key=lambda p: abs(ovr_of(p) - ovr_of(25)))
    r = ops.bulk_edit(m, 'move_team', [25], {'team': 2})
    assert r['applied'] == 1 and not r['failed'], r
    assert d.player_get(25, 'dXSB') == 2 and d.player_get(25, 'dbBW') == 2
    assert d.player_get(best, 'dXSB') == 0                          # the candidate is now a free agent
    assert any('released' in l for l in r['lines'])


def test_move_with_rows_and_record_disagreeing_is_rejected_with_a_hint():
    m = move_model()
    d = m.d
    d.player_put(7, 'dXSB', 3); d.player_put(7, 'dbBW', 3)          # record says team 3, rows are on team 1
    r = ops.bulk_edit(m, 'move_team', [7], {'team': 2})
    assert r['applied'] == 0 and len(r['failed']) == 1
    assert 'Fix roster problems' in r['failed'][0]


def test_move_is_one_journal_entry_and_undo_restores_the_bytes():
    m = move_model()
    d = m.d
    orig = bytes(d.db)
    m.journal.begin('move')
    r = ops.bulk_edit(m, 'move_team', [5, 23], {'team': 2})
    e = m.journal.commit(label=r['message'], players=[5, 23])
    assert e is not None and e['revertible']
    assert bytes(d.db) != orig
    m.journal.undo()
    assert bytes(d.db) == orig
    m.journal.redo()
    assert bytes(d.db) != orig


# ---- part 2b: the #34 search index stays in line with bulk ops (the /api/players
# list serves the index, so a stale index is a wrong list)

class FixtureDB(DB):
    """The synthetic fixture lacks a few tags the index/summary reads: hand them the
    same deterministic values the fixture layout implies (gkKW from the row's role
    block, a fixed birth year)."""

    def player_get(self, i, tag):
        if tag == 'gkKW':
            loc = i % 22
            return 6 if loc in (18, 19) else (4 if 12 <= loc <= 17 else 1)
        if tag == 'qFnd':
            return 26                              # born 1926 -> age 26
        try:
            return super().player_get(i, tag)
        except KeyError:
            return 0


class _DummyTable:
    tag = 'skT'                                     # a rating-table tag the fixture has no table for
    rec0 = 0; rs = 1; rec_cnt = 0; n = 0
    fields = ()


def idx_model():
    """A real model.Model around the synthetic DB (no rating tables, so every player
    has kind=None and no ovr): the real PlayerIndex and the real on_journal_apply run
    end to end, which is exactly what /api/players and /api/journal/undo drive."""
    import searchindex
    d = FixtureDB(make_synthetic_db())
    m = model.Model.__new__(model.Model)
    m.slot = 'RosterCustom5'
    m.d = d
    m.sk = type('S', (), {'T': _DummyTable(), 'f': {}})()
    m.G = m.sk.T                         # a table object (on_journal_apply reads .tag off it)
    m.gf = {}
    m.gby = {}
    m.snap = {}; m.edited = set(); m.log = []
    m.names = [(d.first(i), d.last(i)) for i in range(d.P.n)]
    m.rows = lambda i: (None, None)                # the fixture has no rating tables
    d.tabs['skT'] = m.sk.T                         # so on_journal_apply can snapshot it
    m.sidx = searchindex.PlayerIndex(m)
    m.sidx_touched = set(); m.sidx_stale = False
    m.journal = journal.Journal(d, m)
    m._loaded_P = d.P.rec_cnt
    m._fp = {}
    m._capture_baseline()
    return m


def test_bulk_hand_op_is_visible_in_the_search_index():
    # Regression (issue #24): a non-structural op only patches its rows, so the
    # patch must re-read the detail fields (hand) - otherwise the player list
    # keeps showing the hand the player had when the index was last rebuilt.
    m = idx_model()
    p = 5
    assert m.sidx.rows[p]['hand'] == 'L'           # the fixture never sets GRkp (0 = left)
    m.journal.begin('edit')
    r = ops.bulk_edit(m, 'hand', [p], {'hand': 'R'})
    m.journal.commit(label=r['message'], players=[p])
    assert r['applied'] == 1 and not r['failed'], r
    m._sidx_refresh()                              # what Model.search does before every search
    assert m.sidx.rows[p]['hand'] == 'R'


def test_undo_of_a_bulk_move_refreshes_the_search_index():
    # Regression (issue #24): undo replayed the fields but left the #34 index
    # alone, so /api/players kept listing the player on the team he was just
    # moved off of until the next unrelated structural op.
    m = idx_model()
    d = m.d
    p = 5
    home = m.sidx.rows[p]['team']
    assert home == sync.TEAM_NAME[0]
    m.journal.begin('move')
    r = ops.bulk_edit(m, 'move_team', [p], {'team': 2})
    m.journal.commit(label=r['message'], players=[p])
    assert r['applied'] == 1 and not r['failed'], r
    m._sidx_refresh()
    assert m.sidx.rows[p]['team'] != home          # the move itself already marked a rebuild
    e = m.journal.undo()
    assert e is not None and e['kind'] == 'move'
    assert m.sidx_stale is True                    # the fix: undo marks the index stale
    m._sidx_refresh()
    assert m.sidx.rows[p]['team'] == home
    assert d.player_get(p, 'dXSB') == 1


def test_on_journal_apply_patches_for_rating_only_entries():
    # A rating-row-only undo (attribute / overall / X-Factor) cannot change a
    # player's team or level, so it re-patches its players instead of rebuilding.
    m = idx_model()
    entry = {'kind': 'edit', 'label': 'set ovr',
             'fields': [{'table': 'skT', 'row': 0, 'field': 'hFLF',
                         'old': 83, 'new': 88, 'raw': False, 'off': 0, 'n': 0}],
             'players': [5], 'names': ['Test06 Skater06']}
    m.on_journal_apply('undo', [entry])
    assert m.sidx_stale is False
    assert 5 in m.sidx_touched


# ---- part 3: the /api/bulk route and the 500-player timing check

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


def test_bulk_route_rejects_bad_requests(srv):
    servermod.STATE['m'] = move_model()
    code, j = req(srv, '/api/bulk', {'op': 'nuke', 'ids': [0]})
    assert code == 400 and 'unknown bulk op' in j['error']
    code, j = req(srv, '/api/bulk', {'op': 'hand', 'ids': []})
    assert code == 400 and 'pick at least one player' in j['error']
    code, j = req(srv, '/api/bulk', {'op': 'hand', 'ids': [999999]})
    assert code == 400 and 'not in this roster' in j['error']
    code, j = req(srv, '/api/bulk', {'op': 'attr_set', 'ids': [0], 'params': {'attr': 'notAnAttribute', 'value': 5}})
    assert code == 400 and 'attribute' in j['error']
    code, j = req(srv, '/api/bulk', {'op': 'attr_set', 'ids': [0],
                                     'params': {'attr': next(iter(model.SKATER_ATTRS)), 'value': 150}})
    assert code == 400 and '1-99' in j['error']
    code, j = req(srv, '/api/bulk', {'op': 'move_team', 'ids': [0], 'params': {'team': 'XXX'}})
    assert code == 400 and '32 NHL teams' in j['error']


def test_bulk_route_applies_and_records_one_journal_entry(srv):
    servermod.STATE['m'] = None
    m = move_model()
    servermod.STATE['m'] = m
    d = m.d
    # the synthetic DB never sets GRkp, so its baseline is 0 (left); 'R' is a real change
    code, r = req(srv, '/api/bulk', {'op': 'hand', 'ids': [0, 1], 'params': {'hand': 'R'}})
    assert code == 200 and r['applied'] == 2 and r['pending'] == 1, r
    assert d.player_get(0, 'GRkp') == 1
    code, j = req(srv, '/api/pending')
    assert j['entries'][0]['players'] == [0, 1] and j['entries'][0]['kind'] == 'edit'
    code, r = req(srv, '/api/journal/undo', {})
    assert code == 200 and r['pending'] == 0
    assert d.player_get(0, 'GRkp') == 0


def test_bulk_route_moves_a_player_to_an_nhl_team(srv):
    servermod.STATE['m'] = None
    m = move_model()
    servermod.STATE['m'] = m
    d = m.d
    tri = [k for k, v in sync.TRI_TEAM0.items() if v == 1][0]     # the tri of team number 2
    code, r = req(srv, '/api/bulk', {'op': 'move_team', 'ids': [5], 'params': {'team': tri}})
    assert code == 200 and r['applied'] == 1 and r['pending'] == 1, r
    assert d.player_get(5, 'dXSB') == 2
    code, j = req(srv, '/api/pending')
    assert j['entries'][0]['kind'] == 'move'
    req(srv, '/api/journal/undo', {})
    assert d.player_get(5, 'dXSB') == 1


def test_bulk_edit_of_500_players_finishes_under_5_seconds(real_save, monkeypatch):
    """The issue's acceptance check: a bulk edit of 500 players finishes under 5 seconds."""
    monkeypatch.setattr(model, 'SAVES', os.path.dirname(real_save))
    m = model.Model(os.path.basename(real_save))
    n = m.d.P.rec_cnt
    if n < 500:
        pytest.skip('save has only %d players; the 500-player check needs a full roster' % n)
    ids = list(range(500))
    t0 = time.perf_counter()
    r = ops.bulk_edit(m, 'hand', ids, {'hand': 'L'})
    dt = time.perf_counter() - t0
    assert r['applied'] == 500 and not r['failed'] and not r['skipped']
    assert dt < 5.0, '500-player bulk edit took %.2fs' % dt
