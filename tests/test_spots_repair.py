"""Repair line spots: a team whose line spot columns are mixed up (lineup.bad_columns) gets them back in order, so its
lines can be read and set again. The shipped NHL 27 roster has three shapes: doubled spots that all come from one extra
row of a player of another team (OTT) or an empty row (UTA), which are repaired, and spots nobody holds (ANA's line 2
centre set), which are left alone: the game fills them during a match, and giving them to a player made the game crash
at the Ducks' fourth-line faceoff (lineup.OPEN_SPOTS; tested in game, December 2026). Synthetic roster only (tests/synthetic_db.py: team 0 = rows/players 0-21, 20-21 are scratch)."""
import os
import sys

import pytest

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


def spot_flags(m, r):
    tm = lineup.Team(m, 0)
    return [b for b in tm.flags(r) if b in lineup.ALL_TAGS]


def put(m, r, tag, v):
    m.d.put(m.d.E, m.d.ef, r, tag, v)


def on_tag(m):
    return lineup.Team(m, 0).on


def apply(m):
    m.journal.begin('lines')
    r = ops.spots_repair(m, 1)
    m.journal.commit()
    return r


def readable(m):
    return lineup.read_lines(m, 0) is not None and lineup.check_team(m, 0) == []


def test_a_clean_team_has_nothing_to_repair():
    m = one()
    pv = ops.spots_repair_preview(m, 1)
    assert pv['can_apply'] is False and 'nothing to repair' in pv['reason']


def test_spots_nobody_holds_are_left_alone():
    m = one()
    lost = spot_flags(m, 0)                              # row 0: a dressed forward's whole set of spots
    for b in lost: put(m, 0, b, 0)
    put(m, 0, on_tag(m), 0)                              # ... and he no longer dresses: 19 dressed
    assert not readable(m)
    before = bytes(m.d.db)
    pv = ops.spots_repair_preview(m, 1)
    assert pv['can_apply'] is False and pv['changes'] == 0
    assert "the game fills them during a match; giving them to a player makes the game crash" in pv['reason']
    with pytest.raises(ValueError, match="can't repair the line spots"):
        ops.spots_repair(m, 1)
    assert bytes(m.d.db) == before


def test_doubled_spots_from_a_row_of_another_teams_player_are_taken_off_that_row():
    m = one()
    copy = spot_flags(m, 1) + spot_flags(m, 2)           # row 21 (scratch) gets a second copy of rows 1 and 2's spots
    for b in copy: put(m, 21, b, 1)
    m.d.player_put(21, 'dXSB', 3)                        # ... and its player now plays for another team
    assert not readable(m)
    pv = ops.spots_repair_preview(m, 1)
    assert pv['can_apply'] and pv['changes'] == len(copy)
    team = m.club_name(1)
    assert pv['steps'] == ["%s %s's roster row (he plays for %s) has a leftover copy of %d of %s's line spots. The repair removes "
                           "the copy; %s's players keep their spots." % (tuple(m.names[21]) + (ops.linescheck._team_label(m, 3), len(copy), team, team))]
    apply(m)
    assert readable(m) and spot_flags(m, 21) == [] and spot_flags(m, 1) and spot_flags(m, 2)


def test_doubled_spots_from_an_empty_dressed_row_also_undress_it():
    m = one()
    copy = spot_flags(m, 3)
    for b in copy: put(m, 21, b, 1)
    put(m, 21, on_tag(m), 1)                             # 21 dressed rows now
    put(m, 21, 'XSWT', 999999)                           # a key no player has: an empty row
    pv = ops.spots_repair_preview(m, 1)
    assert pv['can_apply'] and pv['changes'] == len(copy) + 1
    assert pv['steps'][0].startswith('An empty roster row has a leftover copy of %d of ' % len(copy))
    assert 'The repair removes the copy and takes that row out of the dressed lineup; ' in pv['steps'][0]
    apply(m)
    assert readable(m)


def test_doubled_spots_held_by_a_player_of_the_team_are_refused():
    m = one()
    for b in spot_flags(m, 1): put(m, 21, b, 1)          # the extra holder plays for this team: whose spots are they?
    pv = ops.spots_repair_preview(m, 1)
    assert pv['can_apply'] is False and 'plays for this team' in pv['reason']
    with pytest.raises(ValueError, match="can't repair the line spots"):
        ops.spots_repair(m, 1)


def test_doubled_spots_without_one_common_row_are_refused():
    m = one()
    for b in spot_flags(m, 1): put(m, 20, b, 1)
    for b in spot_flags(m, 2): put(m, 21, b, 1)
    pv = ops.spots_repair_preview(m, 1)
    assert pv['can_apply'] is False and 'one extra roster row' in pv['reason']


def test_a_failed_repair_changes_nothing(monkeypatch):
    m = one()
    for b in spot_flags(m, 1): put(m, 21, b, 1)          # a repairable shape: another team's player holds a copy
    m.d.player_put(21, 'dXSB', 3)
    before = bytes(m.d.db)
    monkeypatch.setattr(lineup, 'check_team', lambda m_, t: ['column XvAa held 2x'])
    m.journal.begin('lines')
    with pytest.raises(ValueError, match='nothing was changed'):
        ops.spots_repair(m, 1)
    assert m.journal.commit() is None and bytes(m.d.db) == before


def test_a_change_that_ends_where_it_started_leaves_no_pending_entry():
    """A lineup re-deal clears every line marker and sets it again: on OTT an unchanged lineup was 228 pending changes."""
    m = one()
    b = spot_flags(m, 0)[0]
    m.journal.begin('fix')
    put(m, 0, b, 0); put(m, 0, b, 1)                     # off and on again
    assert m.journal.commit() is None
    m.journal.begin('fix')
    put(m, 0, b, 0); put(m, 0, b, 1); put(m, 0, b, 0)    # the net change is one field, recorded once
    e = m.journal.commit()
    assert [(f['field'], f['old'], f['new']) for f in e['fields']] == [(b, 1, 0)]


def test_fix_lines_on_lines_that_are_in_order_says_nothing_changed():
    m = one()
    before = bytes(m.d.db)
    m.journal.begin('fix')
    r = ops.autofix(m, '1')
    assert m.journal.commit() is None and bytes(m.d.db) == before
    assert r['unchanged'] is True and r['message'] == "1's lines are already in order, so nothing was changed."


def test_the_team_list_flags_mixed_up_line_spots():
    """The Teams list said OK for Ottawa while its page said its line spots were mixed up: the list's health check
    now looks at the line spots too (model.Model._spots_mixed, the lineup.bad_columns rule)."""
    import model
    import slotmap
    m = one(); rows = lineup.Team(m, 0).rows()
    mixed = lambda: model.Model._spots_mixed(m, rows)
    assert mixed() is False
    hidden = next((b for b in slotmap.OTHER_TAGS if b in m.d.ef and any(m.d.get(m.d.E, m.d.ef, r, b) for r in rows)), None)
    if hidden:
        for r in rows: put(m, r, hidden, 0)               # a hidden column nobody holds is fine
        assert mixed() is False
    put(m, 0, spot_flags(m, 0)[0], 0)                    # a line spot nobody holds is not
    assert mixed() is True
    assert model.SPOTS_MIXED == "Line spots are mixed up in the roster, so the lines can't be set"


def test_the_lines_report_explains_spots_nobody_holds():
    m = one()
    for b in spot_flags(m, 0): put(m, 0, b, 0)
    put(m, 0, on_tag(m), 0)
    t = next(t for t in ops.lines_check(m, 'nhl')['teams'] if t['number'] == 1)
    assert t['spots_repair'] is False
    assert t['advice'].startswith('This team is fine in game: Nobody holds ')
    assert t['advice'].endswith(". Because of that its lines can't be set in the editor.")


def _fill_open_spots(m, r):
    """What Repair line spots did to Anaheim before 2026.12.6: one row gets the open spots and is dressed."""
    for b in lineup.OPEN_SPOTS[0]: put(m, r, b, 1)
    put(m, r, on_tag(m), 1)


def test_open_spots_filled_by_an_old_repair_are_found_and_emptied():
    m = one()                                            # the synthetic team 0 is Anaheim's block
    tags = lineup.OPEN_SPOTS[0]
    holders = [r for r in lineup.Team(m, 0).rows() if any(m.d.get(m.d.E, m.d.ef, r, b) for b in tags)]
    for r in holders:
        for b in tags: put(m, r, b, 0)
    assert lineup.filled_open_spots(m) == []
    _fill_open_spots(m, 20)                              # row 20: a scratch player gets them, as Hamblin did
    assert lineup.filled_open_spots(m) == [(0, [20])]
    assert lineup.empty_open_spots(m) == [0]
    assert spot_flags(m, 20) == [] and not m.d.get(m.d.E, m.d.ef, 20, on_tag(m))   # nothing left: scratched again
    assert lineup.filled_open_spots(m) == [] and lineup.empty_open_spots(m) == []


def test_emptying_open_spots_keeps_a_player_who_has_other_spots_dressed():
    m = one()
    keep = [b for b in spot_flags(m, 0) if b not in lineup.OPEN_SPOTS[0]]
    assert keep
    for b in lineup.OPEN_SPOTS[0]: put(m, 0, b, 1)
    lineup.empty_open_spots(m)
    assert spot_flags(m, 0) == keep and m.d.get(m.d.E, m.d.ef, 0, on_tag(m)) == 1
    assert all(not m.d.get(m.d.E, m.d.ef, r, b) for r in lineup.Team(m, 0).rows() for b in lineup.OPEN_SPOTS[0])
