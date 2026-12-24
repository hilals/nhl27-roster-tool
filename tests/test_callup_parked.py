"""Real-roster check: a real player parked on the farm team is called up only in place of a leftover (a player on an NHL
roster row who is on no real NHL list). Stand-in models for the rules; the save-backed test at the end needs
NHL27_TEST_SAVE (a test slot) and works on a copy in memory only."""
import types

import ops.sync_ops as so
from test_move_to import no_spare_spots  # noqa: F401  (fixture)
from sources.dailyfaceoff import Planner

MTL = so.sync.TRI_TEAM0['MTL'] + 1      # dXSB of the NHL team


def model(players):
    """players: id -> dict(first, last, pos, ovr, t (dXSB), own (dbBW), row)."""
    m = types.SimpleNamespace()
    m.names = [(players[i]['first'], players[i]['last']) for i in sorted(players)]
    m.summary = lambda i: {'pos': players[i]['pos'], 'ovr': players[i]['ovr']}
    vals = {}
    for i, p in players.items():
        vals[(i, 'dXSB')] = p.get('t', 0); vals[(i, 'dbBW')] = p.get('own', 0)
    m.d = types.SimpleNamespace(player_get=lambda i, tag: vals.get((i, tag), 0),
                                P=types.SimpleNamespace(n=max(players) + 1))
    m.rows = {i for i, p in players.items() if p.get('row', True)}
    return m


PL = {0: dict(first='David', last='Reinbacher', pos='RD', ovr=75, t=45, own=MTL, row=True),    # parked on the farm team
      1: dict(first='Sebastian', last='Aho', pos='LD', ovr=79, t=MTL, own=MTL),                # leftover on the NHL roster
      2: dict(first='Real', last='Dman', pos='LD', ovr=80, t=MTL, own=MTL),                    # real MTL player
      3: dict(first='Other', last='Teamer', pos='LD', ovr=70, t=MTL, own=MTL),                 # belongs to another NHL team
      4: dict(first='Left', last='Winger', pos='LW', ovr=70, t=MTL, own=MTL)}                  # leftover, other group
REAL = {2: 'MTL', 3: 'BOS'}


def test_swap_candidates_are_leftovers_of_the_same_group(monkeypatch):
    m = model(PL); monkeypatch.setattr(so, '_has_row', lambda mm, p: p in mm.rows)
    c = so._swap_cands(m, 0, MTL, 'MTL', None, REAL, 'D', 75)
    assert [p for _, _, p in c] == [1]          # Aho: leftover D. Not 2 (real MTL), not 3 (another team's), not 4 (a forward)


def test_a_leftover_without_an_nhl_row_cannot_be_swapped_with(monkeypatch):
    m = model(PL); monkeypatch.setattr(so, '_has_row', lambda mm, p: p != 1)
    assert so._swap_cands(m, 0, MTL, 'MTL', None, REAL, 'D', 75) == []


def test_a_taken_leftover_is_not_offered_twice(monkeypatch):
    m = model(PL); monkeypatch.setattr(so, '_has_row', lambda mm, p: p in mm.rows)
    assert so._swap_cands(m, 0, MTL, 'MTL', None, REAL, 'D', 75, taken={1}) == []


def test_parked_means_on_the_affiliate_and_owned_by_the_team():
    m = model(PL)
    assert so._is_parked(m.d, 0, MTL)
    assert not so._is_parked(m.d, 1, MTL)        # on the NHL team
    assert not so._is_parked(m.d, 0, 12)         # owned by another team


def test_dfo_note_says_when_a_missing_player_is_on_the_farm_team():
    m = model(PL); pl = Planner(m)
    assert pl.on_farm('David Reinbacher', 'MTL')
    assert not pl.on_farm('David Reinbacher', 'BOS')      # parked on another club's farm team
    assert not pl.on_farm('Sebastian Aho', 'MTL')         # on the NHL roster, not the farm
    assert not pl.on_farm('Nobody Here', 'MTL')


def _rows(real_save, monkeypatch):
    import os
    import model as gm
    monkeypatch.setattr(gm, 'SAVES', os.path.dirname(real_save))
    m = gm.Model(os.path.basename(real_save))
    return m, so.realcheck(m, False)


def test_real_save_callup_rows_swap_with_a_leftover_and_the_rest_stay(real_save, monkeypatch, no_spare_spots):
    # the fallback for a full roster: with a spot to take along nobody would go down (tests/test_move_by_default.py)
    m, r = _rows(real_save, monkeypatch)
    d = m.d
    ups = [x for x in r['not_on_team'] if x['kind'] == 'callup']
    stay = [x for x in r['not_on_team'] if x['kind'] == 'parked']
    assert r['leftovers'] >= len(ups)
    if not ups:
        return
    assert len({x['swap_id'] for x in ups}) == len(ups)             # every leftover is offered once
    for x in ups:
        T = so.sync.TRI_TEAM0[x['team']] + 1
        assert d.player_get(x['swap_id'], 'dXSB') == T and x['swap_id'] not in m._real     # a leftover on that NHL team
    x = ups[0]; T = so.sync.TRI_TEAM0[x['team']] + 1; y = x['swap_id']
    m.journal.begin('move')
    a = so.apply_moves(m, [x['id']])
    m.journal.commit(label='callup')
    assert a['moved'] == 1 and not a['failed']
    assert d.player_get(x['id'], 'dXSB') == T                       # called up
    assert d.player_get(y, 'dXSB') > 32 and d.player_get(y, 'dbBW') == T     # the leftover went down, still owned by the club
    # The check offers each club's leftover once: a club with two parked players and one leftover gets one call-up and one
    # "parked" row. Until the other call-ups are applied that leftover is still free, so a parked player of such a club
    # would be swapped in, not refused. Apply every call-up first; then no club has a leftover left to swap with.
    rest = [u['id'] for u in ups[1:]]
    if rest:
        m.journal.begin('move')
        a = so.apply_moves(m, rest)
        m.journal.commit(label='callups')
        assert a['moved'] == len(rest) and not a['failed']
    for s in stay:                                                  # no leftover to swap with: nobody real goes down
        before = d.player_get(s['id'], 'dXSB')
        a = so.apply_moves(m, [s['id']])
        assert a['moved'] == 0 and len(a['failed']) == 1 and 'stays on the farm team' in a['failed'][0], (s['name'], s['team'], a)
        assert d.player_get(s['id'], 'dXSB') == before
