"""Tests for tool/ovr_calc.py (derived overall). Pure functions, fake values only; no game needed."""
import pytest

import ovr_calc as oc

SK = list(oc.WEIGHTS['C'][1])
GK = list(oc.WEIGHTS['G'][1])


def attrs_all(names, v): return {k: v for k in names}


def test_derive_is_clamped_to_40_99():
    assert oc.derive_ovr('S', 'C', attrs_all(SK, 1)) == 40
    assert oc.derive_ovr('S', 'C', attrs_all(SK, 99)) == 99
    assert oc.derive_ovr('G', 'G', attrs_all(GK, 1)) == 40


def test_every_position_has_weights_and_none_negative():
    assert set(oc.WEIGHTS) == {'C', 'LW', 'RW', 'LD', 'RD', 'G'}
    for pos, (_, w) in oc.WEIGHTS.items():
        assert w and all(x > 0 for x in w.values()), pos


def test_raising_an_attribute_never_lowers_the_result():
    base = attrs_all(SK, 70)
    for pos in ('C', 'LW', 'RW', 'LD', 'RD'):
        lo = oc.derive_raw(pos, base)
        for k in oc.WEIGHTS[pos][1]:
            assert oc.derive_raw(pos, {**base, k: 80}) > lo


def test_kind_and_position_must_agree():
    with pytest.raises(ValueError): oc.derive_ovr('G', 'C', {})
    with pytest.raises(ValueError): oc.derive_ovr('S', 'G', {})
    with pytest.raises(ValueError): oc.derive_ovr('S', 'X', {})


def test_delta_rule_keeps_existing_overall_when_nothing_changes():
    a = attrs_all(SK, 75)
    assert oc.apply_delta(83, 'C', a, dict(a)) == 83


def test_delta_rule_moves_overall_by_the_derived_change_only():
    old = attrs_all(SK, 75); new = {**old, SK[0]: 85}
    d = oc.derive_raw('C', new) - oc.derive_raw('C', old)
    assert d > 0
    assert oc.apply_delta(83, 'C', old, new) == round(83 + d)
    assert oc.apply_delta(83, 'C', new, old) == round(83 - d)      # and back


def test_delta_rule_clamps():
    low = attrs_all(SK, 1); high = attrs_all(SK, 99)
    assert oc.apply_delta(98, 'C', low, high) == 99
    assert oc.apply_delta(45, 'C', high, low) == 40


def test_warning_thresholds():
    a = attrs_all(SK, 75); der = oc.derive_ovr('S', 'C', a)
    assert oc.check_ovr('S', 'C', der, a) is None
    assert oc.check_ovr('S', 'C', der + oc.SOFT_WARN - 1, a) is None
    assert oc.check_ovr('S', 'C', der + oc.SOFT_WARN, a)['level'] == 'soft'
    assert oc.check_ovr('S', 'C', der - oc.SOFT_WARN, a)['level'] == 'soft'
    assert oc.check_ovr('S', 'C', der + oc.LOUD_WARN, a)['level'] == 'loud'
    w = oc.check_ovr('S', 'C', der + oc.LOUD_WARN, a)
    assert w['derived'] == der and w['diff'] == oc.LOUD_WARN and 'approximation' in w['message']


def test_all_ones_with_overall_90_is_a_loud_warning():
    for kind, pos, names in (('S', 'C', SK), ('S', 'RD', SK), ('G', 'G', GK)):
        w = oc.check_ovr(kind, pos, 90, attrs_all(names, 1))
        assert w and w['level'] == 'loud'
