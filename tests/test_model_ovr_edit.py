"""Model.edit applies the delta rule to the stored overall (fake rating tables, no game or save needed)."""
import eaattr
import model
import ovr_calc as oc


class FakeD:
    def __init__(self, vals, pos): self.vals = vals; self.pos = pos; self.db = bytearray(64)
    def get(self, T, f, r, col): return self.vals.get(col, 0)
    def put(self, T, f, r, col, v): self.vals[col] = v
    def player_get(self, i, tag): return self.pos if tag == 'gkKW' else 0


class FakeT:
    rec0 = 0; rs = 8


def make(pos_code, kind, ovr, attr_value):
    cols = eaattr.GOALIE if kind == 'G' else eaattr.SKATER
    vals = {c: attr_value for c in cols.values()}; vals['hFLF'] = ovr
    m = model.Model.__new__(model.Model)
    m.d = FakeD(vals, pos_code); m.snap = {}; m.edited = set(); m.log = []; m.names = {0: ('A', 'B')}
    m.sidx = None; m.sidx_touched = set(); m.sidx_stale = False   # search-index hooks (issue #34); this fake never searches
    m.rows = lambda i: (kind, 0)
    m.table = lambda k: (FakeT(), {})
    return m, vals, cols


def test_attribute_edit_moves_stored_overall_by_derived_delta():
    m, vals, cols = make(1, 'S', 83, 75)               # 1 = C
    old = {k: 75 for k in cols}; new_val = 85; key = next(iter(oc.WEIGHTS['C'][1]))
    expect = oc.apply_delta(83, 'C', old, {**old, key: new_val})
    ch = m.edit(0, {'attrs': {key: new_val}})
    assert vals['hFLF'] == expect and expect > 83
    assert any(c.startswith('overall 83->') for c in ch)


def test_explicit_overall_wins_over_delta_rule():
    m, vals, cols = make(1, 'S', 83, 75); key = next(iter(oc.WEIGHTS['C'][1]))
    m.edit(0, {'ovr': 70, 'attrs': {key: 85}})
    assert vals['hFLF'] == 70


def test_no_attribute_change_leaves_overall_alone():
    m, vals, cols = make(1, 'S', 83, 75); key = next(iter(oc.WEIGHTS['C'][1]))
    m.edit(0, {'attrs': {key: 75}})
    assert vals['hFLF'] == 83


def test_goalie_edit_uses_goalie_weights():
    m, vals, cols = make(6, 'G', 80, 70); key = next(iter(oc.WEIGHTS['G'][1]))
    m.edit(0, {'attrs': {key: 90}})
    assert vals['hFLF'] > 80


def test_ovr_check_warns_for_all_ones_ninety():
    m, vals, cols = make(1, 'S', 90, 1)
    r = m.ovr_check(0, 90, {k: 1 for k in cols})
    assert r['warning']['level'] == 'loud' and r['derived'] == 40
    pv = m.preview_ovr(0, {}, typed=90)
    assert pv['ovr'] == 90 and pv['warning']['level'] == 'loud'
