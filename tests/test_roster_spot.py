"""Give a roster spot: a player on an NHL team without a roster row takes the row (and line spots) of a player the user
picks, who goes down to the club's farm team. Synthetic roster (tests/synthetic_db.py via the lines-test fixture:
NHL teams 1 and 2, AHL team 37)."""
import os
import sys
import types

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "tool"))
sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "tool", "gui"))

import journal
import lineup
import ops
import ops.sync_ops as so
from test_lines_any_league import fresh


@pytest.fixture
def m(monkeypatch):
    m = fresh()
    m.journal = journal.Journal(m.d, m)
    monkeypatch.setattr(so, '_ahl', lambda m_: types.SimpleNamespace(parent={36: 1}))     # team 37 is team 1's farm team
    # player 21 (team 1, scratch row 21) loses his roster row: its ZBac key no longer points at him
    d = m.d; k = d.get(d.E, d.ef, 21, 'XSWT')
    z = next(z for z in range(d.L.n) if d.get(d.L, d.lf, z, 'vfEq') == k)
    d.put(d.L, d.lf, z, 'ykFq', 0); d._maps = None
    return m


def test_candidates_are_the_teams_players_of_the_same_group_with_a_row_weakest_first(m):
    c = ops.roster_spot_candidates(m, 21)
    assert c['farm'] == 37 and c['candidates']
    ovrs = [x['ovr'] for x in c['candidates']]
    assert ovrs == sorted(ovrs) and 21 not in [x['id'] for x in c['candidates']]
    g = lineup.group(m.summary(21)['pos'])
    assert all(lineup.group(m.summary(x['id'])['pos']) == g for x in c['candidates'])


def test_preview_changes_nothing_and_apply_gives_the_row_and_sends_the_other_player_down(m):
    down = next(x for x in ops.roster_spot_candidates(m, 21)['candidates'] if x['dressed'])['id']
    tm = lineup.Team(m, 0); r = tm.row_of(down); spots = sorted(tm.flags(r))
    before = bytes(m.d.db)
    pv = ops.roster_spot_preview(m, 21, down)
    assert bytes(m.d.db) == before and pv['ok'], pv
    assert pv['message'].startswith("%s %s takes %s %s's roster spot and line spots on " % (m.names[21] + m.names[down]))
    m.journal.begin('move'); msg = ops.roster_spot(m, 21, down); e = m.journal.commit()
    assert msg == pv['message']
    assert tm.row_of(21) == r and sorted(tm.flags(r)) == spots          # same row, same line spots
    assert m.d.player_get(down, 'dXSB') == 37 and m.d.player_get(down, 'dbBW') == 1
    m.journal.undo()
    assert bytes(m.d.db) == before


def test_a_player_who_cannot_make_room_is_refused(m):
    other = next(i for i in range(m.d.P.n) if m.d.player_get(i, 'dXSB') == 2)
    with pytest.raises(ValueError, match='cannot make room'):
        ops.roster_spot(m, 21, other)


def test_a_player_with_a_roster_spot_is_refused(m):
    with pytest.raises(ValueError, match='already has a roster spot'):
        ops.roster_spot_candidates(m, 0)
