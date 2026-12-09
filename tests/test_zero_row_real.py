"""Granlund's Anaheim row (toWX 0; rostermod.DB.zero_rows) on a real save: a copy of the test slot, skipped without
NHL27_TEST_SAVE. The Ducks read as a healthy team, their lines can be set, and Save takes off the copy of his line spots
that Repair line spots made before 2026.12.6 (it crashed games with the Ducks)."""
import os
import shutil

import pytest

import lineup
import model
import ops
import slotmap


@pytest.fixture
def slot(real_save, tmp_path):
    """The copy under a RosterCustom name: a save keeps the slot name inside the files."""
    dest = tmp_path / 'saves' / 'RosterCustom1'
    shutil.copytree(real_save, dest)
    return str(dest)


def _open(path, tmp_path, monkeypatch):
    monkeypatch.setattr(model, 'SAVES', os.path.dirname(path))
    monkeypatch.setattr(model, 'BACKUPS', str(tmp_path / 'backups'))
    monkeypatch.setattr(model, 'PORT_DIR', '')
    monkeypatch.setattr(model, 'WRITABLE', [os.path.basename(path)])
    m = model.Model(os.path.basename(path))
    lineup.undo_zero_row_copies(m)                     # the slot as EA ships Anaheim, if an old repair touched it
    return m


def _zero(m):
    zs = [z for z in m.d.zero_rows() if m.d.get(m.d.E, m.d.ef, z, 'dXSB') == 0]
    assert len(zs) == 1, zs
    return zs[0]


def _dressed(m):
    tm = lineup.Team(m, 0)
    return sum(1 for r in tm.rows() if tm.g(r, tm.on))


def test_real_save_the_ducks_are_a_healthy_team(slot, tmp_path, monkeypatch):
    m = _open(slot, tmp_path, monkeypatch)
    z = _zero(m)
    tm = lineup.Team(m, 0)
    assert z in tm.rows() and tm.g(z, tm.on) == 1 and tm.g(z, 'EfuP') == 1     # Line 2 centre (slotmap)
    t = m.team('ANA')
    assert t['lines_readable'] is True and t['issues'] == []
    assert (t['dressed_skaters'], t['dressed_goalies']) == (18, 2)


def test_real_save_the_ducks_lines_can_be_set(slot, tmp_path, monkeypatch):
    m = _open(slot, tmp_path, monkeypatch)
    st = ops.lines_state(m, 'ANA')
    assert st['real_lines']
    F, D, G = list(st['default']['F']), st['default']['D'], st['default']['G']
    F[4], F[10] = F[10], F[4]                                   # line 2 centre and line 4 centre trade places
    m.journal.begin('lines'); ops.set_lines(m, 'ANA', F, D, G); m.journal.commit()
    assert lineup.check_team(m, 'ANA') == [] and lineup.read_lines(m, 0)['F'] == F
    assert m.team('ANA')['issues'] == []


def test_real_save_save_takes_off_the_copy_an_old_repair_made(slot, tmp_path, monkeypatch):
    m = _open(slot, tmp_path, monkeypatch)
    dressed = _dressed(m)
    z = _zero(m); tm = lineup.Team(m, 0)
    tags = [b for b in tm.flags(z) if b in lineup.ALL_TAGS and b not in slotmap.OTHER_TAGS]
    free = next(r for r in tm.rows() if not tm.g(r, tm.on) and not tm.flags(r))   # a scratched Duck, as Hamblin was
    for b in tags: tm.p(free, b, 1)
    tm.p(free, tm.on, 1); m.d._maps = None
    assert m._spot_copies() == ['Anaheim'] and m.team('ANA')['lines_readable'] is False
    out = m.save(os.path.basename(slot))
    assert out['spot_copies'] == ['Anaheim'] and out['crc_bad'] == [] and m.spot_copies == []
    m2 = model.Model(os.path.basename(slot))
    assert m2.spot_copies == [] and _dressed(m2) == dressed and m2.team('ANA')['issues'] == []
