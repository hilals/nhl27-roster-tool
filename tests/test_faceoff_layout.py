"""NHL 27 on PS5: Faceoff keeps saves in <Faceoff>/_SaveData/PPSA34063/RosterCustomN,
and a PS5 save has sce_sys/param.bin instead of param.sfo."""
import os

import pytest

import model
import nhlsave


def _slot(saves, name):
    d = saves / name
    (d / "sce_sys").mkdir(parents=True)
    for f in ("DATA", "INDEX", "NAME"):
        (d / f).write_bytes(b"x")
    (d / "sce_sys" / "param.bin").write_bytes(b"x")
    return d


@pytest.fixture
def faceoff(tmp_path):
    game = tmp_path / "NHL 27"
    fo = game / "Faceoff-v0.40.0"
    saves = fo / "_SaveData" / model.TITLE_ID
    _slot(saves, "RosterCustom0")
    _slot(saves, "RosterCustom1")
    (fo / "_SaveData" / "PPSA00000" / "Profile0").mkdir(parents=True)
    return {"game": game, "faceoff": fo, "saves": saves}


@pytest.mark.parametrize("pick", ["game", "faceoff", "savedata", "saves"])
def test_find_saves_from_any_level(faceoff, pick):
    path = {"game": faceoff["game"], "faceoff": faceoff["faceoff"],
            "savedata": faceoff["faceoff"] / "_SaveData", "saves": faceoff["saves"]}[pick]
    assert os.path.abspath(model.find_saves(str(path))) == os.path.abspath(str(faceoff["saves"]))


def test_backups_live_in_the_faceoff_folder(faceoff):
    assert os.path.abspath(model._game_of(str(faceoff["saves"]))) == os.path.abspath(str(faceoff["faceoff"]))


def test_empty_faceoff_save_folder_is_recognised(tmp_path):
    saves = tmp_path / "Faceoff" / "_SaveData" / model.TITLE_ID
    (saves / "Profile0").mkdir(parents=True)
    assert model.find_saves(str(tmp_path / "Faceoff")) is None
    assert os.path.abspath(model.find_empty_saves(str(tmp_path / "Faceoff"))) == os.path.abspath(str(saves))


def test_main_and_test_slots():
    assert model.MAIN_SLOT == "RosterCustom0"
    assert "RosterCustom0" not in model.LEGACY_WRITABLE and "RosterCustom0" in model.LEGACY_PROTECTED
    assert model.LEGACY_WRITABLE == ["RosterCustom1"]


def _bare_roster(folder, name):
    r = nhlsave.Roster.__new__(nhlsave.Roster)
    r.folder = str(folder); r.name = name
    return r


def test_ps5_copy_into_a_slot_the_game_has_not_created_is_refused_before_writing(faceoff):
    r = _bare_roster(faceoff["saves"] / "RosterCustom1", "RosterCustom1")
    target = faceoff["saves"] / "RosterCustom2"
    with pytest.raises(ValueError, match="does not exist in the game yet"):
        r.save(str(target), slot="RosterCustom2")
    assert not target.exists()


def test_ps5_save_refuses_a_title_change(faceoff):
    r = _bare_roster(faceoff["saves"] / "RosterCustom1", "RosterCustom1")
    with pytest.raises(ValueError, match="title"):
        r.save(title="My roster")


def test_ps5_copy_into_an_existing_slot_keeps_its_own_param_bin(real_save, tmp_path):
    """Copy the test slot into another existing slot: data and INDEX/NAME follow the target slot,
    while sce_sys (the target's in-game name) is left alone. docs/ps5-save-slots.md"""
    import shutil
    import verify_crc
    src_dir = tmp_path / "saves" / "RosterCustom1"
    shutil.copytree(real_save, src_dir)
    target = tmp_path / "saves" / "RosterCustom2"
    shutil.copytree(real_save, target)
    param = target / "sce_sys" / "param.bin"
    param.write_bytes(b"TARGET-OWN-PARAM" * 83)                  # stands in for "Custom Roster 3"
    (target / "NAME").write_bytes(b"RosterCustom2")
    src = nhlsave.Roster(str(src_dir))
    assert src.name == "RosterCustom1"
    src.save(str(target), slot="RosterCustom2")
    assert param.read_bytes() == b"TARGET-OWN-PARAM" * 83
    assert (target / "NAME").read_bytes() == b"RosterCustom2"
    index = (target / "INDEX").read_bytes()
    assert b"RosterCustom2" in index and b"RosterCustom1" not in index
    copy = nhlsave.Roster(str(target))
    assert bytes(copy.db) == bytes(nhlsave.Roster(str(src_dir)).db)
    assert verify_crc.check(bytes(copy.db)) == [] and verify_crc.check_index(str(target))
