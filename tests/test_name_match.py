"""The roster matcher prefers the player whose name matches exactly over one it accepts by the first-three-letters rule
(Matt / Matthew). The real-roster check reported Andre Lee (LAK, in the game on the Kings' farm team) as missing because
"Andre Lee" also accepted the better-rated Anders Lee, and Create missing then refused him. Synthetic roster only."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "tool"))
sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "tool", "gui"))

import lineup
from dfo_match import Matcher
from synthetic_db import make_synthetic_db
from test_lines_any_league import FixtureDB, LinesModel


def two_lees():
    m = LinesModel(FixtureDB(make_synthetic_db(teams=(0,))))
    fwd = sorted((i for i in range(20) if lineup.group(m.summary(i)['pos']) == 'F'), key=lambda i: m.summary(i)['ovr'])
    andre, anders = fwd[0], fwd[-1]                       # Anders is the better-rated one
    assert m.summary(anders)['ovr'] > m.summary(andre)['ovr']
    m.names[andre] = ('Andre', 'Lee'); m.names[anders] = ('Anders', 'Lee')
    return m, andre, anders


def test_the_exact_name_wins_over_a_better_rated_near_match():
    m, andre, anders = two_lees()
    mt = Matcher(m)
    assert mt.find('Andre Lee', 'F', 'LAK') == andre
    assert mt.find('Anders Lee', 'F', 'NYI') == anders


def test_a_birth_date_rules_out_a_namesake_born_years_apart():
    m, andre, anders = two_lees()
    y = m.d.player_get(andre, 'qFnd') + 1900
    mt = Matcher(m)
    assert mt.find('Andre Lee', 'F', 'LAK', '%04d-07-26' % y) == andre
    assert mt.find('Andre Lee', 'F', 'LAK', '%04d-07-26' % (y + 1)) == andre        # a year off is still him
    other = m.d.player_get(anders, 'qFnd') + 1900
    far = next(v for v in range(1950, 2015) if abs(v - y) > 1 and abs(v - other) > 1)
    assert mt.find('Andre Lee', 'F', 'LAK', '%04d-01-01' % far) is None           # nobody of that age: missing


def test_the_three_letter_rule_still_matches_when_there_is_no_exact_name():
    m, andre, anders = two_lees()
    m.names[andre] = ('Someone', 'Else')
    assert Matcher(m).find('Andre Lee', 'F', 'LAK') == anders
