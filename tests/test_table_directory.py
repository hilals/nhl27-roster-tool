"""The table count comes from the TDB header (u32 at 0x10), not a fixed 52.

Older saves hold 52 tables, NHL 27 saves 59, and NHL 27 stores the directory
in a different order from save to save. These tests build small synthetic DBs
with any table count and order and check loading and the CRC rewrite.
"""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tool'))

import edb  # noqa: E402
import nhlsave  # noqa: E402
import verify_crc  # noqa: E402


def make_db(tags):
    """A TDB with one 4-byte record field 'vAlu' per table, two records each.
    Tables are laid out in `tags` order; record r of table k holds k * 10 + r."""
    n = len(tags)
    base = edb.DIR0 + 8 * n
    sizes = [40 + 16 + 2 * 4 + 4 for _ in tags]
    blob = bytearray(base + 4 + sum(sizes))   # + 4: the directory CRC sits at base
    struct.pack_into('<I', blob, 0x10, n)
    o = 4
    for k, tag in enumerate(tags):
        t = base + o
        struct.pack_into('<4sI', blob, edb.DIR0 + 8 * k, tag.encode(), o)
        struct.pack_into('<I', blob, t + 8, 4)          # record size
        struct.pack_into('<HH', blob, t + 20, 2, 2)     # cap, rec_cnt
        struct.pack_into('<I', blob, t + 28, 1)         # one field
        struct.pack_into('<II4sI', blob, t + 40, 3, 0, b'vAlu', 32)
        for r in range(2):
            struct.pack_into('<I', blob, t + 56 + 4 * r, k * 10 + r)
        o += sizes[k]
    return blob


def value(T, r):
    return edb.val(T, r, T.fields[0])


class TableDirectoryTest(unittest.TestCase):
    def test_count_and_base_follow_the_header(self):
        for n in (3, 52, 59):
            db = make_db(['T%03d' % i for i in range(n)])
            self.assertEqual(edb.table_count(db), n)
            self.assertEqual(edb.table_base(db), 0x18 + 8 * n)
            self.assertEqual(len(edb.load_by_tag(bytes(db))), n)

    def test_52_table_base_is_unchanged(self):
        db = make_db(['T%03d' % i for i in range(52)])
        self.assertEqual(edb.table_base(db), 0x1b8)

    def test_lookup_by_tag_ignores_directory_order(self):
        tags = ['T%03d' % i for i in range(59)]
        a = edb.load_by_tag(bytes(make_db(tags)))
        b = edb.load_by_tag(bytes(make_db(list(reversed(tags)))))
        # same tag, different physical position, its own data either way
        self.assertNotEqual(a['T000'].t, b['T000'].t)
        self.assertEqual(value(a['T000'], 1), 1)
        self.assertEqual(value(b['T000'], 1), 58 * 10 + 1)
        self.assertEqual([T.idx for T in edb.load_all(bytes(make_db(tags)))], list(range(59)))

    def test_crc_rewrite_covers_every_table(self):
        for n in (52, 59):
            db = make_db(['T%03d' % i for i in range(n)][::-1])
            self.assertIn('dir', verify_crc.check(bytes(db)))
            nhlsave.update_tdb_crcs(db)
            self.assertEqual(verify_crc.check(bytes(db)), [], n)

    def test_crc_rewrite_skips_unchanged_tables(self):
        db = make_db(['T%03d' % i for i in range(59)])
        nhlsave.update_tdb_crcs(db)
        ref = bytes(db)
        T = edb.load_by_tag(ref)['T030']
        struct.pack_into('<I', db, T.rec0, 999)
        nhlsave.update_tdb_crcs(db, ref)
        self.assertEqual(verify_crc.check(bytes(db)), [])
        U = edb.load_by_tag(ref)['T031']
        self.assertEqual(db[U.t:U.end + 4], ref[U.t:U.end + 4])


if __name__ == '__main__':
    unittest.main()
