"""An empty roster spot that came with EA's roster (Utah's: past the roster table's record count, nobody dresses from it,
no line spot) is shown as a grey note on the team page, not as a problem: the team is OK in the Teams list and in
Check all lines. Any other empty roster spot is still reported. Synthetic roster only (tests/synthetic_db.py: team 0 =
rows/players 0-21, 20-21 are scratch)."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "tool"))
sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "tool", "gui"))

import lineup
import model
import ops
from synthetic_db import make_synthetic_db
from test_lines_any_league import FixtureDB, LinesModel

EMPTY = "1 empty roster row(s)"


class M(LinesModel):
    _team_state = model.Model._team_state
    _leftover_row = model.Model._leftover_row
    _leftover_note = model.Model._leftover_note
    _spots_mixed = model.Model._spots_mixed
    _spots_open = model.Model._spots_open


def team_with_an_empty_spot(dressed=0, spot=False):
    m = M(FixtureDB(make_synthetic_db(teams=(0,))))
    d = m.d; E = d.E
    on = lineup.Team(m, 0).on
    d.put(E, d.ef, 21, 'XSWT', 999999)                  # a key no player has: row 21 is empty
    d.put(E, d.ef, 21, on, dressed)
    for b in lineup.ALL_TAGS:
        if b in d.ef: d.put(E, d.ef, 21, b, 0)
    if spot:
        d.put(E, d.ef, 21, next(b for b in lineup.F_TAGS if b in d.ef), 1)
    return m


def state(m):
    idx = m._roster_index()
    return m._team_state(0, idx)[3], m._leftover_note(0, idx)


def past_the_count(m):
    m.d.E.rec_cnt = 21                                  # row 21 lies past the record count, like Utah's row


def test_an_empty_spot_inside_the_table_is_still_reported():
    m = team_with_an_empty_spot()
    issues, note = state(m)
    assert EMPTY in issues and note is None


def test_an_empty_spot_from_eas_roster_is_a_note_not_a_problem():
    m = team_with_an_empty_spot(); past_the_count(m)
    issues, note = state(m)
    assert EMPTY not in issues
    assert note == ("Club001 has one empty roster spot. It came with EA's roster and doesn't affect the lines or games, "
                    "so there is nothing to fix.")
    t = next(t for t in ops.lines_check(m, 'nhl')['teams'] if t['number'] == 1)
    assert 'empty_rows' not in {i['kind'] for i in t['issues']}


def test_an_empty_spot_that_still_dresses_or_holds_a_line_spot_is_reported():
    for kw in ({'dressed': 1}, {'spot': True}):
        m = team_with_an_empty_spot(**kw); past_the_count(m)
        issues, note = state(m)
        assert note is None and any('empty roster row' in x for x in issues), kw
