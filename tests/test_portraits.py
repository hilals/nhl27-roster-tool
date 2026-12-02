"""Tests for model.ensure_portrait_placeholders using a fake in-memory db.

The fake implements exactly the two hooks the function uses:
player_get(i, 'wBIz') and db.P.rec_cnt (see tool/rostermod.py). No save is
opened and no real slot is touched. plan item 01.
"""
import os

import pytest

import model


class FakeDB:
    """Just enough of rostermod.DB for ensure_portrait_placeholders."""

    def __init__(self, ids):
        self.ids = ids
        self.P = type("P", (), {"rec_cnt": len(ids)})()

    def player_get(self, i, tag):
        assert tag == "wBIz"
        return self.ids[i]


@pytest.fixture
def port_dir():
    original = model.PORT_DIR
    yield  # tests set model.PORT_DIR themselves; restore on exit
    model.PORT_DIR = original


def test_only_created_players_get_placeholders(port_dir, tmp_path):
    model.PORT_DIR = str(tmp_path / "portraits")  # does not exist yet: the function creates it
    n = model.ensure_portrait_placeholders(FakeDB([55999, 56000, 60000]))
    assert n == 2
    d = tmp_path / "portraits"
    assert (d / "56000.dds").is_file()
    assert (d / "60000.dds").is_file()
    assert not (d / "55999.dds").exists()
    # placeholders must be EMPTY files: the game then falls back to the grey silhouette
    assert (d / "56000.dds").stat().st_size == 0
    assert (d / "60000.dds").stat().st_size == 0


def test_existing_files_are_not_recreated(port_dir, tmp_path):
    d = tmp_path / "portraits"
    d.mkdir()
    keep = d / "56000.dds"
    keep.write_bytes(b"KEEP")
    model.PORT_DIR = str(d)
    n = model.ensure_portrait_placeholders(FakeDB([56000, 56001]))
    assert n == 1
    assert keep.read_bytes() == b"KEEP"
    assert (d / "56001.dds").is_file()


def test_return_count_and_second_run(port_dir, tmp_path):
    d = tmp_path / "portraits"
    d.mkdir()
    model.PORT_DIR = str(d)
    assert model.ensure_portrait_placeholders(FakeDB([56000, 56001])) == 2
    # a second run finds both files already there and creates nothing
    assert model.ensure_portrait_placeholders(FakeDB([56000, 56001])) == 0


def test_no_created_players_means_zero(port_dir, tmp_path):
    model.PORT_DIR = str(tmp_path / "portraits")
    assert model.ensure_portrait_placeholders(FakeDB([100, 200, 55999])) == 0


def test_empty_port_dir_returns_zero(port_dir, tmp_path):
    model.PORT_DIR = ""
    assert model.ensure_portrait_placeholders(FakeDB([56000])) == 0
