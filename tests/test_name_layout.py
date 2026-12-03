"""Player names are found through the ubPc field list, not fixed byte offsets.

NHL 27 stores the first / last name strings (HdeP / QbMR) at bytes 47 / 72 of
a player record; the older layout (and the synthetic test DB) at bytes 51 / 76.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tool'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import rostermod  # noqa: E402
from synthetic_db import make_synthetic_db  # noqa: E402


def fields(first_bit, last_bit):
    return {'HdeP': ('HdeP', 0, first_bit, 200), 'QbMR': ('QbMR', 0, last_bit, 200)}


class NameLayoutTest(unittest.TestCase):
    def test_older_and_nhl27_offsets(self):
        self.assertEqual(rostermod.name_layout(fields(408, 608)), (51, 76, 25))   # older layout
        self.assertEqual(rostermod.name_layout(fields(376, 576)), (47, 72, 25))   # NHL 27

    def test_rejects_a_non_string_field(self):
        pf = fields(376, 576); pf['HdeP'] = ('HdeP', 3, 376, 200)
        with self.assertRaises(AssertionError):
            rostermod.name_layout(pf)

    def test_set_names_round_trip(self):
        d = rostermod.DB(make_synthetic_db())
        self.assertEqual((d.FIRST, d.LAST, d.NAME_LEN), (51, 76, 25))
        d.set_names(3, 'Wayne', 'Tester')
        self.assertEqual((d.first(3), d.last(3)), ('Wayne', 'Tester'))
        self.assertEqual(d.player_get(3, 'TBmW'), 1)   # a renamed player loses the recorded-name id


if __name__ == '__main__':
    unittest.main()
