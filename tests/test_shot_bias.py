"""Skater shot bias: the editor, CSV, roster patch and My ratings read and write it, and it never moves the overall.
The tests that need a save use a temporary copy of the test slot (NHL27_TEST_SAVE)."""
import csv
import io
import shutil

import pytest

import model
import ops
from ops import myratings


@pytest.fixture
def m(real_save, tmp_path, monkeypatch):
    monkeypatch.setattr(model, 'SAVES', str(tmp_path))
    monkeypatch.setattr(myratings, 'PATH', str(tmp_path / 'my_ratings.json'))
    for name in ('A', 'B'):
        shutil.copytree(real_save, str(tmp_path / name))
    return model.Model('A')


def _first(m, kind):
    return next(i for i in range(m.d.P.rec_cnt) if m.rows(i)[0] == kind and m.names[i][1])


def _other(value):
    return 3 if value != 3 else 5


def test_edit_writes_shot_bias_and_leaves_overall_and_ratings_alone(m):
    i = _first(m, 'S'); before = m.detail(i); new = _other(before['shotBias'])
    changes = m.edit(i, {'shotBias': new})
    after = m.detail(i)
    assert after['shotBias'] == new and changes == ['shot bias %d->%d' % (before['shotBias'], new)]
    assert after['ovr'] == before['ovr'] and after['attrs'] == before['attrs'] and after['xf'] == before['xf']


@pytest.mark.parametrize('bad', [-1, 15, 16])
def test_shot_bias_out_of_range_is_refused_and_nothing_is_written(m, bad):
    i = _first(m, 'S'); before = m.detail(i)
    with pytest.raises(ValueError, match='shot bias'):
        m.edit(i, {'shotBias': bad, 'ovr': 77})
    assert m.detail(i)['shotBias'] == before['shotBias'] and m.detail(i)['ovr'] == before['ovr']


def test_goalies_have_no_shot_bias(m):
    i = _first(m, 'G')
    assert 'shotBias' not in m.detail(i)
    with pytest.raises(ValueError, match='goalies'):
        m.edit(i, {'shotBias': 5})


def _rows(text):
    rd = csv.DictReader(io.StringIO(text))
    return rd.fieldnames, list(rd)


def _csv(fields, rows):
    out = io.StringIO(); w = csv.DictWriter(out, fieldnames=fields, extrasaction='ignore'); w.writeheader(); w.writerows(rows)
    return out.getvalue()


def test_csv_exports_and_imports_shot_bias(m):
    i = _first(m, 'S'); g = _first(m, 'G'); old = m.detail(i)['shotBias']; new = _other(old)
    fields, rows = _rows(ops.export_csv(m))
    by = {int(r['id']): r for r in rows}
    assert by[i]['shotBias'] == str(old) and by[g]['shotBias'] == ''
    by[i]['shotBias'] = str(new)
    res = ops.import_csv(m, _csv(fields, [by[i], by[g]]), True)
    assert res['errors'] == [] and res['changes'] == [{'id': i, 'name': ' '.join(m.names[i]), 'changes': {'shotBias': new}}]
    assert m.detail(i)['shotBias'] == new


def test_csv_from_before_shot_bias_still_imports(m):
    i = _first(m, 'S'); old = m.detail(i)['shotBias']
    fields, rows = _rows(ops.export_csv(m))
    row = next(r for r in rows if int(r['id']) == i)
    res = ops.import_csv(m, _csv([f for f in fields if f != 'shotBias'], [row]), True)
    assert res['errors'] == [] and res['players'] == 0 and m.detail(i)['shotBias'] == old


def test_a_patch_carries_shot_bias(m):
    i = _first(m, 'S'); new = _other(m.detail(i)['shotBias'])
    m.journal.begin('edit', 'edit'); m.edit(i, {'shotBias': new}); m.journal.commit(label='bias', players=[i])
    patch = ops.export_patch(m)
    assert [r['changes'] for r in patch['players']] == [{'shotBias': new}]
    other = model.Model('B')
    res = ops.apply_patch(other, patch)
    assert res['skipped'] == [] and other.detail(i)['shotBias'] == new


def test_my_ratings_remembers_and_puts_back_shot_bias(m):
    i = _first(m, 'S'); old = m.detail(i)['shotBias']
    e = myratings.remember(m, i)
    assert e['shotBias'] == old
    m.edit(i, {'shotBias': _other(old)})
    assert myratings.status(m, i)['diff'] == ['shot bias %d → %d' % (_other(old), old)]
    res = myratings.apply(m, [myratings.status(m, i)['key']])
    assert res['failed'] == [] and m.detail(i)['shotBias'] == old


def test_an_entry_remembered_before_shot_bias_does_not_differ(m):
    i = _first(m, 'S')
    e = myratings.card(m, i); del e['shotBias']
    myratings._write({myratings.key(e['name'], e['born']): e})
    assert myratings.status(m, i)['same']
