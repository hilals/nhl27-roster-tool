"""The real-roster check keeps offering moves the game can never place (the real NHL list holds more players of a position
than the club has roster rows, or the club's farm team has no free row for the leftover who would go down). Apply used to
fail for them every time and the check kept counting them under "needs a move". Now the last Apply's failures are
remembered for the session and shown as their own kind, 'stuck', with the reason; a retry that works clears them.
Stand-in models only (the approach of test_callup_parked.py): no save or network."""
import types

import ops.sync_ops as so

NYR = so.sync.TRI_TEAM0['NYR'] + 1
FARM = 55


def model(cur):
    """Player 0 plays for NYR in real life and is on the team number `cur` in the game."""
    m = types.SimpleNamespace()
    m.names = [('Real', 'Defenceman')]
    vals = {(0, 'dXSB'): cur, (0, 'dbBW'): NYR, (0, 'sVRt'): 5}
    m.d = types.SimpleNamespace(player_get=lambda i, tag: vals.get((i, tag), 0), P=types.SimpleNamespace(n=1), _maps=None)
    m.summary = lambda i: {'pos': 'LD', 'ovr': 70, 'age': 25, 'team': '', 'club': 'Farm'}
    m._real = {0: 'NYR'}
    m._vals = vals
    return m


def _row(**kw):
    return {'team': 'NYR', 'id': 0, 'name': 'Real Defenceman', 'pos': 'LD', 'where': 'Farm', 'status': 'wrong team', 'kind': 'move', **kw}


def _engine(monkeypatch, bump):
    monkeypatch.setattr(so, '_swap_cands', lambda *a, **k: [])
    monkeypatch.setattr(so, 'plan_carry', lambda *a, **k: {'ok': False, 'why': 'no spot to take along'})
    monkeypatch.setattr(so, '_is_parked', lambda *a, **k: False)
    monkeypatch.setattr(so, '_bump_in', bump)
    monkeypatch.setattr(so, '_settle_real', lambda *a, **k: [])
    monkeypatch.setattr(so, '_inherited_spots_note', lambda *a, **k: '')
    monkeypatch.setattr(so, '_label', lambda m, x: 'Real Defenceman')


def _no_room(m, x, tri, g, real):
    raise ValueError("NYR's farm team (Hartford) has no spare defenceman to take Scott Morrow's place - release or move one of its defencemans first")


def test_a_move_that_cannot_be_placed_is_remembered_and_shown_as_stuck(monkeypatch):
    m = model(FARM); _engine(monkeypatch, _no_room)
    r = so.apply_moves(m, [0])
    assert r['moved'] == 0 and len(r['failed']) == 1
    assert m._stuck[0]['to'] == 'NYR' and 'no spare defenceman' in m._stuck[0]['why']
    rows = [_row()]
    so._mark_stuck(m, rows)
    assert rows[0]['kind'] == 'stuck' and 'no spare defenceman' in rows[0]['why']


def test_a_row_the_last_apply_never_tried_stays_a_move():
    m = model(FARM)
    rows = [_row()]
    so._mark_stuck(m, rows)
    assert rows[0]['kind'] == 'move' and 'why' not in rows[0]


def test_a_stuck_flag_for_another_team_does_not_hide_a_move():
    m = model(FARM); m._stuck = {0: {'to': 'BOS', 'why': 'x'}}          # he was stuck going to another team once
    rows = [_row()]
    so._mark_stuck(m, rows)
    assert rows[0]['kind'] == 'move'


def test_a_retry_that_works_clears_the_flag(monkeypatch):
    m = model(FARM); _engine(monkeypatch, _no_room)
    so.apply_moves(m, [0]); assert 0 in m._stuck
    _engine(monkeypatch, lambda mm, x, tri, g, real: 'Real Defenceman: now on NYR.')       # room appeared (a leftover was released)
    r = so.apply_moves(m, [0])
    assert r['moved'] == 1 and not r['failed'] and 0 not in m._stuck
    rows = [_row()]
    so._mark_stuck(m, rows)
    assert rows[0]['kind'] == 'move'


def test_a_player_who_is_already_on_his_team_is_no_longer_stuck(monkeypatch):
    m = model(FARM); _engine(monkeypatch, _no_room)
    so.apply_moves(m, [0]); assert 0 in m._stuck
    m._vals[(0, 'dXSB')] = NYR                                              # fixed by hand in the player editor
    so.apply_moves(m, [0])
    assert 0 not in m._stuck
