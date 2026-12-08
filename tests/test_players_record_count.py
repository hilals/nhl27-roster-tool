"""Players are only the ubPc records below the table's record count (issue 21).

edb sets every table's n to its capacity. For the player table the records past
rec_cnt are unused space: on a test slot 4109 of the 4355 have no name and the
rest are broken fragments (a control character before a first name, an empty
last name), none is on an NHL team, and every player the tool creates lands
below the count. rostermod.DB therefore sets P.n = P.rec_cnt (and, since the issue 23
follow-up, L.n = L.rec_cnt for the link records), and
newplayers._bump_count raises n with the count when a player is added.

The synthetic tests mark the last records of the synthetic save as past the
count; the real-save tests (skipped without NHL27_TEST_SAVE) check a copy of a
test slot in memory only.
"""
import struct

import newplayers
from rostermod import DB
from synthetic_db import make_synthetic_db

LEFTOVER = 3


def _with_leftovers():
    """The synthetic save with its last LEFTOVER player records moved past ubPc's record count."""
    blob = make_synthetic_db()
    d = DB(blob)
    cap = d.P.cap
    struct.pack_into('<H', blob, d.P.t + 22, cap - LEFTOVER)   # ubPc rec_cnt (edb.py:6)
    return blob, cap


def test_player_table_size_is_the_record_count():
    blob, cap = _with_leftovers()
    d = DB(blob)
    assert d.P.cap == cap
    assert d.P.rec_cnt == d.P.n == cap - LEFTOVER


def test_roster_rows_keep_their_capacity_and_links_follow_their_count():
    blob, _ = _with_leftovers()
    d = DB(blob)
    assert d.E.n == d.E.cap
    assert d.L.n == d.L.rec_cnt                 # issue 23 follow-up: ZBac is read up to its count too


def test_a_leftover_link_past_the_count_does_not_hijack_a_row():
    """ZBac records past the count are leftovers; one sharing a real row's key used to win the lookup
    (Canada juniors' row key 8192 on a test slot resolved to nobody)."""
    blob = make_synthetic_db()
    d = DB(blob)
    L = d.L
    struct.pack_into('<H', blob, L.t + 22, L.rec_cnt - 1)      # the last link record is now past the count
    d = DB(blob)
    L = d.L
    z = L.rec_cnt                                              # the leftover record
    key = d.get(L, d.lf, 0, 'vfEq'); real = d.get(L, d.lf, 0, 'ykFq')
    d.put(L, d.lf, z, 'vfEq', key); d.put(L, d.lf, z, 'ykFq', 51)
    d._maps = None
    w2k, _ = d.maps()
    assert key in w2k[real] and 51 not in w2k                  # the leftover is not read


def test_adding_a_player_grows_the_table_and_lands_at_the_count():
    blob, cap = _with_leftovers()
    d = DB(blob)
    before = d.P.n
    idx = newplayers._append_copy(d, d.P, 0)
    assert idx == before                     # the new record is written at the old count
    assert d.P.rec_cnt == d.P.n == before + 1
    assert struct.unpack_from('<H', d.db, d.P.t + 22)[0] == before + 1


def test_a_table_at_capacity_size_is_not_shrunk_or_moved_by_a_bump():
    blob, _ = _with_leftovers()
    d = DB(blob)
    n_before, cnt_before = d.E.n, d.E.rec_cnt
    newplayers._bump_count(d, d.E) if cnt_before < d.E.cap else None
    assert d.E.n == n_before                 # eGlu's n is its capacity and stays so


# ---- real save (skipped without NHL27_TEST_SAVE)

def _model(real_save):
    import os
    import model
    model.SAVES = os.path.dirname(real_save)
    return model.Model(os.path.basename(real_save))


def _broken(first, last):
    return bool(first) and (ord(first[0]) < 32 or not last)


def test_real_save_lists_no_player_past_the_count(real_save):
    m = _model(real_save)
    d = m.d
    assert d.P.n == d.P.rec_cnt < d.P.cap
    assert not [i for i in range(d.P.n) if _broken(*m.names[i])]
    found = m.search(q='', nhl_only=False, lvl='all', limit=100000)
    rows = found[0]                          # search() -> (rows, total)
    assert rows and max(p['id'] for p in rows) < d.P.rec_cnt


def test_real_save_club_pages_have_no_leftover_warnings(real_save):
    import leagueteams
    from leagues import LEAGUES
    m = _model(real_save)
    for key in ('ahl', 'echl', 'ohl', 'qmjhl', 'whl', 'shl', 'liiga', 'del'):
        lo, hi = LEAGUES[key].team_numbers[0]
        for t in range(lo, hi + 1):
            r = leagueteams.roster_for(m, t)
            bad = [s for s in r['not_dressable'] if _broken(s['first'], s['last'])]
            assert not bad, (key, t, [(s['id'], s['first'], s['last']) for s in bad])


def test_real_save_nhl_team_sizes_unchanged_by_the_count(real_save):
    m = _model(real_save)
    d = m.d
    on_nhl = sum(1 for i in range(d.P.n) if 1 <= d.player_get(i, 'dXSB') <= 32)
    past = sum(1 for i in range(d.P.n, d.P.cap) if 1 <= d.player_get(i, 'dXSB') <= 32)
    assert on_nhl > 32 * 20 and past == 0
