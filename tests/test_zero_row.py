"""The roster row whose toWX is 0 (rostermod.DB.zero_rows). EA's NHL 27 roster has one in use: Mikael Granlund's
Anaheim row, dressed and holding Line 2 centre and its related spots. Before 2026.12.6 the editor skipped it, took the
Ducks' line 2 centre spots for empty, and Repair line spots gave a second copy of them to another row; games with the
Ducks then crashed at a faceoff (tested in game, December 2026). Synthetic roster only (tests/synthetic_db.py: team 0 =
rows/players 0-21, row i is player i's, rows 20-21 are scratch)."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "tool"))
sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "tool", "gui"))

import journal
import lineup
import ops
from synthetic_db import make_synthetic_db
from test_lines_any_league import FixtureDB, LinesModel


def one():
    m = LinesModel(FixtureDB(make_synthetic_db(teams=(0,))))
    m.journal = journal.Journal(m.d, m)
    return m


def put(m, r, tag, v):
    m.d.put(m.d.E, m.d.ef, r, tag, v)
    m.d._maps = None


def get(m, r, tag):
    return m.d.get(m.d.E, m.d.ef, r, tag)


def spots(m, r):
    return [b for b in lineup.Team(m, 0).flags(r) if b in lineup.ALL_TAGS]


def on(m):
    return lineup.Team(m, 0).on


def readable(m):
    return lineup.read_lines(m, 0) is not None and lineup.check_team(m, 0) == []


def zero(m, r=4):
    """Row r, a dressed forward with line spots, gets toWX 0, as Granlund's row has."""
    put(m, r, 'toWX', 0)
    return r


def test_a_dressed_row_whose_towx_is_0_is_a_roster_row():
    m = one()
    r = zero(m)
    assert m.d.zero_rows() == {r} and m.d.in_use(r)
    assert r in lineup.Team(m, 0).rows() and lineup.Team(m, 0).row_of(r) == r
    assert readable(m)
    t = next(t for t in ops.lines_check(m, 'nhl')['teams'] if t['number'] == 1)
    assert t['issues'] == []


def test_the_lines_of_a_team_with_that_row_can_be_set():
    m = one()
    r = zero(m)
    st = ops.lines_state(m, 1)
    F, D, G = list(st['default']['F']), st['default']['D'], st['default']['G']
    i = F.index(r); F[i], F[-1] = F[-1], F[i]                   # the zero row's player moves to another line
    m.journal.begin('lines'); ops.set_lines(m, 1, F, D, G); m.journal.commit()
    assert readable(m) and lineup.read_lines(m, 0)['F'] == F
    assert get(m, r, on(m)) == 1 and spots(m, r)


def test_a_spare_row_of_a_player_on_another_team_is_not_a_roster_row():
    m = one()
    r = zero(m)
    m.d.player_put(r, 'dXSB', 3)                                  # the player plays elsewhere: the row is a spare
    assert m.d.zero_rows() == set() and not m.d.in_use(r)


def test_an_undressed_row_holding_spots_is_not_a_roster_row():
    m = one()
    r = zero(m); put(m, r, on(m), 0)                              # EA's spare rows: never dressed, often old spots
    assert spots(m, r) and m.d.zero_rows() == set()


def test_a_scratched_row_without_spots_still_is():
    m = one()
    r = zero(m); put(m, r, on(m), 0)
    for b in spots(m, r): put(m, r, b, 0)
    assert m.d.zero_rows() == {r}


def _old_repair(m, r, to=20):
    """What Repair line spots did before 2026.12.6: row `to` got a copy of the zero row's spots and was dressed."""
    tags = spots(m, r)
    for b in tags: put(m, to, b, 1)
    put(m, to, on(m), 1)
    return tags


def test_the_copy_an_old_repair_made_is_found_and_repaired():
    m = one()
    r = zero(m); tags = _old_repair(m, r)
    assert not readable(m)
    assert lineup.zero_row_copies(m) == [(0, 20, tags)]
    pv = ops.spots_repair_preview(m, 1)
    assert pv['can_apply'] and pv['changes'] == len(tags) + 1
    assert "holds a copy of %d of Test05 Skater05's line spots" % len(tags) in pv['steps'][0]
    m.journal.begin('lines'); ops.spots_repair(m, 1); m.journal.commit()
    assert readable(m) and spots(m, 20) == [] and get(m, 20, on(m)) == 0
    assert spots(m, r) == tags and get(m, r, on(m)) == 1           # the zero row keeps its spots


def test_saving_undoes_the_copy():
    m = one()
    r = zero(m); tags = _old_repair(m, r)
    assert lineup.undo_zero_row_copies(m) == [0]
    assert readable(m) and spots(m, 20) == [] and get(m, 20, on(m)) == 0 and spots(m, r) == tags
    assert lineup.undo_zero_row_copies(m) == []


def test_undoing_the_copy_keeps_a_player_with_other_spots_dressed():
    m = one()
    r = zero(m); tags = spots(m, r)
    own = spots(m, 5)
    for b in tags: put(m, 5, b, 1)
    lineup.undo_zero_row_copies(m)
    assert spots(m, 5) == own and get(m, 5, on(m)) == 1


def test_a_leftover_second_row_of_that_player_is_ignored():
    # the old repair gave Granlund Hamblin's row; with the copy taken off it stays his, undressed and without spots
    m = one()
    r = zero(m)
    m.d.put(m.d.L, m.d.lf, 20, 'ykFq', m.d.player_get(r, 'wBIz'))   # row 20's key now names the zero row's player
    m.d._maps = None
    assert get(m, 20, on(m)) == 0 and spots(m, 20) == []
    assert not m.d.in_use(20) and lineup.Team(m, 0).row_of(r) == r
    assert readable(m)
    put(m, 20, on(m), 1)                                          # dressed, it is a roster row again
    assert m.d.in_use(20)


def test_a_copy_spread_over_two_rows_by_later_lines_is_repaired():
    # the old repair's copy, then lines set in the old editor moved part of it (line 2 centre) to another row
    m = one()
    r = zero(m); tags = _old_repair(m, r)
    moved = [b for b in tags if b in lineup.F_TAGS]
    assert moved
    for b in moved: put(m, 20, b, 0); put(m, 21, b, 1)
    put(m, 21, on(m), 1)
    assert sorted(row for _, row, _ in lineup.zero_row_copies(m)) == [20, 21]
    pv = ops.spots_repair_preview(m, 1)
    assert pv['can_apply'] and len(pv['steps']) == 2 and all('holds a copy of' in s for s in pv['steps'])
    m.journal.begin('lines'); ops.spots_repair(m, 1); m.journal.commit()
    assert readable(m) and spots(m, r) == tags
    assert not get(m, 20, on(m)) and not get(m, 21, on(m)) and spots(m, 20) == spots(m, 21) == []
