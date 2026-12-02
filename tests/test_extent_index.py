"""Saving a slot the game itself saved must not corrupt its INDEX (bug: 'Bad Request' on Save).

The game writes an INDEX that is not the fixed 320 bytes: each entry lists extents, and the DB chunk is
split in two around the metadata chunks. nhlsave.reindex only knew the 320-byte layout, so it left most
entries stale and the written slot could not be read back. All data here is synthetic.
"""
import os
import struct

import nhlsave

HDR = b"\x00" * 8


def _entry(name, extents):
    """One INDEX entry: 32-byte name, extent count, total size, then (start, end, 0, 0) per extent."""
    total = sum(e - s for s, e in extents)
    out = name.ljust(32, b"\0") + struct.pack("<QQ", len(extents), total)
    for s, e in extents:
        out += struct.pack("<4Q", s, e, 0, 0)
    return out


def _chunk(payload, hdr=HDR):
    return struct.pack("<Q", len(payload)) + hdr + payload


def _game_saved_slot(db_bytes):
    """DATA + INDEX laid out like a game-saved slot: info | DB part 1 | loadVer | metadata | DB part 2."""
    info = _chunk(b"i" * 20)
    ver = _chunk(b"v" * 72)
    meta = _chunk(b'{\n"Fil' + b"m" * 230)
    db_chunk = _chunk(nhlsave.lz4_pack(db_bytes), hdr=b"\x00\x01\x02\x03\x04\x05\x06\x07")
    cut = len(db_chunk) // 2
    data = info + db_chunk[:cut] + ver + meta + db_chunk[cut:]
    a = len(info)
    b = a + cut
    c = b + len(ver)
    d = c + len(meta)
    index = (_entry(b"__SaveLoadFileInfo", [(0, a)])
             + _entry(b"__SaveLoadMetaData", [(c, d)])
             + _entry(b"__SaveloadVer", [(b, c)])
             + _entry(b"RosterCustom5", [(a, b), (d, len(data))]))
    assert len(index) == 352     # the size seen on the real game-saved slot
    return data, index


def _write_slot(folder, data, index, name=b"RosterCustom5"):
    os.makedirs(folder, exist_ok=True)
    for fn, blob in (("DATA", data), ("INDEX", index), ("NAME", name)):
        with open(os.path.join(folder, fn), "wb") as f:
            f.write(blob)


def test_game_saved_slot_reads_back_after_rewrite(tmp_path):
    db = bytes(range(256)) * 300
    data, index = _game_saved_slot(db)
    slot = tmp_path / "RosterCustom5"
    _write_slot(slot, data, index)

    r = nhlsave.Roster(str(slot))
    assert bytes(r.db) == db
    r.db[10] ^= 0xFF                                    # an edit, as the GUI would make

    new_chunks = [list(c) for c in r.chunks]
    new_chunks[r.di] = [new_chunks[r.di][0], nhlsave.lz4_pack(bytes(r.db))]
    new_data = nhlsave.write_chunks(new_chunks)
    new_index = nhlsave.reindex(r.index, r._old_chunks, new_chunks)

    out = tmp_path / "out" / "RosterCustom5"
    _write_slot(out, new_data, new_index)
    back = nhlsave.Roster(str(out))                     # StopIteration here was the 'Bad Request'
    assert bytes(back.db) == bytes(r.db)
    assert [bytes(c[1]) for c in back.chunks] == [bytes(c[1]) for c in new_chunks]


def test_rebuilt_index_has_one_extent_per_chunk_at_the_written_positions():
    chunks = [[HDR, b"a" * 20], [HDR, b"b" * 40], [HDR, b"c" * 300]]
    index = (_entry(b"one", [(0, 36)]) + _entry(b"two", [(36, 60), (200, 232)]) + _entry(b"three", [(60, 200)]))
    new = nhlsave.rebuild_extent_index(index, chunks)
    assert len(new) == 80 * 3
    pos = 0
    for name, (s, e) in zip((b"one", b"two", b"three"), nhlsave._chunk_spans(chunks)):
        assert new[pos:pos + 32].rstrip(b"\0") == name
        assert struct.unpack_from("<4Q", new, pos + 32) == (1, e - s, s, e)
        pos += 80


def test_fixed_320_index_still_uses_the_old_path():
    """A tool-written 320-byte INDEX keeps its entry order and is rewritten by offset, not rebuilt."""
    old = [[HDR, b"a" * 20], [HDR, b"b" * 40]]
    new = [[HDR, b"a" * 20], [HDR, b"b" * 50]]
    olds = nhlsave._chunk_spans(old)
    pad = _entry(b"pad", [(10**6, 10**6)])
    index = _entry(b"second", [olds[1]]) + _entry(b"first", [olds[0]]) + pad + pad
    assert len(index) == 320
    out = nhlsave.reindex(index, old, new)
    news = nhlsave._chunk_spans(new)
    assert struct.unpack_from("<4Q", out, 32) == (1, news[1][1] - news[1][0], *news[1])
    assert struct.unpack_from("<4Q", out, 80 + 32) == (1, news[0][1] - news[0][0], *news[0])
