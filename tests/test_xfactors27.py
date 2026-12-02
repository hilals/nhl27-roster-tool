"""NHL 27 X-Factors: three (code, level) slots per player (tool/xfactors27.py, docs/xfactors-nhl27.md).

Pure-module tests plus Model.edit on fake rating tables (the stand-in pattern of
test_model_ovr_edit.py), so no game or save is needed.
"""
import pytest

import eaattr
import model
import xfactors27 as X

SK = model.xf_catalog()['skater']
GK = model.xf_catalog()['goalie']


def row(**vals):
    v = {t: 0 for t in X.ALL_TAGS}; v.update(vals); return v


# ---- the ability list

def test_catalog_matches_the_in_game_cards():
    assert sorted(SK) == [c for c in range(1, 27) if c not in (11, 15, 21)]
    assert sorted(GK) == [27, 28, 29, 30, 31]
    assert SK[5] == 'Quick Release' and SK[26] == 'Warrior' and GK[30] == 'Show Stopper'
    assert X.LEVELS == {1: 'Specialist', 2: 'All-Star', 3: 'Elite'}


# ---- read / write

def test_read_returns_filled_slots_in_slot_order():
    v = row(dimw=18, oxwo=1, LFln=19, XBaQ=1, nTld=20, iJzI=2)
    assert X.read(v.get) == [{'code': 18, 'level': 1}, {'code': 19, 'level': 1}, {'code': 20, 'level': 2}]
    assert X.read(row().get) == []


def test_write_fills_from_the_first_slot_and_clears_the_rest():
    v = row(dimw=1, oxwo=3, LFln=2, XBaQ=3, nTld=10, iJzI=3)
    X.write(v.__setitem__, [(22, 2)])
    assert v == row(dimw=22, oxwo=2)


def test_supported_needs_all_six_columns():
    assert X.supported({t: None for t in X.ALL_TAGS})
    assert not X.supported({t: None for t in X.CODE_TAGS})
    assert not X.supported({'JGFa': None})


# ---- normalise (the checks before a write)

def test_normalise_sorts_by_code_and_drops_empty_slots():
    got = X.normalise([{'code': 26, 'level': 1}, {'code': 0, 'level': 0}, {'code': 22, 'level': 2}], 'S', SK)
    assert got == [(22, 2), (26, 1)]


@pytest.mark.parametrize('abilities, kind, msg', [
    ([{'code': 9, 'level': 0}], 'S', 'needs a level'),
    ([{'code': 0, 'level': 2}], 'S', 'empty X-Factor slot'),
    ([{'code': 9, 'level': 4}], 'S', 'needs a level'),
    ([{'code': 9, 'level': 1}, {'code': 9, 'level': 3}], 'S', 'twice'),
    ([{'code': c, 'level': 1} for c in (1, 2, 3, 4)], 'S', 'at most 3'),
    ([{'code': 29, 'level': 3}, {'code': 30, 'level': 3}], 'G', 'at most 1'),
    ([{'code': 27, 'level': 1}], 'S', 'not a known skater ability'),
    ([{'code': 5, 'level': 1}], 'G', 'not a known goalie ability'),
    ([{'code': 11, 'level': 1}], 'S', 'not a known skater ability'),
    ([{'code': 'x', 'level': 1}], 'S', 'whole numbers'),
])
def test_normalise_rejects(abilities, kind, msg):
    with pytest.raises(ValueError, match=msg):
        X.normalise(abilities, kind, SK if kind == 'S' else GK)


def test_label():
    assert X.label(5, 2, SK) == 'Quick Release (All-Star)'


# ---- Model.edit on fake tables

class FakeD:
    def __init__(self, vals, pos): self.vals = vals; self.pos = pos; self.db = bytearray(64)
    def get(self, T, f, r, col): return self.vals.get(col, 0)
    def put(self, T, f, r, col, v): self.vals[col] = v
    def player_get(self, i, tag): return self.pos if tag == 'gkKW' else 0
    def player_put(self, i, tag, v): pass


class FakeT:
    rec0 = 0; rs = 8


def make(kind='S', **vals):
    cols = eaattr.GOALIE if kind == 'G' else eaattr.SKATER
    v = {c: 70 for c in cols.values()}; v['hFLF'] = 80; v.update(row()); v.update(vals)
    m = model.Model.__new__(model.Model)
    m.d = FakeD(v, 6 if kind == 'G' else 1); m.snap = {}; m.edited = set(); m.log = []; m.names = {0: ('Test', 'Player')}
    m.sidx = None; m.sidx_touched = set(); m.sidx_stale = False; m._xf_cols = True
    m.rows = lambda i: (kind, 0)
    m.table = lambda k: (FakeT(), {})
    return m, v


def test_edit_writes_a_skater_set_sorted_with_levels():
    m, v = make('S', dimw=22, oxwo=2, LFln=26, XBaQ=1)
    ch = m.edit(0, {'xf': [{'code': 26, 'level': 1}, {'code': 22, 'level': 2}, {'code': 1, 'level': 3}]})
    assert [(v[c], v[lv]) for c, lv in X.SLOTS] == [(1, 3), (22, 2), (26, 1)]
    assert ch == ['X-Factors Hipster (All-Star), Warrior (Specialist) -> Wheels (Elite), Hipster (All-Star), Warrior (Specialist)']
    assert 0 in m.edited


def test_edit_level_change_only():
    m, v = make('S', dimw=18, oxwo=1, LFln=19, XBaQ=1, nTld=20, iJzI=2)
    m.edit(0, {'xf': [{'code': 18, 'level': 3}, {'code': 19, 'level': 1}, {'code': 20, 'level': 2}]})
    assert (v['dimw'], v['oxwo']) == (18, 3) and (v['LFln'], v['XBaQ']) == (19, 1)


def test_edit_clearing_all_abilities():
    m, v = make('S', dimw=1, oxwo=3)
    m.edit(0, {'xf': []})
    assert all(v[t] == 0 for t in X.ALL_TAGS)


def test_edit_same_set_keeps_the_stored_order():
    # McDavid after an in-game edit: the game itself stored his set unsorted (docs/xfactors-nhl27.md)
    m, v = make('S', dimw=10, oxwo=3, LFln=2, XBaQ=3, nTld=1, iJzI=3)
    assert m.edit(0, {'xf': [{'code': 1, 'level': 3}, {'code': 2, 'level': 3}, {'code': 10, 'level': 3}]}) == []
    assert (v['dimw'], v['LFln'], v['nTld']) == (10, 2, 1)


def test_goalie_edit_uses_the_first_slot_only():
    m, v = make('G', dimw=27, oxwo=2)
    m.edit(0, {'xf': [{'code': 30, 'level': 3}]})
    assert (v['dimw'], v['oxwo']) == (30, 3) and v['LFln'] == v['nTld'] == 0


def test_refused_edit_changes_nothing():
    m, v = make('S', dimw=5, oxwo=2, hFLF=80)
    before = dict(v)
    with pytest.raises(ValueError, match='twice'):
        m.edit(0, {'ovr': 90, 'xf': [{'code': 9, 'level': 1}, {'code': 9, 'level': 2}]})
    assert v == before


def test_edit_refused_without_xf_columns():
    m, v = make('S'); m._xf_cols = False
    with pytest.raises(ValueError, match='no NHL 27 X-Factor columns'):
        m.edit(0, {'xf': [{'code': 9, 'level': 1}]})
    assert m.xf_read('S', 0) == []


def test_old_gold_silver_payload_is_refused():
    m, v = make('S')
    with pytest.raises(ValueError, match='list of'):
        m.edit(0, {'xf': {'gold': 5, 'silver': []}})
