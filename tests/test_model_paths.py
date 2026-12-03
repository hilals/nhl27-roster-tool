"""Tests for path resolution and writable-slot logic in tool/gui/model.py.

Everything runs against dummy RosterCustomN/DATA trees under tmp_path; the
real config.json and the real save folders are never read or written. Every
test must give the same result on a machine with no game installed.
plan item 01.
"""
import json
import os

import pytest

import model

_MISSING = object()

MODEL_GLOBALS = ("SAVES", "BACKUPS", "PORT_DIR", "WRITABLE", "PROTECTED", "PATH_INFO", "CONFIG", "GAME_DIR",
                 "MAIN_SLOT", "BACKUP_KEEP", "DEFAULT_BACKUP_KEEP")


@pytest.fixture
def model_state():
    """Save and restore every module global these tests may clobber."""
    saved = {name: getattr(model, name, _MISSING) for name in MODEL_GLOBALS}
    yield
    for name, value in saved.items():
        if value is _MISSING:
            # model.py only creates GAME_DIR once a save folder is found, so on a machine
            # without the game (CI) it may never have been set, even by the test
            if hasattr(model, name):
                delattr(model, name)
        else:
            setattr(model, name, value)


@pytest.fixture
def slot_tree(tmp_path):
    """<game>/user/home/1000/savedata/PPSA34063 with dummy slots inside (the emulator layout find_saves also accepts)."""
    saves = tmp_path / "game" / "user" / "home" / "1000" / "savedata" / "PPSA34063"
    for n in ("RosterCustom3", "RosterCustom4", "RosterCustom5", "RosterCustom6", "RosterCustom7"):
        slot = saves / n
        slot.mkdir(parents=True)
        (slot / "DATA").write_bytes(b"")
    return {
        "game": tmp_path / "game",
        "user": tmp_path / "game" / "user",
        "savedata": saves.parent,
        "saves": saves,
        "names": sorted(os.listdir(saves)),
    }


def test_find_saves_from_game_folder(model_state, slot_tree):
    assert os.path.abspath(model.find_saves(str(slot_tree["game"]))) == os.path.abspath(str(slot_tree["saves"]))


def test_find_saves_from_user_folder(model_state, slot_tree):
    assert os.path.abspath(model.find_saves(str(slot_tree["user"]))) == os.path.abspath(str(slot_tree["saves"]))


def test_find_saves_from_savedata_folder(model_state, slot_tree):
    assert os.path.abspath(model.find_saves(str(slot_tree["savedata"]))) == os.path.abspath(str(slot_tree["saves"]))


def test_find_saves_from_title_id_folder(model_state, slot_tree):
    assert os.path.abspath(model.find_saves(str(slot_tree["saves"]))) == os.path.abspath(str(slot_tree["saves"]))


def test_find_saves_ignores_roster_backups(model_state, tmp_path):
    # The only slots live under a RosterBackups folder (our own backup copies),
    # so the tree must not be mistaken for the game's save folder.
    pick = tmp_path / "pick"
    slot = pick / "RosterBackups" / "RosterCustom4"
    slot.mkdir(parents=True)
    (slot / "DATA").write_bytes(b"")
    assert model.find_saves(str(pick)) is None


def test_find_saves_rejects_bad_paths(model_state, tmp_path):
    assert model.find_saves(str(tmp_path / "does-not-exist")) is None
    assert model.find_saves("") is None
    assert model.find_saves(None) is None


def test_game_of_extracts_game_folder(model_state, slot_tree):
    assert model._game_of(str(slot_tree["saves"])) == os.path.abspath(str(slot_tree["game"]))


def test_game_of_falls_back_to_default(model_state, tmp_path):
    # A path without the user/home/<id>/savedata shape returns the module default.
    assert model._game_of(str(tmp_path / "somewhere-else")) == model.GAME


def test_configure_invalid_path_returns_not_ok(model_state, tmp_path):
    model.CONFIG = str(tmp_path / "no-config.json")  # absent file: behaves like an empty config
    info = model.configure(str(tmp_path / "definitely-missing"))
    assert info["ok"] is False
    assert model.SAVES == ""
    assert model.WRITABLE == []


def test_writable_defaults_to_every_slot_with_the_main_one_labelled(model_state, tmp_path):
    """Without a config every roster is offered in Save to (the user had only Custom Roster 2); the main roster keeps its
    label, and saving into it still asks twice (server, issue #30; test_backups)."""
    saves = tmp_path / "Faceoff" / "_SaveData" / model.TITLE_ID
    for n in ("RosterCustom0", "RosterCustom1", "RosterCustom2"):
        (saves / n).mkdir(parents=True); (saves / n / "DATA").write_bytes(b"")
    model.CONFIG = str(tmp_path / "no-config.json")  # absent file: no remembered folder, no writable list
    info = model.configure(str(tmp_path / "Faceoff"))
    assert info["ok"] is True
    assert model.WRITABLE == ["RosterCustom0", "RosterCustom1", "RosterCustom2"]
    assert model.PROTECTED == {"RosterCustom0": "your main roster"}
    assert info["writable"] == model.WRITABLE


def test_writable_all_slots_when_saves_in_config(model_state, tmp_path, slot_tree):
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"saves": str(slot_tree["saves"])}), encoding="utf8")
    model.CONFIG = str(cfg)
    info = model.configure(str(slot_tree["saves"]))
    assert info["ok"] is True
    # a folder was picked in the editor: every existing slot may be written (a backup is made first)
    assert model.WRITABLE == slot_tree["names"]
    assert model.PROTECTED == {}


def test_writable_list_restricts_to_existing_slots(model_state, tmp_path, slot_tree):
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"writable": ["RosterCustom5", "RosterCustom99"]}), encoding="utf8")
    model.CONFIG = str(cfg)
    info = model.configure(str(slot_tree["saves"]))
    assert info["ok"] is True
    # RosterCustom99 does not exist in this tree, so only the listed existing slot is writable
    assert model.WRITABLE == ["RosterCustom5"]
    assert model.PROTECTED == {}
