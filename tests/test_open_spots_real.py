"""Anaheim's open line spots on a real save (copy of the test slot; skipped without NHL27_TEST_SAVE).

EA's NHL 27 roster leaves the Ducks' line 2 centre set held by nobody and dresses 19; the game fills the set during a
match. Repair line spots before 2026.12.6 gave the set to a player and dressed him, and games with the Ducks crashed
at the fourth-line faceoff. The editor now leaves the set alone, says why on the team page, and Save empties it again
in rosters an earlier version filled (lineup.OPEN_SPOTS)."""
import os
import shutil

import pytest

import lineup
import model
import ops


@pytest.fixture
def slot(real_save, tmp_path):
    """The copy under a RosterCustom name: a save keeps the slot name inside the files."""
    dest = tmp_path / 'saves' / 'RosterCustom1'
    shutil.copytree(real_save, dest)
    return str(dest)


def _open(real_save, tmp_path, monkeypatch):
    monkeypatch.setattr(model, 'SAVES', os.path.dirname(real_save))
    monkeypatch.setattr(model, 'BACKUPS', str(tmp_path / 'backups'))
    monkeypatch.setattr(model, 'PORT_DIR', '')
    monkeypatch.setattr(model, 'WRITABLE', [os.path.basename(real_save)])
    return model.Model(os.path.basename(real_save))


def _dressed(m):
    tm = lineup.Team(m, 0)
    return sum(1 for r in tm.rows() if tm.g(r, tm.on))


def _shipped_shape(m):
    """The test slot as EA ships Anaheim: the open spots held by nobody (undo an old repair if the slot has one)."""
    lineup.empty_open_spots(m)
    assert lineup.filled_open_spots(m) == []


def test_real_save_the_ducks_page_says_why_their_lines_cant_be_set(slot, tmp_path, monkeypatch):
    real_save = slot
    m = _open(real_save, tmp_path, monkeypatch); _shipped_shape(m)
    t = m.team('ANA')
    assert t['spots_open'] is True and t['lines_readable'] is False
    assert t['issues'] == [model.SPOTS_OPEN]                       # no "17 skaters dressed": that is EA's shape
    pv = ops.spots_repair_preview(m, 1)
    assert pv['can_apply'] is False and 'the game fills them during a match' in pv['reason']


def test_real_save_save_empties_spots_an_old_repair_filled(slot, tmp_path, monkeypatch):
    real_save = slot
    m = _open(real_save, tmp_path, monkeypatch); _shipped_shape(m)
    dressed = _dressed(m)
    tm = lineup.Team(m, 0)
    free = next(r for r in tm.rows() if not tm.g(r, tm.on))     # a scratched Duck, as Hamblin was
    for b in lineup.OPEN_SPOTS[0]: tm.p(free, b, 1)
    tm.p(free, tm.on, 1)
    m.r.save(real_save, slot=os.path.basename(real_save), title=None, update_table_crcs=True, update_crc_value=True)

    m = _open(real_save, tmp_path, monkeypatch)                               # what an earlier version left on disk
    assert m.open_filled == [m.club_name(1) or 'Anaheim']
    assert m.team('ANA')['lines_readable'] is True                # it looks fine to the editor, and crashes the game
    out = m.save(os.path.basename(real_save))
    assert out['open_spots'] == [m.club_name(1) or 'Anaheim']
    assert out['crc_bad'] == [] and m.open_filled == []

    m = _open(real_save, tmp_path, monkeypatch)
    assert m.open_filled == [] and lineup.filled_open_spots(m) == []
    assert _dressed(m) == dressed and m.team('ANA')['spots_open'] is True
