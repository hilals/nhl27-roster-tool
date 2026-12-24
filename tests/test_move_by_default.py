"""A moved player takes his roster spot with him, so nobody else changes team; swapping or releasing somebody is only
for when a roster limit forbids that. Runs on the synthetic DB (teams 1, 2 = NHL, 37 = a farm team)."""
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
import ops.sync_ops as so
import ops.transfers as tr
from sources import ahl_sync
from test_ahl_sync import _players, _sp, _teams
from test_bulk_edit import move_model
from test_move_to import binding_of, fresh


def teams_of(m):
    return [m.d.player_get(i, 'dXSB') for i in range(m.d.P.n)]


def spots(m, t):
    return len(lineup.Team(m, t - 1).rows())


@pytest.mark.parametrize('target', [2, 37])
def test_a_move_takes_the_spot_along_and_nobody_else_moves(target):
    m = fresh(); was = teams_of(m); a, b = spots(m, 1), spots(m, target); rows = binding_of(m.d)
    x = 20                                             # a scratch on team 1
    plan = ops.plan_move(m, x, target)
    assert plan['ok'] and plan['action'] == 'carry' and plan['victim'] is None, plan
    ops.move_to(m, x, target)
    assert [i for i in range(m.d.P.n) if m.d.player_get(i, 'dXSB') != was[i]] == [x]
    assert (spots(m, 1), spots(m, target)) == (a - 1, b + 1)
    assert binding_of(m.d) == rows                     # every row keeps its player


def test_one_undo_takes_the_spot_back():
    m = fresh(); orig = bytes(m.d.db)
    m.journal.begin('move'); ops.move_to(m, 20, 2); m.journal.commit(label='move')
    assert bytes(m.d.db) != orig
    m.journal.undo()
    assert bytes(m.d.db) == orig


@pytest.mark.parametrize('limit, value', [('NHL_SPOTS_MAX', 22), ('SPOTS_MIN', 22)])
def test_at_a_roster_limit_two_players_swap_as_before(monkeypatch, limit, value):
    m = fresh(); monkeypatch.setattr(tr, limit, value)
    plan = ops.plan_move(m, 20, 2)
    assert plan['action'] == 'swap', plan
    assert 'They swap because' in plan['message'] and str(value) in plan['message'], plan
    ops.move_to(m, 20, 2)
    assert m.d.player_get(plan['victim'], 'dXSB') == 1 and (spots(m, 1), spots(m, 2)) == (22, 22)


def test_a_free_agent_takes_an_empty_spot_before_anyone_is_released():
    m = fresh(); d = m.d
    d.put(d.L, d.lf, 10, 'ykFq', 0); d.player_put(10, 'dXSB', 0); d.player_put(10, 'dbBW', 0); d._maps = None   # an empty row on team 1
    plan = ops.plan_move(m, 10, 1)                     # team 1 also has forwards who could be released for him
    assert plan['action'] == 'claim' and plan['victim'] is None, plan
    ops.move_to(m, 10, 1)
    assert d.player_get(10, 'dXSB') == 1 and [i for i in range(d.P.n) if d.player_get(i, 'dXSB') == 0] == []


def test_the_roster_check_gives_a_free_agent_the_empty_spot(monkeypatch):
    m = fresh(); d = m.d; tri = so.sync.TEAM_NAME[0]
    d.put(d.L, d.lf, 10, 'ykFq', 0); d.player_put(10, 'dXSB', 0); d.player_put(10, 'dbBW', 0); d._maps = None
    m._real = {10: tri}
    for name in ('_settle_real',): monkeypatch.setattr(so, name, lambda *a, **k: [])
    r = so.apply_moves(m, [10])
    assert r['moved'] == 1 and not r['failed'], r
    assert d.player_get(10, 'dXSB') == 1 and [i for i in range(d.P.n) if d.player_get(i, 'dXSB') == 0] == []


def test_bulk_move_takes_the_spots_along():
    m = move_model(); was = teams_of(m); a, b = spots(m, 1), spots(m, 2)
    r = ops.bulk_edit(m, 'move_team', [5, 6], {'team': 2})
    assert r['applied'] == 2 and not r['failed'], r
    assert [i for i in range(m.d.P.n) if m.d.player_get(i, 'dXSB') != was[i]] == [5, 6]
    assert (spots(m, 1), spots(m, 2)) == (a - 2, b + 2)


def test_bulk_move_onto_a_full_team_does_not_pick_the_same_partner_twice(monkeypatch):
    m = move_model(); monkeypatch.setattr(tr, 'NHL_SPOTS_MAX', 22)
    r = ops.bulk_edit(m, 'move_team', [5, 6], {'team': 2})
    assert r['applied'] == 2 and not r['failed'], r
    assert m.d.player_get(5, 'dXSB') == 2 and m.d.player_get(6, 'dXSB') == 2
    assert (spots(m, 1), spots(m, 2)) == (22, 22)


def test_the_sync_preview_counts_the_spot_a_player_brings():
    m = fresh(owner37=0)
    inc = _players(m, 22, 24)                          # two forwards from team 2, on top of the farm team's own 14
    t37 = _players(m, 44, 66) + inc + [_sp('Zoe Newforward', 'RW', '2005-01-01')]
    p = ahl_sync.plan(m, _teams(m, None, _players(m, 24, 44), t37))
    assert sorted(mv['id'] for mv in p['moves']) == [22, 23]        # both fit: each arrives with his row
    assert p['adds'] == []                                          # a new player brings none, and every row is taken
