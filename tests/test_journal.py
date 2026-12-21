"""Journal tests (plan item 23, issue #23).

Part 1 runs the Journal state machine on the deterministic synthetic DB
(tests/synthetic_db.py): no game data, no network. Part 2 drives the server's
pending / undo / redo / revert routes against a real Journal on the synthetic
DB, over a throwaway HTTP server on 127.0.0.1:0. Part 3 is the issue's
acceptance test (N random edits, a lines op and a trade, undo all, database
bytes equal the original) and only runs when NHL27_TEST_SAVE points at a test
slot - the conftest fixture refuses the Main slot RosterCustom0 and hands out
an in-memory copy.
"""
import json
import os
import random
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import eaattr
import journal
import model
import ops
import server as servermod
import sync
from rostermod import DB
from synthetic_db import make_synthetic_db


# ---- part 1: the Journal state machine on the synthetic DB

def synth_journal():
    d = DB(make_synthetic_db())
    return d, journal.Journal(d)


def test_entry_commit_and_undo_redo_roundtrip():
    d, j = synth_journal()
    orig = bytes(d.db)
    j.begin('edit')
    d.player_put(0, 'sVRt', 9)
    d.set_pstr(1, d.FIRST, d.NAME_LEN, 'Zorro')
    e = j.commit(label='edit Test01', players=[0, 1])
    assert e is not None and e['id'] == 1 and e['revertible']
    assert any(f['field'] == 'sVRt' and f['row'] == 0 for f in e['fields'])
    assert any(f['raw'] and f['table'] == 'ubPc' for f in e['fields'])   # the name slice
    edited = bytes(d.db)
    assert edited != orig
    assert j.undo() is e
    assert bytes(d.db) == orig
    assert j.redo_stack and not j.entries
    assert j.redo() is e
    assert bytes(d.db) == edited


def test_commit_with_no_changes_is_discarded():
    d, j = synth_journal()
    j.begin('edit')
    d.player_put(0, 'sVRt', d.player_get(0, 'sVRt'))     # same value: nothing noted
    assert j.commit() is None
    assert not j.entries


def test_notes_outside_an_open_entry_are_dropped():
    d, j = synth_journal()
    d.player_put(0, 'sVRt', 5)                            # no entry open: not noted
    j.begin('edit')
    d.player_put(1, 'sVRt', 6)
    e = j.commit(label='one')
    assert [(f['table'], f['row'], f['field']) for f in e['fields']] == [('ubPc', 1, 'sVRt')]
    j.undo()                                               # replay must not poison the next entry
    j.begin('edit')
    d.player_put(2, 'sVRt', 7)
    e2 = j.commit(label='two')
    assert [(f['row'], f['field']) for f in e2['fields']] == [(2, 'sVRt')]


def test_structural_entry_is_not_undoable():
    d, j = synth_journal()
    j.begin('create')
    j.note('ubPc', d.P.rec_cnt, 'wBIz', 0, 560001)        # row >= rows at load time
    e = j.commit(label='create player')
    assert not e['revertible']
    assert 'cannot be undone' in e['label']
    with pytest.raises(ValueError):
        j.undo()
    j.begin('edit')
    d.player_put(0, 'sVRt', 8)
    j.commit(label='edit')
    got = j.undo()                                         # undoes the edit, skips the structural one
    assert got['kind'] == 'edit'
    assert [x['id'] for x in j.entries] == [e['id']]
    assert j.undo_all() == []                              # the structural one is left in place
    assert [x['id'] for x in j.entries] == [e['id']]
    with pytest.raises(ValueError):
        j.revert(e['id'])


def test_new_edit_clears_redo():
    d, j = synth_journal()
    j.begin('edit')
    d.player_put(0, 'sVRt', 5)
    j.commit(label='one')
    j.undo()
    assert j.redo_stack
    j.begin('edit')
    d.player_put(1, 'sVRt', 6)
    j.commit(label='two')
    assert not j.redo_stack


def test_revert_by_id_keeps_later_changes():
    d, j = synth_journal()
    j.begin('edit')
    d.player_put(0, 'sVRt', 5)
    e1 = j.commit(label='one')
    j.begin('edit')
    d.put(d.E, d.ef, 0, 'XSWT', 777)
    e2 = j.commit(label='two')
    assert d.player_get(0, 'sVRt') == 5
    assert d.get(d.E, d.ef, 0, 'XSWT') == 777
    j.revert(e1['id'])
    assert d.player_get(0, 'sVRt') == 1                    # back to the synthetic baseline
    assert d.get(d.E, d.ef, 0, 'XSWT') == 777              # later entry untouched
    assert [x['id'] for x in j.entries] == [e2['id']]


def test_api_entries_shape_newest_first():
    d, j = synth_journal()
    j.begin('edit')
    d.player_put(0, 'sVRt', 5)
    e1 = j.commit(label='one')
    j.begin('lines')
    d.put(d.E, d.ef, 1, 'XSWT', 777)
    e2 = j.commit(label='two')
    out = j.api_entries()
    assert [x['id'] for x in out] == [e2['id'], e1['id']]     # newest first
    for x in out:
        assert set(x) == {'id', 'kind', 'label', 'when', 'revertible', 'players', 'names', 'fields'}
        assert x['fields'] >= 1
    assert out[0]['kind'] == 'lines' and out[1]['kind'] == 'edit'


def test_to_file_dict_is_json_safe():
    d, j = synth_journal()
    j.begin('edit')
    d.player_put(0, 'sVRt', 9)
    d.set_pstr(0, d.FIRST, d.NAME_LEN, 'Zorro')
    j.commit(label='edit')
    doc = j.to_file_dict()
    back = json.loads(json.dumps(doc, ensure_ascii=False))
    ints = [f for f in back['entries'][0]['fields'] if isinstance(f['old'], int)]
    assert any(f['field'] == 'sVRt' and f['old'] == 1 and f['new'] == 9 for f in ints)
    raws = [f for f in back['entries'][0]['fields'] if isinstance(f['old'], str)]
    assert raws and raws[0]['new'].startswith('Zorro')


# ---- part 2: the server routes, with a real Journal on the synthetic DB

class FakeModel:
    """Stand-in for model.Model: the journal is the real one, the status fields
    are plain attributes (the routes only read slot/edited/log/journal)."""

    slot = 'RosterCustom5'

    def __init__(self):
        self.d = DB(make_synthetic_db())
        self.journal = journal.Journal(self.d, self)
        self.edited = set()
        self.log = []

    def on_journal_commit(self, entry, players=None):
        entry['names'] = [self.d.first(i) + ' ' + self.d.last(i) for i in (players or [])]

    def on_journal_apply(self, action, entries):
        pass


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


def test_pending_api_without_roster(srv):
    servermod.STATE['m'] = None
    code, j = req(srv, '/api/pending')
    assert code == 200 and j == {'pending': 0, 'redo': 0, 'entries': []}
    code, s = req(srv, '/api/status')
    assert code == 200 and s['loaded'] is None and s['pending'] == 0 and s['redo'] == 0
    code, e = req(srv, '/api/journal/undo', {})
    assert code == 400 and 'no roster loaded' in e['error']


def test_load_api_rejects_empty_slot(srv):
    code, e = req(srv, '/api/load', {'slot': ''})
    assert code == 400
    assert 'No roster slot selected' in e['error']

    code, e2 = req(srv, '/api/load', {})
    assert code == 400
    assert 'No roster slot selected' in e2['error']


def test_journal_routes_plumbing(srv):
    servermod.STATE['m'] = None
    code, j = req(srv, '/api/pending')
    assert code == 200 and j == {'pending': 0, 'redo': 0, 'entries': []}
    m = FakeModel()
    servermod.STATE['m'] = m
    d = m.d
    orig = bytes(d.db)

    def entry(kind, label, fn, players=None):
        m.journal.begin(kind, label)
        fn()
        m.journal.commit(label=label, players=players)

    entry('edit', 'edit Test01', lambda: d.player_put(0, 'sVRt', 9), [0])
    entry('lines', 'lines ANA', lambda: d.put(d.E, d.ef, 0, 'XSWT', 777), [0, 1])
    edited = bytes(d.db)

    code, j = req(srv, '/api/pending')
    assert code == 200 and j['pending'] == 2 and j['redo'] == 0
    assert [e['id'] for e in j['entries']] == [2, 1]
    assert j['entries'][0]['names'] == ['Test01 Skater01', 'Test02 Skater02']

    code, s = req(srv, '/api/status')
    assert code == 200 and s['pending'] == 2 and s['redo'] == 0

    code, r = req(srv, '/api/journal/undo', {})
    assert code == 200 and r['pending'] == 1 and r['redo'] == 1
    assert d.get(d.E, d.ef, 0, 'XSWT') == 500001           # the lines write is back
    assert bytes(d.db) != edited and bytes(d.db) != orig

    code, r = req(srv, '/api/journal/redo', {})
    assert code == 200 and r['pending'] == 2 and r['redo'] == 0
    assert bytes(d.db) == edited

    code, r = req(srv, '/api/journal/revert', {'id': 2})
    assert code == 200 and r['pending'] == 1
    assert d.get(d.E, d.ef, 0, 'XSWT') == 500001
    assert d.player_get(0, 'sVRt') == 9                    # the other entry survives

    code, r = req(srv, '/api/journal/undoall', {})
    assert code == 200 and r['pending'] == 0
    assert bytes(d.db) == orig


# ---- part 3: the issue's acceptance test on a real (test-slot) save

def test_undo_all_random_edits_restores_original_bytes(real_save, monkeypatch):
    """Apply N random player edits + a lines op + a trade, undo all, and the
    database bytes must equal the original; redo-all restores the edits."""
    monkeypatch.setattr(model, 'SAVES', os.path.dirname(real_save))
    m = model.Model(os.path.basename(real_save))
    d = m.d
    orig = bytes(d.db)
    rng = random.Random(23)

    edited = []
    for i in range(d.P.rec_cnt):
        if len(edited) >= 8:
            break
        kind, r = m.rows(i)
        if not kind:
            continue
        cols = eaattr.GOALIE if kind == 'G' else eaattr.SKATER
        pos = model.POS.get(d.player_get(i, 'gkKW'), '?')
        ch = {'ovr': 40 + rng.randrange(60)}
        ch['attrs'] = {k: (m.g(kind, r, cols[k]) % 99) + 1 for k in rng.sample(sorted(cols), 3)}
        ch['pot'] = rng.choice(['HIGH', 'MED', 'LOW'])
        ch['role'] = rng.choice([k for k in model.role_labels(kind, pos) if k > 0])
        if rng.random() < 0.5 and m.has_xf(kind):            # NHL 27 abilities with levels, goalie or skater
            codes = sorted(model.xf_catalog()['goalie' if kind == 'G' else 'skater'])
            ch['xf'] = [{'code': c, 'level': rng.randint(1, 3)} for c in rng.sample(codes, 1 if kind == 'G' else rng.randint(1, 3))]
        m.journal.begin('edit', 'edit')
        chs = m.edit(i, ch)
        m.journal.commit(label='; '.join(chs) if chs else 'edit', players=[i])
        edited.append(i)
    assert edited

    tri = F = D = G = None
    for tri in sorted(sync.TRI_TEAM0):                 # a team with fully readable lines
        st = ops.lines_state(m, tri)
        F, D, G = st['default']['F'], st['default']['D'], st['default']['G']
        if all(x is not None for x in F + D + G):
            break
    assert tri, 'no team with fully readable lines in this save'
    if len(F) > 1 and F[0] != F[1]:                         # swap two line-1 forwards so the op really writes
        F = [F[1], F[0]] + list(F[2:])
    m.journal.begin('lines', 'lines %s' % tri)
    ops.set_lines(m, tri, F, D, G)
    m.journal.commit(label='lines %s' % tri, players=[int(x) for x in F + D + G])

    by_team = {}                                            # two forwards on different NHL teams
    for i in range(d.P.rec_cnt):
        try:
            s = m.summary(i)
        except Exception:
            continue
        t = d.player_get(i, 'dXSB')
        # key off the position code, not summary's 'group' (that is line-derived
        # and unset in saves without readable lines); ops.trade checks the group
        # itself via G_(pos)
        if s.get('pos') in ('C', 'LW', 'RW') and 1 <= t <= 32 and t not in by_team:
            by_team[t] = i
        if len(by_team) >= 2:
            break
    assert len(by_team) == 2, 'need two forwards on different NHL teams for the trade'
    a, b = list(by_team.values())
    m.journal.begin('trade')
    msg = ops.trade(m, a, b)
    m.journal.commit(label=msg, players=[a, b])

    changed = bytes(d.db)
    assert changed != orig
    m.journal.undo_all()
    assert bytes(d.db) == orig
    assert m.edited == set() and not m.log
    assert m.journal.entries == [] and m.journal.redo_stack
    m.journal.redo_all()
    assert bytes(d.db) == changed


def test_status_counts_the_entries_undo_can_take_back(srv):
    """A sync that creates a player adds table rows: its journal entry is pending but cannot be undone. The page
    disabled nothing for that and Undo / Revert all answered 'nothing to undo'. status() now says how many can be undone."""
    m = FakeModel()
    servermod.STATE['m'] = m
    d = m.d
    m.journal.begin('create', 'create player')
    m.journal.note('ubPc', d.P.rec_cnt, 'wBIz', 0, 560001)        # a row past the end at load time: structural
    m.journal.commit(label='create player')
    code, s = req(srv, '/api/status')
    assert code == 200 and s['pending'] == 1 and s['undoable'] == 0
    m.journal.begin('edit', 'edit Test01')
    d.player_put(0, 'sVRt', 9)
    m.journal.commit(label='edit Test01', players=[0])
    code, s = req(srv, '/api/status')
    assert s['pending'] == 2 and s['undoable'] == 1
    code, r = req(srv, '/api/journal/undo', {})
    assert code == 200 and r['pending'] == 1 and r['undoable'] == 0
    code, e = req(srv, '/api/journal/undo', {})                      # nothing left that Undo can take back
    assert code == 400 and 'nothing to undo' in e['error']


def test_status_without_a_roster_has_nothing_to_undo(srv):
    servermod.STATE['m'] = None
    code, s = req(srv, '/api/status')
    assert code == 200 and s['undoable'] == 0


def test_loading_over_unsaved_edits_answers_with_a_code_the_page_can_offer_discard_for(srv):
    m = FakeModel()
    m.edited = {1, 2, 3}
    servermod.STATE['m'] = m
    code, e = req(srv, '/api/load', {'slot': 'RosterCustom5'})
    assert code == 409 and e['code'] == 'unsaved_edits' and e['edited'] == 3
