"""A real-roster move hands the mover his partner's line spot, so the partner should be the same kind of player (a centre
for a centre, a winger for a winger), and the move log tells the user which teams inherited line spots. Stand-in model."""
import types

import ops.sync_ops as so

MTL = so.sync.TRI_TEAM0['MTL'] + 1


def model(players):
    m = types.SimpleNamespace()
    m.names = [(players[i]['first'], players[i]['last']) if i in players else ('', '') for i in range(max(players) + 1)]
    m.summary = lambda i: {'pos': players[i]['pos'], 'ovr': players[i]['ovr']}
    vals = {(i, 'dXSB'): p.get('t', 0) for i, p in players.items()}
    m.d = types.SimpleNamespace(player_get=lambda i, tag: vals.get((i, tag), 0),
                                P=types.SimpleNamespace(n=max(players) + 1))
    return m


# x = 0 is a centre arriving on MTL; 1 and 2 are leftovers there
PL = {0: dict(first='Dylan', last='Larkin', pos='C', ovr=89, t=3),
      1: dict(first='Left', last='Winger', pos='LW', ovr=88, t=MTL),      # closest overall, but a winger
      2: dict(first='Spare', last='Centre', pos='C', ovr=80, t=MTL),      # further away, but a centre
      3: dict(first='Right', last='Winger', pos='RW', ovr=89, t=MTL)}


def _best(m, x, pos_group='F'):
    return min(so._swap_cands(m, x, MTL, 'MTL', None, {}, pos_group, m.summary(x)['ovr']))[2]


def test_a_centre_swaps_with_a_centre_even_when_a_winger_is_closer_in_overall(monkeypatch):
    m = model(PL); monkeypatch.setattr(so, '_has_row', lambda mm, p: True)
    assert _best(m, 0) == 2


def test_a_winger_swaps_with_a_winger_of_either_side(monkeypatch):
    pl = {**PL, 0: dict(first='Some', last='Lefty', pos='LW', ovr=85, t=3)}
    m = model(pl); monkeypatch.setattr(so, '_has_row', lambda mm, p: True)
    assert _best(m, 0) == 1          # LW and RW count as the same kind: the closer overall (88) wins, the centre is not offered first


def test_the_overall_gap_still_decides_among_the_same_kind(monkeypatch):
    pl = {**PL, 4: dict(first='Third', last='Centre', pos='C', ovr=88, t=MTL)}
    m = model(pl); monkeypatch.setattr(so, '_has_row', lambda mm, p: True)
    assert _best(m, 0) == 4


def test_with_no_same_kind_partner_the_nearest_other_kind_is_still_offered(monkeypatch):
    pl = {k: v for k, v in PL.items() if k != 2}
    m = model(pl); monkeypatch.setattr(so, '_has_row', lambda mm, p: True)
    assert _best(m, 0) == 3        # the candidate list is not emptied by the kind rule


def test_the_real_team_rank_still_beats_the_kind_rule(monkeypatch):
    m = model(PL); monkeypatch.setattr(so, '_has_row', lambda mm, p: True)
    c = so._swap_cands(m, 0, MTL, 'MTL', 'XXX', {1: 'XXX'}, 'F', 89)
    assert min(c)[2] == 1          # player 1 is the one whose real team is the mover's current team (rank 0)


def test_the_note_names_each_touched_team_once_and_points_to_daily_faceoff():
    n = so._inherited_spots_note(['MTL', 'DET', 'MTL', None])
    assert 'DET, MTL' in n and 'Sync with Daily Faceoff' in n


def test_no_note_when_no_nhl_team_was_touched():
    assert so._inherited_spots_note([]) == ''
