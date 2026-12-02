"""Ratings policy tests (issue #21 signed-off policy, implemented for #19).

Formula and override-tier coverage is synthetic (tmp CSV / EA files, no game data,
no network). The Part A guard gets a byte-level tamper test on a real test slot
(NHL27_TEST_SAVE; skipped on CI) and a no-op pass on the synthetic fixture, which
has no rating tables.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tool'))

import pytest

import ratings_policy as rp
from sources import base


def src(name='Casey Moreau', pos='RW', dob='2007-01-15', ratings=None):
    return base.SrcPlayer(name=name, pos=pos, dob=dob, ratings=ratings or {})


# ---------------------------------------------------------------- the formula

@pytest.mark.parametrize('league, pos, age, ovr', [
    # the signed-off table, one case per league/group and each age band
    ('ahl', 'RW', 19, 62 - 3),      # -3 band (19-20)
    ('ahl', 'RW', 18, 62 - 6),      # -6 band
    ('ahl', 'RW', 21, 62),          # 0 band (21-26)
    ('ahl', 'D', 27, 60 - 2),       # -2 band (27-29)
    ('ahl', 'G', 30, 62 - 4),       # -4 band (30+)
    ('ahl', 'G', 24, 62),
    ('ahl', 'D', 24, 60),
    ('nhl', 'C', 20, 70 - 3),
    ('nhl', 'D', 22, 68),
    ('nhl', 'G', 24, 68),
    ('other', 'F', 24, 58),
    ('other', 'D', 24, 56),
    ('unknownleague', 'F', 24, 58),  # unknown league falls back to 'other'
])
def test_formula_bands(league, pos, age, ovr):
    r = rp.for_new_player(src(pos=pos, dob='%d-01-01' % (2026 - age)), league, overrides={}, ea={})
    assert r['ovr'] == ovr, (league, pos, age, r)


@pytest.mark.parametrize('pos, ovr, role', [
    ('RW', 95, 2), ('RW', 85, 3), ('RW', 75, 4), ('RW', 71, 5),
    ('LD', 80, 3), ('LD', 75, 4), ('LD', 69, 5),
    ('G', 90, 2), ('G', 82, 3), ('G', 75, 4), ('G', 71, 5),
])
def test_role_bands(pos, ovr, role):
    # force the overall with an override (tier 1) so the band is what is tested
    r = rp.for_new_player(src(pos=pos), 'ahl', overrides={'caseymoreau': {'ovr': ovr, 'role': None, 'pot': None}}, ea={})
    assert r['role'] == role, (pos, ovr, r)


@pytest.mark.parametrize('age, pot', [(22, 'HIGH'), (23, 'MED'), (26, 'MED'), (27, 'LOW'), (None, 'LOW')])
def test_potential_rule(age, pot):
    dob = '' if age is None else '%d-06-01' % (2026 - age)
    r = rp.for_new_player(src(dob=dob), 'ahl', overrides={}, ea={})
    assert r['pot'] == pot


def test_worked_examples_from_the_policy_doc():
    # docs/ratings-policy.md, the four signed-off examples
    r = rp.for_new_player(src('Casey Moreau', 'RW', '2007-01-15'), 'ahl', overrides={}, ea={})
    assert (r['ovr'], r['role'], r['pot']) == (59, 5, 'HIGH')
    r = rp.for_new_player(src('Piotr Zielinski', 'G', '2002-05-01'), 'ahl', overrides={}, ea={})
    assert (r['ovr'], r['role'], r['pot']) == (62, 5, 'MED')
    ov = {'aidenkowalski': {'ovr': 74, 'role': None, 'pot': None}}
    r = rp.for_new_player(src('Aiden Kowalski', 'C', '2006-03-10'), 'nhl', overrides=ov, ea={})
    assert (r['ovr'], r['role'], r['pot'], r['from']) == (74, 4, 'HIGH', 'override')
    ea = {'dmitrivolkov': (78, 'D')}
    r = rp.for_new_player(src('Dmitri Volkov', 'D', '2004-11-02'), 'nhl', overrides={}, ea=ea)
    assert (r['ovr'], r['role'], r['pot'], r['from']) == (78, 3, 'HIGH', 'ea')


# ---------------------------------------------------------------- the override tiers

def test_override_tier_beats_everything(tmp_path):
    csv = tmp_path / 'ov.csv'
    csv.write_text('# comment\nCasey Moreau|71,3\nOwen Price|64\n', encoding='utf8')
    ov = rp.load_overrides(str(csv))
    # CSV beats source ratings AND EA tables
    r = rp.for_new_player(src(ratings={'ovr': 88}), 'ahl', overrides=ov, ea={'caseymoreau': (90, 'F')})
    assert (r['ovr'], r['role'], r['from']) == (71, 3, 'override')
    # a line with only ovr: role/pot fall back to the bands (age 29 -> LOW)
    r = rp.for_new_player(src('Owen Price', 'LD', '1997-01-01'), 'ahl', overrides=ov, ea={})
    assert (r['ovr'], r['role'], r['pot'], r['from']) == (64, 5, 'LOW', 'override')


def test_source_tier_beats_ea_and_formula():
    r = rp.for_new_player(src(ratings={'ovr': 77}), 'ahl', overrides={}, ea={'caseymoreau': (90, 'F')})
    assert (r['ovr'], r['from']) == (77, 'source')
    r = rp.for_new_player(src(ratings={'ovr': 77, 'role': 4}), 'ahl', overrides={}, ea={})
    assert r['role'] == 4


def test_ea_tier_beats_formula(tmp_path):
    f = tmp_path / 'ea300.txt'
    f.write_text('123|Casey|Moreau|74|F\n', encoding='utf8')
    r = rp.for_new_player(src(), 'ahl', overrides={}, ea=rp.ea_table([str(f)]))
    assert (r['ovr'], r['from']) == (74, 'ea')
    # nhlratings.txt style: Full Name|ovr
    f2 = tmp_path / 'nhl.txt'
    f2.write_text('Casey Moreau|66\n', encoding='utf8')
    r = rp.for_new_player(src(), 'ahl', overrides={}, ea=rp.ea_table([str(f2)]))
    assert (r['ovr'], r['from']) == (66, 'ea')


def test_lookup_is_order_and_accent_insensitive(tmp_path):
    csv = tmp_path / 'ov.csv'
    csv.write_text('Moreau Casey|70\n', encoding='utf8')   # last-first order
    ov = rp.load_overrides(str(csv))
    r = rp.for_new_player(src('Casey Moreau'), 'ahl', overrides=ov, ea={})
    assert (r['ovr'], r['from']) == (70, 'override')
    r = rp.for_new_player(src('Casey More\u00e1u'), 'ahl', overrides=ov, ea={})  # accents in the source name
    assert r['from'] == 'override'


def test_missing_files_are_a_noop():
    # neither local file exists on a clean checkout: the formula simply applies
    r = rp.for_new_player(src(), 'ahl',
                          overrides=rp.load_overrides(os.path.join('nowhere', 'nope.csv')),
                          ea=rp.ea_table([os.path.join('nowhere', 'nope.txt')]))
    assert r['from'] == 'formula'


# ---------------------------------------------------------------- X-Factors / shape

def test_result_carries_no_x_factors():
    r = rp.for_new_player(src(), 'ahl', overrides={}, ea={})
    assert set(r) == {'ovr', 'role', 'pot', 'from'}


# ---------------------------------------------------------------- Part A guard

def test_part_a_guard_passes_when_untouched_and_is_empty_on_the_synthetic_fixture():
    # the synthetic DB has no dSvy/mHuy tables: nothing to snapshot, check passes
    from synthetic_db import make_synthetic_db
    from rostermod import DB
    d = DB(make_synthetic_db((0, 1)))
    m = type('M', (), {'d': d})()
    snap = rp.snapshot_ratings(m)
    assert snap == {}
    rp.check_ratings_unchanged(m, snap)   # no rating tables -> nothing can be violated


def test_part_a_guard_catches_a_rating_write(real_save):
    # tamper one existing skater's overall in dSvy: the guard must raise
    import model
    import os as _os
    m = model.Model(_os.path.basename(real_save))
    d = m.d
    T = d.tabs['dSvy']
    fm = {x[0]: x for x in T.fields}
    v = d.get(T, fm, 0, 'hFLF')
    snap = rp.snapshot_ratings(m)
    rp.check_ratings_unchanged(m, snap)                    # clean before the write
    d.put(T, fm, 0, 'hFLF', (v or 1) + 3)
    with pytest.raises(ValueError, match='policy violation'):
        rp.check_ratings_unchanged(m, snap)


# ---------------------------------------------------------------- hygiene denylist

def test_override_csv_is_on_the_hygiene_denylist():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts'))
    import importlib
    chk = importlib.import_module('check_data_hygiene')
    v = chk.find_violations(['data/ratings_override.csv'])
    assert v and 'ratings_override' in v[0][0], v
