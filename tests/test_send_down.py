"""Real-roster check: who goes down to the farm team to make room, owners after a move, and one
game player claimed by two real players (Andre Lee / Anders Lee). Synthetic stand-ins only."""
import types

import ops.sync_ops as so
import ops.transfers as tr


def model(players):
    """players: id -> dict(first, last, pos, ovr, t (dXSB), own (dbBW))."""
    m = types.SimpleNamespace()
    m.names = {i: (p['first'], p['last']) for i, p in players.items()}
    m.summary = lambda i: {'pos': players[i]['pos'], 'ovr': players[i]['ovr'], 'team': '', 'club': ''}
    vals = {(i, 'dXSB'): p.get('t', 0) for i, p in players.items()}
    vals.update({(i, 'dbBW'): p.get('own', 0) for i, p in players.items()})
    m.d = types.SimpleNamespace(player_get=lambda i, tag: vals.get((i, tag), 0),
                                player_put=lambda i, tag, v: vals.__setitem__((i, tag), v),
                                P=types.SimpleNamespace(n=max(players) + 1))
    m.vals = vals
    return m


def row(i, pos, ovr):
    return {'id': i, 'pos': pos, 'ovr': ovr}


PLAYERS = {0: dict(first='Up', last='Comer', pos='LD', ovr=82),
           1: dict(first='Not', last='Real', pos='LD', ovr=90),
           2: dict(first='Hurt', last='Guy', pos='RD', ovr=88),
           3: dict(first='Weak', last='Real', pos='LD', ovr=78),
           4: dict(first='Weak', last='Right', pos='RD', ovr=76),
           5: dict(first='Star', last='Real', pos='LD', ovr=91)}


def test_player_not_on_the_real_roster_goes_first():
    m = model(PLAYERS); m._injured = {2}
    pl = [row(1, 'LD', 90), row(2, 'RD', 88), row(3, 'LD', 78), row(5, 'LD', 91)]
    assert tr._send_down_choice(m, pl, 0, 'BUF', {2: 'BUF', 3: 'BUF', 5: 'BUF'}) == (1, 'not on the real BUF roster')


def test_injured_before_healthy():
    m = model(PLAYERS); m._injured = {2}
    pl = [row(2, 'RD', 88), row(3, 'LD', 78), row(5, 'LD', 91)]
    assert tr._send_down_choice(m, pl, 0, 'BUF', {2: 'BUF', 3: 'BUF', 5: 'BUF'}) == (2, 'injured')


def test_weakest_healthy_only_if_weaker_than_the_mover_same_kind_first():
    m = model(PLAYERS); m._injured = set()
    pl = [row(3, 'LD', 78), row(4, 'RD', 76), row(5, 'LD', 91)]
    y, why = tr._send_down_choice(m, pl, 0, 'BUF', {3: 'BUF', 4: 'BUF', 5: 'BUF'})
    assert y == 3 and why.startswith('weaker than')          # LD like the mover, although 4 is weaker


def test_nobody_goes_down_when_every_healthy_real_player_is_better():
    m = model(PLAYERS); m._injured = set()
    assert tr._send_down_choice(m, [row(5, 'LD', 91)], 0, 'BUF', {5: 'BUF'}) == (None, None)


def test_owner_follows_the_team():
    m = model({0: dict(first='A', last='A', pos='C', ovr=80, t=3, own=7),          # NHL team 3, owned by 7
               1: dict(first='B', last='B', pos='C', ovr=70, t=56, own=7),         # farm team 56 (Rochester), owned by 7
               2: dict(first='C', last='C', pos='C', ovr=70, t=352, own=0)})       # national team: left alone
    A = types.SimpleNamespace(parent={55: 3})                                       # team 56 is team 3's affiliate
    tr._set_owner(m, A, [0, 1, 2])
    assert m.vals[(0, 'dbBW')] == 3 and m.vals[(1, 'dbBW')] == 3 and m.vals[(2, 'dbBW')] == 0


def test_move_log_says_from_where_to_where_and_who_went_down():
    """Kreider (ANA -> MTL) read as if he had been sent down: each line now names both teams of every player that moved."""
    import sync
    MTL = sync.TRI_TEAM0['MTL'] + 1
    m = model({0: dict(first='Chris', last='Kreider', pos='LW', ovr=83, t=MTL, own=MTL),   # now on MTL
               1: dict(first='Josh', last='Anderson', pos='RW', ovr=80, t=50, own=MTL),   # now on Laval
               2: dict(first='Nikita', last='Nesterenko', pos='C', ovr=76, t=1, own=1),   # now on ANA (team 1)
               3: dict(first='Spare', last='Guy', pos='C', ovr=60, t=43, own=1)})         # now on San Diego
    m.club_name = lambda t: ''
    A = types.SimpleNamespace(parent={49: MTL, 42: 1}, sy=types.SimpleNamespace(tname={49: 'Laval', 42: 'San Diego'}))
    s = tr._bump_text(m, A, 0, 1, 'injured', 3, 2, {0: 1, 1: MTL, 2: 43, 3: 50}, 'forward')
    assert s.startswith('Chris Kreider: ANA → MTL, taking the roster and line spot of Josh Anderson.')
    assert 'Josh Anderson (injured) went down: MTL → Laval (MTL farm team).' in s
    assert "Nikita Nesterenko moved up to fill Chris Kreider's old spot: San Diego (ANA farm team) → ANA." in s
    assert s.endswith('Spare forward Spare Guy: Laval (MTL farm team) → San Diego (ANA farm team).')
    assert tr._place(m, 0) == 'free agent'


def test_two_real_players_on_one_game_player_exact_name_wins(monkeypatch):
    m = model({0: dict(first='Anders', last='Lee', pos='LW', ovr=84, t=23, own=23)})
    api = {'LAK': [(1, 'Andre', 'Lee', 9, 'L', '2000-01-01')], 'UTA': [(2, 'Anders', 'Lee', 27, 'L', '1990-07-03')]}
    monkeypatch.setattr(so, 'real_rosters', lambda refresh: (api, {'source': 'saved', 'as_of': 'x'}))
    import dfo_match
    monkeypatch.setattr(dfo_match, 'Matcher', lambda m: types.SimpleNamespace(find=lambda name, grp, tri, dob='': 0))   # nickname rule: both match
    from sources import dailyfaceoff
    monkeypatch.setattr(dailyfaceoff, 'injured_by_team', lambda refresh=False: ({}, None))
    r = so.realcheck(m, refresh=False)
    assert m._real == {0: 'UTA'}
    assert [(x['name'], x['kind']) for x in r['not_on_team'] if x['kind'] != 'number'] == [('Andre Lee', 'missing')]   # the stub wears no number
