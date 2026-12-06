"""team_names reads kOtt by the buDa field, never by record position (issue #19).

In NHL 27 the record order and buDa disagree past about team 240, so the names
must come by team number: out-of-order and gapped buDa values still name the
right team, buDa = 0 shells are skipped except record 0 (Anaheim), and numbers
without a record are absent (callers show "Team N"). The blob below is the
minimal four-table DB team_names needs - not a loadable save, never passed to
nhlsave.Roster or the game.
"""
import struct

from rostermod import DB, team_names

KOTT_RS = 480


def _build(records):
    """records = [(buDa, name), ...] in table order; name is str or raw bytes.
    The layout mirrors the real records: the name sits at byte 11, NUL-padded,
    and buDa/vfEq (which agree in real saves) at byte 40 - so the first
    printable run of the record is the name, whatever the fields hold, and a
    buDa >= 128 (a high byte) can never shadow it."""
    specs = [
        ('ubPc', 104, 0, [('wBIz', 4, 24), ('HdeP', 51 * 8, 25 * 8, 0), ('QbMR', 76 * 8, 25 * 8, 0)]),
        ('ZBac', 8, 0, [('ykFq', 0, 24), ('vfEq', 24, 24)]),
        ('eGlu', 18, 0, [('dXSB', 0, 8), ('toWX', 8, 8), ('XSWT', 16, 24)]),
        ('kOtt', KOTT_RS, len(records), [('buDa', 320, 16), ('vfEq', 336, 16)]),
    ]
    n = len(specs)
    base = 0x18 + 8 * n                                    # edb.table_base
    sizes = [40 + 16 * len(f) + rec * rs + 4 for _t, rs, rec, f in specs]
    blob = bytearray(base + sum(sizes))
    struct.pack_into('<I', blob, 0x10, n)
    off = 0
    for i, ((tag, rs, rec, fields), size) in enumerate(zip(specs, sizes)):
        a = base + off
        struct.pack_into('<4sI', blob, 0x18 + 8 * i, tag.encode('latin1'), off)
        struct.pack_into('<I', blob, a + 8, rs)
        struct.pack_into('<H', blob, a + 20, rec)         # cap
        struct.pack_into('<H', blob, a + 22, rec)         # rec_cnt
        struct.pack_into('<I', blob, a + 28, len(fields))
        for j, (name, foff, bits, *typ) in enumerate(fields):
            f = a + 40 + 16 * j
            struct.pack_into('<II', blob, f, typ[0] if typ else 3, foff)
            blob[f + 8:f + 12] = name.encode('latin1')
            struct.pack_into('<I', blob, f + 12, bits)
        off += size
    d = DB(bytes(blob))
    K = d.tabs['kOtt']
    for k, (bu, name) in enumerate(records):
        o = K.rec0 + k * K.rs
        struct.pack_into('<II', blob, o + 40, bu, bu)     # buDa and vfEq agree, as in real saves
        raw = name if isinstance(name, bytes) else name.encode('latin1')
        blob[o + 11:o + 35] = raw[:23].ljust(24, b'\0')   # name at byte 11, NUL-terminated
    return DB(bytes(blob))


def test_names_come_by_buda_not_by_position():
    """Out of order in the table: the name must land on buDa + 1, not on the
    record's position (the positional lookup would name 1/2/3 by record)."""
    d = _build([(5, 'Fifth'), (1, 'Anaheim'), (7, 'Seventh')])
    names = team_names(d)
    assert names == {6: 'Fifth', 2: 'Anaheim', 8: 'Seventh'}
    assert 1 not in names and 3 not in names and 5 not in names and 7 not in names


def test_gapped_numbers_are_simply_absent():
    d = _build([(1, 'First'), (50, 'Fiftieth')])
    names = team_names(d)
    assert names == {2: 'First', 51: 'Fiftieth'}
    for missing in (1, 3, 50):
        assert missing not in names


def test_buda_zero_shells_are_skipped_except_record_zero():
    """51 records carry buDa = 0 in NHL 27: record 0 is Anaheim (team 1), the
    rest are unnamed empty shells that must not shadow it."""
    d = _build([(0, 'Anaheim'), (0, ''), (0, ''), (3, 'Third')])
    assert team_names(d) == {1: 'Anaheim', 4: 'Third'}


def test_record_without_a_printable_name_is_absent():
    d = _build([(2, '')])
    assert team_names(d) == {}


def test_accented_names_decode_in_full():
    """The kOtt names are UTF-8 (issue 19 follow-up): accented clubs must come
    out whole, not chopped at the accent byte into fragments ('bec', 'lunda',
    'nchen') as the old ASCII-only run did."""
    d = _build([(128, b'Qu\xc3\xa9bec'), (179, b'F\xc3\xa4rjestads'), (212, b'M\xc3\xbcnchen')])
    assert team_names(d) == {129: 'Québec', 180: 'Färjestads', 213: 'München'}


def test_invalid_leading_bytes_are_trimmed():
    """The two $-prefixed mode shells carry junk bytes before the name; those
    decode to replacement characters, which team_names trims, so the shell
    still reads as '$PACIFIC' instead of garbage (issue 19 follow-up)."""
    d = _build([(882, b'\x93\xfd$PACIFIC')])
    assert team_names(d) == {883: '$PACIFIC'}