"""Pure-helper tests for scripts/dump_leagues.py (no game needed). #6 / plan item 06"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

import dump_leagues as dl


class TestPrintableRuns(unittest.TestCase):
    def test_finds_printable_runs_in_order(self):
        rec = b"\x00\x01Ana\x00huck\x00\x00\x00BCD rest\x00"
        self.assertEqual(dl.printable_runs(rec), ["Ana", "huck", "BCD rest"])

    def test_short_runs_and_control_bytes_are_dropped(self):
        rec = b"ab\x00\x01\x02 c\x00\xff\x80defg"
        self.assertEqual(dl.printable_runs(rec), ["defg"])

    def test_empty(self):
        self.assertEqual(dl.printable_runs(b""), [])
        self.assertEqual(dl.printable_runs(b"\x00\x01\x02"), [])


class TestClassify(unittest.TestCase):
    def test_baseline_boundaries(self):
        # NHL 27 bands (issue 19): the old "misc" entries are real leagues now
        self.assertEqual(dl.classify(1), "NHL")
        self.assertEqual(dl.classify(32), "NHL")
        self.assertEqual(dl.classify(37), "AHL")
        self.assertEqual(dl.classify(68), "AHL")
        self.assertEqual(dl.classify(69), "ECHL")
        self.assertEqual(dl.classify(98), "ECHL")
        self.assertEqual(dl.classify(99), "OHL")
        self.assertEqual(dl.classify(382), "PWHL")
        self.assertEqual(dl.classify(393), "PWHL")
        self.assertEqual(dl.classify(397), "CHEL")
        self.assertEqual(dl.classify(601), "Circuit")
        self.assertEqual(dl.classify(721), "Circuit")
        self.assertEqual(dl.classify(722), None)   # above the circuits: unknown

    def test_known_gap_between_nhl_and_ahl(self):
        self.assertIsNone(dl.classify(33))
        self.assertIsNone(dl.classify(36))

    def test_custom_ranges(self):
        self.assertEqual(dl.classify(7, ranges=[("x", 5, 9)]), "x")
        self.assertIsNone(dl.classify(4, ranges=[("x", 5, 9)]))

    def test_bands_mirror_the_leagues_registry(self):
        # issue 19: the script's ranges and the registry must not drift apart
        import leagues
        ranges = [(lo, hi) for _name, lo, hi in dl.BASELINE_RANGES]
        reg = [band for key, lg in leagues.LEAGUES.items() if key != 'unknown'
               for band in lg.team_numbers]
        self.assertEqual(sorted(ranges), sorted(reg))


class TestSummarize(unittest.TestCase):
    def test_min_avg_max(self):
        self.assertEqual(dl.summarize([3, 1, 2]), {"min": 1, "max": 3, "avg": 2.0})

    def test_single_value(self):
        self.assertEqual(dl.summarize([5]), {"min": 5, "max": 5, "avg": 5.0})

    def test_empty_is_none(self):
        self.assertIsNone(dl.summarize([]))


class TestPickSampleTeams(unittest.TestCase):
    @staticmethod
    def _entry(index, tnum):
        return {'index': index, 'dXSB': tnum}

    def test_one_per_band_closest_to_middle(self):
        ranges = [("A", 1, 10), ("B", 11, 14)]
        teams = [self._entry(i, i + 1) for i in range(14)]
        picked = dl.pick_sample_teams(teams, ranges=ranges)
        # band A: numbers 1-10, mid 5.5 -> tie 5/6, smaller index wins
        # band B: numbers 11-14, mid 12.5 -> tie 12/13, smaller index wins
        self.assertEqual([t['index'] for t in picked], [4, 11])

    def test_bands_without_teams_are_skipped(self):
        ranges = [("A", 1, 5), ("B", 6, 10)]
        teams = [self._entry(0, 1), self._entry(1, 2), self._entry(2, 3)]
        self.assertEqual([t['index'] for t in dl.pick_sample_teams(teams, ranges=ranges)], [2])

    def test_single_team_band(self):
        self.assertEqual(dl.pick_sample_teams([self._entry(42, 43)],
                                              ranges=[("A", 43, 47)])[0]['index'], 42)

    def test_shell_records_are_never_picked(self):
        # issue 19: buDa = 0 shells carry no team number (dXSB None)
        teams = [self._entry(0, None), self._entry(1, 1), self._entry(2, 999)]
        self.assertEqual([t['index'] for t in dl.pick_sample_teams(teams,
                          ranges=[("A", 1, 32)])], [1])

    def test_default_ranges_deterministic(self):
        teams = [self._entry(i, i + 1) for i in range(700)]
        a = dl.pick_sample_teams(teams)
        b = dl.pick_sample_teams(teams)
        self.assertEqual(a, b)
        self.assertLessEqual(len(a), len(dl.BASELINE_RANGES))
        for t in a:
            self.assertIsNotNone(dl.classify(t['dXSB']))  # every pick sits inside a band


if __name__ == "__main__":
    unittest.main()
