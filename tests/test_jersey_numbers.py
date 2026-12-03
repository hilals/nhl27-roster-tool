"""Jersey numbers (issue 13): the free-number list, no two players on one team with the same number, both places the save
keeps a number (player and roster spot), the newcomer giving way after a move, and the real-roster check setting real NHL
numbers (Larkin wears 89 for MTL because Evans has 71). Synthetic roster only; the Model edit test needs a real test save."""
import os
import sys
import types

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "tool"))
sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "tool", "gui"))

import journal
import rostermod
import sync
from ops import numbers
import ops.sync_ops as so
from test_lines_any_league import fresh

# fresh(): team 1 = players 0-21, team 2 = players 22-43, each numbered 1-22 in order (player and roster spot alike)


def row_number(m, i):
    rs = numbers.spots(m, i)
    assert len(rs) == 1
    return m.d.get(m.d.E, m.d.ef, rs[0], 'sVRt')


def test_free_numbers_leave_out_the_teammates_numbers_but_keep_his_own():
    m = fresh()
    free = numbers.free_numbers(m, 0)
    assert 1 in free                                   # his own
    assert not set(range(2, 23)) & set(free)           # his 21 teammates' numbers
    assert set(range(23, 100)) <= set(free) and 0 not in free


def test_a_free_agent_can_wear_any_number():
    m = fresh(); m.d.player_put(5, 'dXSB', 0)
    assert numbers.free_numbers(m, 5) == list(range(1, 100))


def test_a_taken_number_is_refused_and_names_who_wears_it():
    m = fresh()
    with pytest.raises(ValueError, match='#3 is already worn by Test03 Skater03'):
        numbers.check(m, 0, 3)
    for bad in (0, 100):
        with pytest.raises(ValueError, match='1-99'):
            numbers.check(m, 0, bad)
    assert numbers.check(m, 0, 23) == 23
    m.d.player_put(30, 'dXSB', 0)                          # a free agent's number blocks nobody
    assert numbers.check(m, 0, 23) == 23


def test_a_number_is_written_on_the_player_and_his_roster_spot_and_undo_brings_both_back():
    m = fresh(journal_=True)
    m.journal.begin('edit'); old = numbers.set_number(m, 0, 89); m.journal.commit()
    assert old == 1 and m.d.player_get(0, 'sVRt') == 89 and row_number(m, 0) == 89 and 0 in m.edited
    m.journal.undo()
    assert m.d.player_get(0, 'sVRt') == 1 and row_number(m, 0) == 1


def test_a_newcomer_whose_number_is_taken_gets_a_free_one_and_the_resident_keeps_his():
    m = fresh()
    # player 0 (#1, team 1) and player 23 (#2, team 2) trade places: both numbers are taken on the new team
    _, log = numbers.keep_unique(m, lambda: rostermod.swap_players(m.d, 0, 23))
    d = m.d
    assert d.player_get(0, 'dXSB') == 2 and d.player_get(23, 'dXSB') == 1
    assert d.player_get(22, 'sVRt') == 1 and d.player_get(1, 'sVRt') == 2      # residents keep theirs
    assert d.player_get(0, 'sVRt') == 40 and row_number(m, 0) == 40           # the first free number of the 40s
    assert d.player_get(23, 'sVRt') == 40 and row_number(m, 23) == 40
    for t in (1, 2):
        nums = [d.player_get(p, 'sVRt') for p in numbers.teammates(m, t)]
        assert len(nums) == len(set(nums))
    assert 'Test01 Skater01: #1 → #40 (%s)' % sync.TEAM_NAME[1] in log


def test_a_newcomer_with_a_free_number_keeps_it():
    m = fresh(); d = m.d
    numbers.set_number(m, 0, 77)
    _, log = numbers.keep_unique(m, lambda: rostermod.swap_players(d, 0, 23))
    assert d.player_get(0, 'sVRt') == 77 and log == ['Test24 Skater24: #2 → #40 (%s)' % sync.TEAM_NAME[0]]


def test_settle_gives_the_wanted_number_and_the_holder_his_own_real_one_if_free():
    m = fresh(); d = m.d
    # player 0 should wear 5 (held by player 4); player 4 should really wear 60, which is free
    ch = numbers.settle(m, 1, want={0: 5}, real={0: 5, 4: 60})
    assert d.player_get(0, 'sVRt') == 5 and d.player_get(4, 'sVRt') == 60
    assert sorted((p, o, n) for p, o, n in ch) == [(0, 1, 5), (4, 5, 60)]
    # player 1 should wear 60 now, held by player 4 whose real 60 is taken: 4 gets a free number
    numbers.settle(m, 1, want={1: 60}, real={1: 60, 4: 60})
    assert d.player_get(1, 'sVRt') == 60 and d.player_get(4, 'sVRt') == 40


def test_a_player_wearing_his_real_number_keeps_it_when_another_wears_it_too():
    """Graves (not on the real roster) and Levi (real #27) both wore 27 on EDM; Levi kept it only by luck of the order."""
    m = fresh(); d = m.d
    numbers.set_number(m, 9, 1)                        # player 9 now shares #1 with player 0, and 1 is his real number
    numbers.settle(m, 1, real={9: 1})
    assert d.player_get(9, 'sVRt') == 1 and d.player_get(0, 'sVRt') == 40


# ---- the real-roster check

def stub_real(monkeypatch, m, api):
    import dfo_match
    from sources import dailyfaceoff
    monkeypatch.setattr(so, 'real_rosters', lambda refresh: (api, {'source': 'saved', 'as_of': 'x'}))
    by = {'%s %s' % m.names[i]: i for i in range(m.d.P.n)}
    monkeypatch.setattr(dfo_match, 'Matcher', lambda m: types.SimpleNamespace(find=lambda name, grp, tri, dob='': by.get(name)))
    monkeypatch.setattr(dailyfaceoff, 'injured_by_team', lambda refresh=False: ({}, None))


def test_the_check_lists_a_player_on_the_right_team_with_another_number_and_apply_sets_it(monkeypatch):
    m = fresh(journal_=True); d = m.d; t1 = sync.TEAM_NAME[0]
    m.names[0] = ('Dylan', 'Larkin'); m.names[2] = ('Jake', 'Evans')
    numbers.set_number(m, 0, 71); numbers.set_number(m, 2, 72)                 # the game: Larkin 71, Evans 72
    api = {t1: [(1, 'Dylan', 'Larkin', 89, 'C', '1996-07-30'), (2, 'Jake', 'Evans', 71, 'C', '1996-06-02')]}
    stub_real(monkeypatch, m, api)
    r = so.realcheck(m, refresh=False)
    rows = {x['name']: x for x in r['not_on_team']}
    assert rows['Dylan Larkin']['kind'] == 'number' and rows['Dylan Larkin']['number'] == 89
    assert rows['Jake Evans']['kind'] == 'number' and rows['Jake Evans']['game_number'] == 72
    m.journal.begin('move'); a = so.apply_moves(m, [0, 2]); m.journal.commit()
    assert a['renumbered'] == 2 and not a['failed']
    assert d.player_get(0, 'sVRt') == 89 and row_number(m, 0) == 89
    assert d.player_get(2, 'sVRt') == 71 and row_number(m, 2) == 71
    assert not [x for x in so.realcheck(m, refresh=False)['not_on_team'] if x['kind'] == 'number']


def test_the_real_number_wins_and_the_player_wearing_it_gives_way(monkeypatch):
    m = fresh(); d = m.d; t1 = sync.TEAM_NAME[0]
    m.names[0] = ('Dylan', 'Larkin')
    api = {t1: [(1, 'Dylan', 'Larkin', 5, 'C', '1996-07-30')]}               # #5 is worn by player 4, not a real player
    stub_real(monkeypatch, m, api); so.realcheck(m, refresh=False)
    a = so.apply_moves(m, [0])
    assert d.player_get(0, 'sVRt') == 5 and d.player_get(4, 'sVRt') == 40
    assert any('Test05 Skater05: #5 → #40' in line for line in a['lines'])


# ---- the player editor (needs a real test save: NHL27_TEST_SAVE, a copy is used)

def test_model_edit_sets_a_free_number_refuses_a_taken_one_and_undo_restores_it(real_save, monkeypatch):
    import model
    monkeypatch.setattr(model, 'SAVES', os.path.dirname(real_save))
    m = model.Model(os.path.basename(real_save))
    d = m.d
    i = next(p for p in range(d.P.n) if 1 <= d.player_get(p, 'dXSB') <= 32 and m.names[p][1] and m.rows(p)[0] and numbers.spots(m, p))
    old = d.player_get(i, 'sVRt'); mate = next(p for p in numbers.teammates(m, d.player_get(i, 'dXSB'), but=i))
    with pytest.raises(ValueError, match='already worn'):
        m.edit(i, {'number': d.player_get(mate, 'sVRt')})
    new = next(n for n in numbers.free_numbers(m, i) if n != old)
    assert m.edit(i, {'number': new}) == ['number #%d->#%d' % (old, new)]
    assert d.player_get(i, 'sVRt') == new and row_number(m, i) == new and i in m.edited
    assert new in [n for n in m.detail(i)['bio']['free_numbers']]
    m.revert(i)
    assert d.player_get(i, 'sVRt') == old and row_number(m, i) == old and i not in m.edited
    # the save had him sharing a number with a teammate (Larkin and Evans at 71): undo still brings that number back
    mate_num = d.player_get(mate, 'sVRt')
    numbers.set_number(m, i, mate_num); m.num_snap.clear(); m.edited.discard(i)            # the "save" now has the shared number
    m.edit(i, {'number': new}); m.revert(i)
    assert d.player_get(i, 'sVRt') == mate_num
    # a teammate given his old number by an edit since: his new number stays and he is still edited
    m.edit(i, {'number': new})                                                               # i: mate_num -> new
    m.edit(mate, {'number': next(n for n in numbers.free_numbers(m, mate) if n not in (mate_num, new))})   # mate_num is free now
    other = next(p for p in numbers.teammates(m, d.player_get(i, 'dXSB'), but=i) if p != mate and m.rows(p)[0])
    m.edit(other, {'number': mate_num})                                                      # and taken again by an edit
    m.revert(i)
    assert d.player_get(i, 'sVRt') == new and i in m.edited
