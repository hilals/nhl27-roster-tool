"""Tests for scripts/dump_lines_readability.py (issue #51, plan item 51).

Pure helpers with made-up numbers, plus the in-memory round-trip helper tested
on the deterministic synthetic fixture (tests/synthetic_db.py) - no game and no
save files needed, so this file passes on CI like test_synthetic_db.py does.
The POS constant is pinned against the source line in tool/gui/model.py by
reading the file (importing model.py would run its game-folder auto-detect,
which is exactly what the spike must not need).
"""
import ast
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
for _p in ("scripts", os.path.join("tool", "gui"), "tool"):
    sys.path.insert(0, os.path.join(REPO_ROOT, _p))
sys.path.insert(0, HERE)

import slotmap  # noqa: E402
import dump_lines_readability as dlr  # noqa: E402
from rostermod import DB  # noqa: E402
from synthetic_db import DRESSED_TAG, make_synthetic_db  # noqa: E402


def fresh():
    """A fresh synthetic DB (see tests/test_synthetic_db.py: DB caches _maps and
    the round-trip mutates the blob, so nothing may be shared between tests)."""
    d = DB(make_synthetic_db())
    return d, dlr.StubModel(d)


def eglu_bytes(d):
    return bytes(d.db[d.E.rec0:d.E.end])


class TestPosConstant(unittest.TestCase):
    def test_pos_copied_from_model(self):
        """The spike's POS copy must match tool/gui/model.py exactly (Hilal: a
        plain constant comparison; the file is read, not imported, because
        importing model.py auto-detects the game folder)."""
        with open(os.path.join(REPO_ROOT, 'tool', 'gui', 'model.py'), encoding='utf8') as f:
            src = f.read()
        for line in src.splitlines():
            line = line.strip()
            if line.startswith('POS = '):
                model_pos = ast.literal_eval(line[len('POS = '):])
                break
        else:
            self.fail('no "POS = {...}" line in tool/gui/model.py')
        self.assertEqual(dlr.POS, model_pos)

    def test_pos_covers_all_six_codes(self):
        self.assertEqual(set(dlr.POS), {1, 2, 3, 4, 5, 6})
        self.assertEqual(set(dlr.POS.values()), {'C', 'LW', 'RW', 'LD', 'RD', 'G'})


class TestExpectPos(unittest.TestCase):
    def test_even_strength_slot_expectations(self):
        # slotmap slot order: L1LW, L1C, L1RW, ... / P1LD, P1RD, ...
        self.assertEqual([dlr.expect_pos(t) for t in dlr.lineup.F_TAGS[:6]],
                         ['LW', 'C', 'RW', 'LW', 'C', 'RW'])
        self.assertEqual([dlr.expect_pos(t) for t in dlr.lineup.D_TAGS],
                         ['LD', 'RD', 'LD', 'RD', 'LD', 'RD'])
        self.assertEqual([dlr.expect_pos(t) for t in slotmap.G_TAGS], ['G', 'G'])

    def test_special_team_slots_have_no_expectation(self):
        for _key, _label, _names, tags in slotmap.MODES:
            if _key in ('EVF', 'EVD'):
                continue
            for t in tags:
                self.assertNotIn(t, dlr.EXPECT_POS)


class TestHolderBucket(unittest.TestCase):
    def test_buckets_follow_the_registry(self):
        self.assertEqual(dlr.holder_bucket(0), 'free agent')
        self.assertEqual(dlr.holder_bucket(5), 'nhl')
        self.assertEqual(dlr.holder_bucket(40), 'ahl')
        self.assertEqual(dlr.holder_bucket(100), 'ohl')
        self.assertEqual(dlr.holder_bucket(280), 'classic')
        self.assertEqual(dlr.holder_bucket(320), 'national')
        self.assertEqual(dlr.holder_bucket(382), 'pwhl')   # issue 19: PWHL is a league now
        self.assertEqual(dlr.holder_bucket(397), 'chel')
        self.assertEqual(dlr.holder_bucket(650), 'circuit')

    def test_gaps_and_out_of_range_land_in_unknown(self):
        for n in (33, 269, 316, 426, 500, 512, 577, 600, -3):
            self.assertEqual(dlr.holder_bucket(n), 'unknown', n)


class TestClassifyRowHolder(unittest.TestCase):
    def setUp(self):
        # players 0,1,2 on team 5 (the "own" team), player 3 on team 7
        self.team_of = {0: 5, 1: 5, 2: 5, 3: 7}
        self.wbi2players = {101: [0], 102: [1], 103: [2], 201: [3]}
        self.zby_key = {
            11: [101],          # one own player
            12: [201],          # one other-team player
            13: [101, 201],     # two distinct occupants (key used twice)
            14: [101, 102],     # two own players via two ZBac records
            15: [999],          # wBIz that matches no player
            16: [],             # empty ZBac key value list
        }

    def test_none_when_key_unknown_or_zero(self):
        for key in (0, 99, 15, 16):
            kind, _ = dlr.classify_row_holder(key, self.zby_key,
                                              self.wbi2players, self.team_of, 5)
            self.assertEqual(kind, 'none')

    def test_own_and_other(self):
        got = dlr.classify_row_holder(11, self.zby_key, self.wbi2players, self.team_of, 5)
        self.assertEqual(got, ('own', 0))
        self.assertEqual(dlr.classify_row_holder(12, self.zby_key,
                                                 self.wbi2players, self.team_of, 5),
                         ('other', 3))
        # the same row is 'own' for team 7's... no: player 0 sits on team 5,
        # so for team 7 that occupant is 'other'
        self.assertEqual(dlr.classify_row_holder(11, self.zby_key,
                                                 self.wbi2players, self.team_of, 7),
                         ('other', 0))

    def test_multi_when_two_distinct_players_resolve(self):
        self.assertEqual(dlr.classify_row_holder(13, self.zby_key,
                                                 self.wbi2players, self.team_of, 5),
                         ('multi', [0, 3]))
        self.assertEqual(dlr.classify_row_holder(14, self.zby_key,
                                                 self.wbi2players, self.team_of, 5),
                         ('multi', [0, 1]))


class TestClassifyUnreadable(unittest.TestCase):
    VISIBLE = 'XvAa'   # an EVF tag
    VISIBLE2 = 'rNpo'  # an EVD tag
    HIDDEN = slotmap.OTHER_TAGS[0]

    def test_empty_shell_is_just_no_rows(self):
        self.assertEqual(dlr.classify_unreadable(0, {self.VISIBLE: 0}), ['no roster rows'])

    def test_unheld_visible_columns(self):
        self.assertEqual(
            dlr.classify_unreadable(20, {self.VISIBLE: 0, self.VISIBLE2: 0}),
            ['2 visible column(s) held by nobody'])

    def test_doubled_visible_and_hidden(self):
        got = dlr.classify_unreadable(20, {self.VISIBLE: 2, self.HIDDEN: 2})
        self.assertEqual(got, ['2 column(s) held by 2+ rows (visible or hidden)'])

    def test_unheld_hidden_column_is_tolerated(self):
        self.assertEqual(
            dlr.classify_unreadable(20, {self.HIDDEN: 0}),
            ['unreadable: no bad column found (unexpected)'])

    def test_cross_held_line_slots(self):
        self.assertEqual(
            dlr.classify_unreadable(20, {}, slot_none=3),
            ['3 EVF/EVD/G slot(s) held by another team or nobody'])

    def test_causes_combine(self):
        got = dlr.classify_unreadable(20, {self.VISIBLE: 0, self.HIDDEN: 2}, slot_none=1)
        self.assertEqual(got, ['1 visible column(s) held by nobody',
                               '1 column(s) held by 2+ rows (visible or hidden)',
                               '1 EVF/EVD/G slot(s) held by another team or nobody'])


class TestRoundTrip(unittest.TestCase):
    """The write-path dry run on the synthetic fixture (game-free): the same
    fixture test_synthetic_db.py round-trips through lineup.set_all."""

    def test_same_lines_round_trip_byte_identical(self):
        d, m = fresh()
        lines = dlr.lineup.read_lines(m, 0)
        self.assertIsNotNone(lines)
        before = eglu_bytes(d)
        st, det = dlr.round_trip(m, d, 0, lines)
        self.assertEqual((st, det), ('identical', None))
        self.assertEqual(eglu_bytes(d), before)

    def test_both_teams_round_trip_byte_identical(self):
        """Both fixture teams have every special-team / hidden column held by
        the 20 line-slot rows, so even the stub (whose summary() raises) never
        falls into the fallback and the byte-exact round trip holds for team0
        0 and 1. This would have caught the #51 harness bug, where the dry-run
        DB was built over immutable bytes and set_all's first put raised
        TypeError, reporting every team as 'raised'."""
        for t0 in (0, 1):
            with self.subTest(team0=t0):
                d, m = fresh()
                lines = dlr.lineup.read_lines(m, t0)
                self.assertIsNotNone(lines)
                st, det = dlr.round_trip(m, d, t0, lines)
                self.assertEqual((st, det), ('identical', None))

    def test_immutable_bytes_db_reports_raised_typeerror(self):
        """If a dry-run DB is handed immutable bytes, set_all's first in-place
        put fails and round_trip must surface it as 'raised' / TypeError - a
        visible harness failure, not a silent all-teams 'raised' column."""
        d, m = fresh()
        lines = dlr.lineup.read_lines(m, 0)
        self.assertIsNotNone(lines)
        bad = type(d)(bytes(d.db))
        st, det = dlr.round_trip(dlr.StubModel(bad), bad, 0, lines)
        self.assertEqual((st, det), ('raised', 'TypeError'))

    def test_swapped_line_changes_bytes(self):
        d, m = fresh()
        lines = dlr.lineup.read_lines(m, 0)
        before = eglu_bytes(d)
        f2 = list(lines['F'])
        f2[0], f2[1] = f2[1], f2[0]
        st, _ = dlr.round_trip(m, d, 0, {'F': f2, 'D': lines['D'], 'G': lines['G']})
        self.assertEqual(st, 'changed')
        self.assertNotEqual(eglu_bytes(d), before)

    def test_scratch_holding_special_slot_raises_from_stub(self):
        """A scratch player holding a special-team slot sends set_all into the
        m.summary fallback: the stub reports it as a raise, which is exactly the
        signal issue #10 needs (that team's special roles would be re-dealt)."""
        d, m = fresh()
        tag = dlr.lineup.MODE['PP1'][2][0]  # PP1 'C' column
        rows = [r for r in range(22) if d.get(d.E, d.ef, r, tag)]
        self.assertEqual(len(rows), 1)
        d.put(d.E, d.ef, rows[0], tag, 0)
        d.put(d.E, d.ef, 21, tag, 1)  # row 21 is a scratch row on team 0
        lines = dlr.lineup.read_lines(m, 0)
        self.assertIsNotNone(lines)
        st, det = dlr.round_trip(m, d, 0, lines)
        self.assertEqual(st, 'raised')
        self.assertEqual(det, 'AssertionError')

    def test_two_row_player_makes_set_all_return_none(self):
        """Reached when the lines were not obtained through read_lines (whose
        _who already hides two-row players): a dressed player holding two rows
        has no single row, so set_all refuses and changes nothing."""
        d, m = fresh()
        # row 21 (toWX=1, team 0) now carries player 0's ZBac key: player 0
        # sits on two rows of the team, so tm.row_of(0) is None
        d.put(d.E, d.ef, 21, 'XSWT', d.get(d.E, d.ef, 0, 'XSWT'))
        lines = {'F': list(range(12)), 'D': list(range(12, 18)), 'G': [18, 19]}
        before = eglu_bytes(d)
        st, det = dlr.round_trip(m, d, 0, lines)
        self.assertEqual((st, det), ('none', None))
        self.assertEqual(eglu_bytes(d), before)


class TestMeasureTeam(unittest.TestCase):
    def test_position_loop_reads_slot_holders(self):
        """Regression: the pos loop must index each mode's slot list by the
        tag's slot position - an earlier draft indexed with the whole a['EVF']
        list, which crashed on the first readable team of a real save.

        The fixture has no gkKW field, so pos_code is set to 0 for every
        player: each of the 20 slot holders counts as an unknown position."""
        d, m = fresh()
        E, ef = d.E, d.ef
        row_key, zby_key, wbi2players, team_of = {}, {}, {}, {}
        for i in range(22):                       # team 0 (number 1)
            w = d.player_get(i, 'wBIz')
            row_key[i] = d.get(E, ef, i, 'XSWT')
            zby_key[row_key[i]] = [w]
            wbi2players[w] = [i]
            team_of[i] = 1
        # holder maps are hand-built for team_holders: row 20 has no ZBac key at
        # all ('none'), row 21's key is held by a team 1 player ('other'). The
        # readability numbers still come from the real reader on the fixture.
        w_other = d.player_get(25, 'wBIz')
        row_key[20] = 0
        row_key[21] = 777
        zby_key[777] = [w_other]
        wbi2players[w_other] = [25]
        team_of[25] = 2
        stats = {'rows_by_team': {0: list(range(22))}, 'dressed_by_team': {0: 20},
                 'players_by_num': {1: list(range(22))}}
        holder = {'zby_key': zby_key, 'wbi2players': wbi2players,
                  'team_of': team_of, 'pos_code': dict.fromkeys(range(22), 0),
                  'row_key': row_key, 'row_on': dict.fromkeys(range(22), 1)}
        out = dlr.measure_team(m, d, 0, 1, stats, holder)
        self.assertTrue(out['lines_ok'])
        self.assertEqual(out['holders'], {'own': 20, 'other': 1, 'none': 1,
                                          'multi': 0, 'other_by_bucket': {'nhl': 1}})
        # every position is unknown (no gkKW in the fixture), so no exact and
        # no group matches; all 20 slot holders count as unknown
        self.assertEqual(out['pos'], {'exact': 0, 'group': 0,
                                      'total': 20, 'unknown': 20})


class TestRosterRowShim(unittest.TestCase):
    """wBIz=0 players share the empty-id bucket with the empty ZBac records
    (ykFq=0); on real saves that makes DB.roster_row() quadratic (~4 s per
    player on RC5), so the spike answers that case from a precomputed table.
    The shim must return exactly what the original method returns and leave
    the reader's results untouched."""

    def test_shim_matches_original_and_reader(self):
        d, m = fresh()
        # player 43 (team0=1, scratch) becomes a wBIz=0 player whose row sits on
        # a player-less key (ykFq=0 / XSWT=0)
        d.player_put(43, 'wBIz', 0)
        d.put(d.L, d.lf, 43, 'ykFq', 0)
        d.put(d.L, d.lf, 43, 'vfEq', 0)
        d.put(d.E, d.ef, 43, 'XSWT', 0)
        expected = d.roster_row(43)          # original method, before the shim
        self.assertEqual(expected, [43])
        lines_before = dlr.lineup.read_lines(m, 1)
        self.assertIsNotNone(lines_before)
        dlr.install_roster_row_shim(d, dlr.zero_key_rows(d))
        self.assertEqual(d.roster_row(43), expected)
        # a wBIz=0 player with no player-less row on his team gets no rows
        d.player_put(0, 'wBIz', 0)
        self.assertEqual(d.roster_row(0), [])
        # row 43 holds no slot column, so team 1's lines are unaffected
        self.assertEqual(dlr.lineup.read_lines(m, 1), lines_before)

    def test_shim_passthrough_for_real_ids(self):
        d, _ = fresh()
        expected = {i: d.roster_row(i) for i in range(d.P.n)}
        dlr.install_roster_row_shim(d, dlr.zero_key_rows(d))
        for i in range(d.P.n):
            self.assertEqual(d.roster_row(i), expected[i])


if __name__ == '__main__':
    unittest.main()
