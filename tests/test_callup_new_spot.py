"""Real-roster check: a farm-team player with nobody to swap with can be called up on a new roster spot. His roster row
goes along to the NHL team (lineup.move_row), the way the game itself writes a move. Runs on the synthetic DB; the
save-backed test at the end needs NHL27_TEST_SAVE (a test slot) and works on a copy in memory only."""
import pytest

import journal
import lineup
import ops.sync_ops as so
import ops.transfers as tr
from test_move_to import binding_of, fresh

NHL, FARM = 1, 37          # team numbers; players 0-21 are on the NHL team, 44-65 on its farm team


def setup():
    """fresh() with the slot numbers the real save has: 0..n-1 on the NHL team, a gapless run on the farm team (its true
    numbers, 1440 and up, do not fit the fixture's 8 bits; only the order matters there)."""
    m = fresh(journal_=False); d = m.d
    for t0, base in ((0, 0), (36, 100)):
        rows = [r for r in range(d.E.n) if d.get(d.E, d.ef, r, 'dXSB') == t0]
        for k, r in enumerate(rows): d.put(d.E, d.ef, r, 'toWX', base + k)     # table row 0 gets slot 0, as on Anaheim
    m.journal = journal.Journal(d, m)
    return m


def slots(m, t0):
    tm = lineup.Team(m, t0)
    return sorted(tm.g(r, 'toWX') for r in tm.rows())


def same_group(m, dressed):
    """A farm player who is / is not dressed and has a scratch of his group beside him."""
    tm = lineup.Team(m, FARM - 1)
    on = [p for p in range(44, 66) if tm.g(tm.row_of(p), tm.on)]
    off = [p for p in range(44, 66) if p not in on]
    g = lineup.group(m.summary(off[0])['pos'])
    return next(p for p in on if lineup.group(m.summary(p)['pos']) == g) if dressed else off[0]


def test_the_spot_moves_along_and_both_teams_stay_numbered_without_gaps():
    m = setup(); x = same_group(m, dressed=False); before = binding_of(m.d)
    n, f = len(slots(m, 0)), len(slots(m, 36))
    msg = tr.call_up(m, x, NHL)
    assert slots(m, 0) == list(range(n + 1))
    assert slots(m, 36) == list(range(100, 100 + f - 1))
    assert m.d.player_get(x, 'dXSB') == NHL and m.d.player_get(x, 'dbBW') == NHL
    tm = lineup.Team(m, 0); r = tm.row_of(x)
    assert tm.g(r, 'toWX') == n and not tm.g(r, tm.on) and not tm.flags(r)     # last slot, a scratch without line spots
    after = binding_of(m.d)
    assert {k: v for k, v in after.items()} == before                          # every row keeps its player
    assert 'new roster spot' in msg and 'Nobody else changed team' in msg


def test_a_dressed_player_leaves_his_farm_line_spots_to_a_scratch():
    m = setup(); x = same_group(m, dressed=True); tm = lineup.Team(m, 36)
    was = tm.flags(tm.row_of(x)); heir = tr.plan_call_up(m, x, NHL)['heir']; nhl = lineup.check_team(m, 0)
    assert was and not tm.g(tm.row_of(heir), tm.on)
    tr.call_up(m, x, NHL)
    assert tm.flags(tm.row_of(heir)) == was and tm.g(tm.row_of(heir), tm.on)
    assert sum(tm.g(r, tm.on) for r in tm.rows()) == 20
    assert all(sum(tm.g(r, b) for r in tm.rows()) == 1 for b in tm.slots)      # every line spot still held exactly once
    assert lineup.check_team(m, 0) == nhl                                      # the NHL team's lines are untouched


def test_refused_with_a_reason_and_nothing_written(monkeypatch):
    m = setup(); x = same_group(m, dressed=True); snap = bytes(m.d.db)
    for name, value, words in (('NHL_SPOTS_MAX', 22, 'already has 22 roster spots'), ('SPOTS_MIN', 22, 'only 22 roster spots')):
        with monkeypatch.context() as mp:
            mp.setattr(tr, name, value)
            with pytest.raises(ValueError, match=words): tr.call_up(m, x, NHL)
    monkeypatch.setattr(tr, '_candidates_on', lambda *a, **k: [])
    with pytest.raises(ValueError, match='no spare'): tr.call_up(m, x, NHL)
    with pytest.raises(ValueError, match='not on an AHL farm team'): tr.call_up(m, 25, NHL)
    assert bytes(m.d.db) == snap


def test_a_failure_halfway_puts_every_byte_back(monkeypatch):
    m = setup(); x = same_group(m, dressed=True); snap = bytes(m.d.db)
    def broken(*a): raise AssertionError('inconsistent')
    monkeypatch.setattr(tr, '_check_move', broken)
    m.journal.begin('move')
    with pytest.raises(AssertionError): tr.call_up(m, x, NHL)
    m.journal.commit(label='x')
    assert bytes(m.d.db) == snap


def test_one_undo_takes_the_call_up_back():
    m = setup(); x = same_group(m, dressed=True); snap = bytes(m.d.db)
    m.journal.begin('move'); tr.call_up(m, x, NHL); m.journal.commit(label='call up')
    assert bytes(m.d.db) != snap
    m.journal.undo()
    assert bytes(m.d.db) == snap


def test_apply_moves_adds_a_spot_only_when_asked(monkeypatch):
    m = setup(); x = same_group(m, dressed=False); tri = so.sync.TEAM_NAME[0]; m._real = {i: tri for i in range(22)}; m._real[x] = tri
    a = so.apply_moves(m, [x])
    assert a['moved'] == 0 and 'stays on the farm team' in a['failed'][0]
    a = so.apply_moves(m, [x], [x])
    assert a['moved'] == 1 and not a['failed'] and m.d.player_get(x, 'dXSB') == NHL
    assert not any('Line spots:' in s for s in a['lines'])                     # he took nobody's line spot


def _leftover_world(monkeypatch):
    """x on the farm team, and a leftover of his position on the NHL team that the old swap would have sent down."""
    m = setup(); x = same_group(m, dressed=False); tri = so.sync.TEAM_NAME[0]; g = lineup.group(m.summary(x)['pos'])
    left = next(p for p in range(22) if lineup.group(m.summary(p)['pos']) == g)
    m._real = {i: tri for i in range(22) if i != left}; m._real[x] = tri
    monkeypatch.setattr(so, 'trade', lambda mm, a, b: lineup.swap_rows(lineup.Team(mm, FARM - 1), a, b))   # the stand-in model has no team names
    for name in ('_ahl', '_set_owner', '_went'): monkeypatch.setattr(so, name, lambda *a, **k: '')
    return m, x, left


def test_a_new_spot_comes_before_swapping_a_leftover_down(monkeypatch):
    m, x, left = _leftover_world(monkeypatch); n = len(slots(m, 0))
    a = so.apply_moves(m, [x])
    assert a['moved'] == 1 and m.d.player_get(x, 'dXSB') == NHL and m.d.player_get(left, 'dXSB') == NHL
    assert len(slots(m, 0)) == n + 1


def test_the_leftover_is_swapped_down_when_the_team_is_full(monkeypatch):
    m, x, left = _leftover_world(monkeypatch); n = len(slots(m, 0))
    monkeypatch.setattr(tr, 'NHL_SPOTS_MAX', n)
    a = so.apply_moves(m, [x])
    assert a['moved'] == 1 and m.d.player_get(left, 'dXSB') == FARM and len(slots(m, 0)) == n


def test_the_check_says_who_can_come_up_and_why_not(monkeypatch):
    m = setup(); x = same_group(m, dressed=False); row = {'id': x, 'team': so.sync.TEAM_NAME[0], 'kind': 'parked'}
    so._offer_spots(m, [row]); assert row['spot'] and row['spots'] == 22
    monkeypatch.setattr(tr, 'NHL_SPOTS_MAX', 22)
    so._offer_spots(m, [row]); assert not row['spot'] and 'already has 22' in row['spot_why']


def test_real_save_call_up_keeps_both_teams_well_formed(real_save, monkeypatch):
    import os
    import model as gm
    monkeypatch.setattr(gm, 'SAVES', os.path.dirname(real_save))
    m = gm.Model(os.path.basename(real_save)); r = so.realcheck(m, False)
    rows = [x for x in r['not_on_team'] if x['kind'] == 'parked' and x.get('spot')]
    if not rows: pytest.skip('nobody on this slot can come up on a new spot')
    x = rows[0]; T = so.sync.TRI_TEAM0[x['team']] + 1; C = m.d.player_get(x['id'], 'dXSB'); snap = bytes(m.d.db)
    was = {t: lineup.check_team(m, t - 1) for t in (T, C)}
    m.journal.begin('move'); a = so.apply_moves(m, [x['id']], [x['id']]); m.journal.commit(label='call up')
    assert a['moved'] == 1 and not a['failed']
    for t in (T, C):
        s = slots(m, t - 1); assert s == list(range((t - 1) * 40, (t - 1) * 40 + len(s)))
        assert lineup.check_team(m, t - 1) == was[t]
    assert len(slots(m, T - 1)) == x['spots'] + 1
    m.journal.undo(); assert bytes(m.d.db) == snap
