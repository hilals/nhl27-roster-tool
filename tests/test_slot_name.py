"""Saving must not depend on how the slot's NAME file is padded or how long the slot name is.

A slot saved on another platform or emulator can have a trailing newline, NUL bytes or CRLF in NAME; Save then
failed with 'slot names must keep the same length'. A slot name of another length (RosterCustom10 into
RosterCustom5) failed the same way. All data here is synthetic.
"""
import os
import struct

import pytest

import nhlsave
import verify_crc
from test_extent_index import _chunk, _entry, _write_slot, _game_saved_slot

HDR = b"\x00" * 8


def _sfo(slot):
    """A minimal param.sfo with one SAVEDATA_DIRECTORY entry (what patch_sfo rewrites)."""
    key = b"SAVEDATA_DIRECTORY\0"
    kt = 20 + 16
    dt = kt + len(key)
    head = struct.pack("<4sIIII", b"\0PSF", 0x101, kt, dt, 1)
    ent = struct.pack("<HHIII", 0, 0x204, len(slot) + 1, 32, 0)
    return head + ent + key + slot.encode().ljust(32, b"\0")


def _slot320(folder, name=b"RosterCustom5", entry_name=None):
    """A tool-written slot: four 80-byte INDEX entries, the first names the slot."""
    entry_name = entry_name or name.strip(b"\r\n\0 ")
    db = nhlsave.lz4_pack(bytes(range(256)) * 40)
    chunks = [[HDR, b"i" * 20], [b"\x00\x01\x02\x03\x04\x05\x06\x07", db], [HDR, b"v" * 72], [HDR, b'{\n"Fil' + b"m" * 230]]
    data = nhlsave.write_chunks(chunks)
    spans = nhlsave._chunk_spans(chunks)
    names = (entry_name, b"__SaveLoadFileInfo", b"__SaveloadVer", b"__SaveLoadMetaData")
    index = b"".join(n.ljust(32, b"\0") + struct.pack("<4Q", 1, e - s, s, e) + b"\0" * 16 for n, (s, e) in zip(names, spans))
    assert len(index) == 320
    _write_slot(str(folder), data, index, name)
    os.makedirs(os.path.join(str(folder), "sce_sys"), exist_ok=True)
    open(os.path.join(str(folder), "sce_sys", "param.sfo"), "wb").write(_sfo("RosterCustom5"))
    return str(folder)


@pytest.mark.parametrize("raw", [b"RosterCustom5", b"RosterCustom5\n", b"RosterCustom5\r\n", b"RosterCustom5\0", b"RosterCustom5 \0\0"])
def test_save_ignores_padding_in_the_name_file(tmp_path, raw):
    src = _slot320(tmp_path / "RosterCustom5", name=raw)
    r = nhlsave.Roster(src)
    assert r.name == "RosterCustom5"
    out = str(tmp_path / "out" / "RosterCustom5")
    r.save(out, slot="RosterCustom5", update_table_crcs=False, update_crc_value=False)
    assert open(os.path.join(out, "NAME"), "rb").read() == b"RosterCustom5"      # clean, whatever it was
    assert verify_crc.check_index(out)
    assert nhlsave.Roster(out).name == "RosterCustom5"


def test_save_into_a_slot_with_a_longer_name(tmp_path):
    src = _slot320(tmp_path / "RosterCustom5")
    r = nhlsave.Roster(src)
    out = str(tmp_path / "RosterCustom10")
    r.save(out, slot="RosterCustom10", update_table_crcs=False, update_crc_value=False)                      # used to be: AssertionError, slot names must keep the same length
    idx = open(os.path.join(out, "INDEX"), "rb").read()
    assert len(idx) == 320 and idx[:32] == b"RosterCustom10".ljust(32, b"\0")
    assert idx[80:112].rstrip(b"\0") == b"__SaveLoadFileInfo"                 # the other entries are untouched
    assert open(os.path.join(out, "NAME"), "rb").read() == b"RosterCustom10"
    assert verify_crc.check_index(out) and bytes(nhlsave.Roster(out).db) == bytes(r.db)


def test_save_from_a_longer_name_into_a_shorter_one(tmp_path):
    src = _slot320(tmp_path / "RosterCustom10", name=b"RosterCustom10")
    out = str(tmp_path / "RosterCustom5")
    nhlsave.Roster(src).save(out, slot="RosterCustom5", update_table_crcs=False, update_crc_value=False)
    assert open(os.path.join(out, "INDEX"), "rb").read()[:32] == b"RosterCustom5".ljust(32, b"\0")
    assert open(os.path.join(out, "NAME"), "rb").read() == b"RosterCustom5"


def test_game_saved_extent_index_is_renamed_too(tmp_path):
    data, index = _game_saved_slot(bytes(range(256)) * 300)
    _write_slot(str(tmp_path / "RosterCustom5"), data, index, b"RosterCustom5\n")
    os.makedirs(str(tmp_path / "RosterCustom5" / "sce_sys"))
    open(str(tmp_path / "RosterCustom5" / "sce_sys" / "param.sfo"), "wb").write(_sfo("RosterCustom5"))
    out = str(tmp_path / "RosterCustom12")
    nhlsave.Roster(str(tmp_path / "RosterCustom5")).save(out, slot="RosterCustom12", update_table_crcs=False, update_crc_value=False)
    new = open(os.path.join(out, "INDEX"), "rb").read()
    names = []
    pos = 0
    while pos + 48 <= len(new):
        names.append(new[pos:pos + 32].rstrip(b"\0"))
        pos += 48 + 32 * struct.unpack_from("<Q", new, pos + 32)[0]
    assert b"RosterCustom12" in names and b"RosterCustom5" not in names and b"__SaveLoadMetaData" in names
    assert verify_crc.check_index(out)


def test_a_name_that_does_not_fit_the_index_field_is_refused_clearly():
    with pytest.raises(ValueError, match="too long"):
        nhlsave.rename_in_index(b"\0" * 320, "RosterCustom" + "9" * 30)


def test_name_without_a_slot_name_falls_back_to_the_folder(tmp_path):
    src = _slot320(tmp_path / "RosterCustom7", name=b"\n", entry_name=b"RosterCustom7")
    assert nhlsave.Roster(src).name == "RosterCustom7"
