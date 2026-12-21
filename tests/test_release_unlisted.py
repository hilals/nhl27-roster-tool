"""Issue #122: the real-roster check offers to release players who are on no real NHL list (retired or gone).

The game has no retirement field: "retired" is the free-agent pool (dXSB 0). The sync used to leave such players
where they were, so a retired goalie sat on a farm team and long-gone veterans filled NHL roster rows. These tests use
small stand-in models (the approach of test_callup_parked.py); no save or network is needed."""
import os
import time
import types

import pytest

import ops.sync_ops as so
from sources import ahl_sync, dailyfaceoff

NYR = so.sync.TRI_TEAM0['NYR'] + 1          # dXSB of the NHL team
FARM = 55                                   # a farm team number (37-68)


def model(players, real):
    """players: id -> dict(first, last, pos, t (dXSB), own (dbBW), age, row). `real`: ids on a real NHL list."""
    m = types.SimpleNamespace()
    m.names = [(players[i]['first'], players[i]['last']) for i in sorted(players)]
    vals = {}
    for i, p in players.items():
        vals[(i, 'dXSB')] = p.get('t', 0); vals[(i, 'dbBW')] = p.get('own', 0)
    m.d = types.SimpleNamespace(player_get=lambda i, tag: vals.get((i, tag), 0), P=types.SimpleNamespace(n=max(players) + 1))

    def summary(i):
        p = players[i]; t = p.get('t', 0)
        s = {'pos': p['pos'], 'ovr': p.get('ovr', 70), 'age': p.get('age', 38), 'team': '', 'club': 'Free agent' if not t else 'Farm'}
        if 1 <= t <= 32: s['team'] = 'NYR'
        if p.get('own'): s['parent'] = 'NYR'
        return s
    m.summary = summary
    m.rows = {i for i, p in players.items() if p.get('row', True)}
    m._real = {i: 'NYR' for i in real}
    m._release = set()
    return m


PL = {0: dict(first='Jonathan', last='Quick', pos='G', t=FARM, own=NYR),                   # retired, parked on the farm team
      1: dict(first='Brent', last='Seabrook', pos='D', t=NYR, own=NYR),                    # long gone, still on an NHL row
      2: dict(first='Real', last='Winger', pos='LW', t=NYR, own=NYR),                      # on a real list
      3: dict(first='Hurt', last='Veteran', pos='C', t=NYR, own=NYR),                      # on no NHL list but on a Daily Faceoff page
      4: dict(first='Patrik', last='Laine', pos='LW', t=0),                                # a free agent: nothing to release
      5: dict(first='Farm', last='Prospect', pos='C', t=FARM, own=NYR),                    # NHL-owned farm player the AHL file lists
      6: dict(first='No', last='Row', pos='D', t=NYR, own=NYR, row=False),                 # on the team but on no roster row
      7: dict(first='Young', last='Filler', pos='C', t=NYR, own=NYR, age=22),
      8: dict(first='Young', last='Prospect', pos='D', t=FARM, own=NYR, age=21)}              # NHL-owned prospect the AHL file omits


@pytest.fixture
def wired(monkeypatch):
    monkeypatch.setattr(so, '_has_row', lambda mm, p: p in mm.rows)
    monkeypatch.setattr(dailyfaceoff, 'listed_names', lambda refresh=False: ({'hurtveteran'}, None))
    monkeypatch.setattr(so, '_ahl_unlisted', lambda mm: {0, 8})                            # the AHL file omits Quick and a prospect


def test_unlisted_players_are_offered_and_nobody_else(wired):
    m = model(PL, real={2})
    rows = so._release_rows(m)
    assert {r['id'] for r in rows} == {0, 1, 7} == m._release
    assert {r['id']: r['kind'] for r in rows} == {0: 'release', 1: 'release', 7: 'freeagent'}      # by age: 34+ retired, younger free agent
    assert all(r['team'] == 'free agents' and r['api_id'] is None for r in rows)
    assert 8 not in m._release                                      # a young farm-team prospect is not a free agent


def test_a_free_agent_is_never_offered_or_placed_on_a_team(wired):
    m = model(PL, real={2})
    assert 4 not in {r['id'] for r in so._release_rows(m)}          # Laine: already a free agent, no team gets him
    assert m.d.player_get(4, 'dXSB') == 0


def test_a_player_on_a_daily_faceoff_page_is_left_alone(wired):
    assert 3 not in {r['id'] for r in so._release_rows(model(PL, real={2}))}


def test_a_player_without_an_nhl_roster_row_is_not_offered(wired):
    assert 6 not in {r['id'] for r in so._release_rows(model(PL, real={2}))}


def test_a_young_player_on_no_list_is_offered_as_a_free_agent_not_a_retiree(wired):
    # Laine's case: under 34 on a team, on no real list. Offered, but never in the retired group
    r = {x['id']: x for x in so._release_rows(model(PL, real={2}))}[7]
    assert r['kind'] == 'freeagent' and r['status'] == 'free agent' and r['age'] < so.RELEASE_MIN_AGE <= 38


def test_a_real_player_is_never_offered(wired):
    assert 2 not in {r['id'] for r in so._release_rows(model(PL, real={2}))}


def test_the_row_carries_what_the_user_needs_to_decide(wired):
    r = {x['id']: x for x in so._release_rows(model(PL, real={2}))}[0]
    assert (r['name'], r['pos'], r['age'], r['ovr']) == ('Jonathan Quick', 'G', 38, 70)
    assert 'NYR' in r['where']                                      # says whose property he is


# ---- when the NHL data is trusted
def full(n=32, size=20):
    return {'T%02d' % i: [None] * size for i in range(n)}


def test_a_live_complete_download_is_trusted():
    assert so._snapshot_trustworthy(full(), {'source': 'live'})


def test_a_partial_or_short_download_is_not_trusted():
    assert not so._snapshot_trustworthy(full(n=31), {'source': 'live'})
    assert not so._snapshot_trustworthy(full(size=17), {'source': 'live'})
    assert not so._snapshot_trustworthy({}, {'source': 'live'})


def test_a_saved_copy_is_trusted_only_while_young(tmp_path, monkeypatch):
    f = tmp_path / 'api32.txt'; f.write_text('x')
    monkeypatch.setattr(so, 'API_TXT', str(f))
    assert so._snapshot_trustworthy(full(), {'source': 'saved'})
    old = time.time() - (so.RELEASE_MAX_AGE_H + 1) * 3600
    os.utime(f, (old, old))
    assert not so._snapshot_trustworthy(full(), {'source': 'saved'})
    monkeypatch.setattr(so, 'API_TXT', str(tmp_path / 'missing.txt'))
    assert not so._snapshot_trustworthy(full(), {'source': 'saved'})


# ---- applying
def _apply_model(monkeypatch, offered):
    moved = []
    m = types.SimpleNamespace(d=types.SimpleNamespace(_maps='x'), names=[('A', 'One'), ('B', 'Two'), ('C', 'Three')], _release=set(), edits=[])
    m.summary = lambda i: {'age': 40 if i in (0, 1) else 28}                  # ids 0 and 1 are retirees, 2 is not
    m.edit = lambda i, ch: (m.edits.append((i, ch)), ['overall 82->40'])[1]
    monkeypatch.setattr(so, 'realcheck', lambda mm, refresh=True: setattr(mm, '_release', set(offered)))
    monkeypatch.setattr(so, '_label', lambda mm, i: mm.names[i][1])
    monkeypatch.setattr(so, 'move_to', lambda mm, i, t: (moved.append((i, t)), 'is now a free agent')[1])
    return m, moved


def test_apply_releases_only_what_is_still_offered(monkeypatch):
    m, moved = _apply_model(monkeypatch, offered={0, 1})
    r = so.apply_releases(m, [0, 2])
    assert m.edits == []                                            # no rating change unless asked
    assert moved == [(0, 0)]                                        # to team 0 = the free agents
    assert r['moved'] == 1 and len(r['failed']) == 1 and 'Three' in r['failed'][0] and 'not offered' in r['failed'][0]


def test_apply_releases_reports_a_player_with_no_spare(monkeypatch):
    m, _ = _apply_model(monkeypatch, offered={0})
    monkeypatch.setattr(so, 'move_to', lambda mm, i, t: (_ for _ in ()).throw(ValueError('no spare free agent of that position is available')))
    r = so.apply_releases(m, [0])
    assert r['moved'] == 0 and 'no spare' in r['failed'][0]


# ---- Daily Faceoff names and the AHL note flag
def test_listed_names_covers_healthy_and_hurt_players(monkeypatch):
    data = {'NYR': {'players': [{'name': 'Hurt Veteran'}, {'name': 'Real Winger'}]}, 'BOS': {'players': [{'name': "Drew O'Connor"}]}}
    monkeypatch.setattr(dailyfaceoff, 'fetch_all', lambda refresh=False: (data, {}))
    names, warn = dailyfaceoff.listed_names()
    assert names == {'hurtveteran', 'realwinger', 'drewoconnor'} and not warn


def test_listed_names_degrades_when_there_is_no_data(monkeypatch):
    def boom(refresh=False): raise OSError('offline')
    monkeypatch.setattr(dailyfaceoff, 'fetch_all', boom)
    names, warn = dailyfaceoff.listed_names()
    assert names == set() and 'offline' in warn


def test_the_ahl_plan_flags_the_unlisted_note():
    from test_ahl_sync import fresh, _teams, _players, _sp
    m = fresh()
    p = ahl_sync.plan(m, _teams(m, _players(m, 0, 22), _players(m, 22, 44), [_sp('Test45 Skater45', 'RW')]))
    assert p['notes'] and all(n['unlisted'] and 'id' in n for n in p['notes'] if 'owned by' in n['text'])


# ---- side rows and spare goalies
def test_classic_team_rows_do_not_block_a_move():
    # Seabrook is recorded on TBL and also holds rows on classic teams: that is normal, not a roster problem
    import leagues
    from ops.transfers import _intl_block
    lo, hi = leagues.LEAGUES['classic'].team_numbers[0]
    assert all(_intl_block(n - 1) for n in range(lo, hi))          # every classic team number is a side row
    assert not _intl_block(lo - 2) and not _intl_block(0) and not _intl_block(31)    # the club teams before it still count
    assert _intl_block(32) and _intl_block(304)                     # All-Star and national rows, as before


def test_goalies_can_be_spare_free_agents():
    # _spare_fas took only skater rating rows, so no goalie could ever be released (the retired goalies stayed put)
    from ops import common
    vals = {(0, 'dXSB'): 0, (0, 'qFnd'): 100, (0, 'wBIz'): 7,        # a free agent goalie born 2000, bound to no row
            (1, 'dXSB'): 0, (1, 'qFnd'): 100, (1, 'wBIz'): 8}        # a free agent forward
    d = types.SimpleNamespace(player_get=lambda i, t: vals[(i, t)], P=types.SimpleNamespace(n=2),
                              L=types.SimpleNamespace(rec_cnt=0), lf=None, get=lambda *a: None)
    m = types.SimpleNamespace(d=d, names=[('Spare', 'Goalie'), ('Spare', 'Forward')],
                              rows=lambda p: ('G', 0) if p == 0 else ('S', 0),
                              summary=lambda p: {'pos': 'G' if p == 0 else 'C', 'ovr': 70})
    assert common._spare_fas(m, 'G', 75) == [0]
    assert common._spare_fas(m, 'F', 75) == [1]


def test_retire_sets_the_lowest_overall_of_the_players_released(monkeypatch):
    m, moved = _apply_model(monkeypatch, offered={0, 1})
    r = so.apply_releases(m, [0, 1, 2], retire=True)
    assert m.edits == [(0, {'ovr': 40}), (1, {'ovr': 40})]           # the two released, not the one that was refused
    assert r['moved'] == 2 and 'lowest' in r['lines'][0]


def test_release_alone_never_changes_a_rating(monkeypatch):
    # Laine's case: a free agent released from a team keeps his overall; only Retire lowers it, and age does not decide
    m, moved = _apply_model(monkeypatch, offered={0, 2})
    r = so.apply_releases(m, [0, 2])
    assert moved == [(0, 0), (2, 0)] and r['moved'] == 2 and m.edits == []
    assert all('lowest' not in l for l in r['lines'])


def test_retire_is_the_users_call_whatever_the_age(monkeypatch):
    m, _ = _apply_model(monkeypatch, offered={2})                  # id 2 is 28
    so.apply_releases(m, [2], retire=True)
    assert m.edits == [(2, {'ovr': 40})]


def test_a_player_that_could_not_be_released_keeps_his_rating(monkeypatch):
    m, _ = _apply_model(monkeypatch, offered={0})
    monkeypatch.setattr(so, 'move_to', lambda mm, i, t: (_ for _ in ()).throw(ValueError('no spare')))
    so.apply_releases(m, [0], retire=True)
    assert m.edits == []


def test_a_rating_that_cannot_be_set_does_not_undo_the_release(monkeypatch):
    m, _ = _apply_model(monkeypatch, offered={0})
    m.edit = lambda i, ch: (_ for _ in ()).throw(ValueError('player has no rating row'))
    r = so.apply_releases(m, [0], retire=True)
    assert r['moved'] == 1 and not r['failed'] and 'left as it was' in r['lines'][0]


def test_the_lowest_overall_is_the_editor_minimum():
    from ops import common
    assert common.RETIRE_OVR == 40                                  # model.edit accepts 40-99


def test_a_free_agent_who_is_not_retired_keeps_his_rating(wired, monkeypatch):
    # Laine: 28, a free agent. If a sync parks him on an NHL row (on no real list) he is offered as a free agent; asking
    # to release him never touches his overall, and a player not on the list is refused.
    players = {**PL, 9: dict(first='Patrik', last='Laine', pos='LW', t=NYR, own=NYR, age=28, ovr=85)}
    m = model(players, real={2})
    assert {r['id']: r['kind'] for r in so._release_rows(m)}[9] == 'freeagent'     # offered, as a free agent only
    assert 4 not in m._release and 9 in m._release              # a real free agent already on no team is never offered
    edits = []
    m.edit = lambda i, ch: edits.append(i) or ['overall 85->40']
    m.d._maps = None
    m.summary = lambda i: {'age': 28}
    monkeypatch.setattr(so, 'realcheck', lambda mm, refresh=True: None)
    monkeypatch.setattr(so, '_label', lambda mm, i: mm.names[i][1])
    monkeypatch.setattr(so, 'move_to', lambda mm, i, t: 'is now a free agent')
    r = so.apply_releases(m, [4, 9])
    assert edits == [] and r['moved'] == 1 and len(r['failed']) == 1      # 8 released, rating kept; 4 was never offered


# ---- the Retire button on the player page (ops.retire)
def _retire_model(monkeypatch, team):
    from ops import players, transfers
    calls = []
    m = types.SimpleNamespace(d=types.SimpleNamespace(player_get=lambda i, t: team), names=[('Jonathan', 'Quick')])
    m.edit = lambda i, ch: (calls.append(('edit', ch)), ['overall 82->40'])[1]
    monkeypatch.setattr(players, '_label', lambda mm, i: 'Quick')
    monkeypatch.setattr(transfers, 'move_to', lambda mm, i, t: (calls.append(('move', t)), 'Quick is now a free agent.')[1])
    return players, m, calls


def test_retire_releases_then_sets_the_lowest_overall(monkeypatch):
    players, m, calls = _retire_model(monkeypatch, team=NYR)
    msg = players.retire(m, 0)
    assert calls == [('move', 0), ('edit', {'ovr': 40})]            # release first, rating second
    assert 'free agent' in msg and 'lowest' in msg


def test_retire_of_a_free_agent_only_lowers_the_rating(monkeypatch):
    players, m, calls = _retire_model(monkeypatch, team=0)
    msg = players.retire(m, 0)
    assert calls == [('edit', {'ovr': 40})] and 'already' in msg


def test_retire_keeps_the_rating_when_the_release_is_refused(monkeypatch):
    from ops import transfers
    players, m, calls = _retire_model(monkeypatch, team=NYR)
    monkeypatch.setattr(transfers, 'move_to', lambda mm, i, t: (_ for _ in ()).throw(ValueError('fix the roster problems first')))
    with pytest.raises(ValueError):
        players.retire(m, 0)
    assert calls == []                                              # no rating change


def test_retire_still_releases_when_the_rating_cannot_be_set(monkeypatch):
    players, m, calls = _retire_model(monkeypatch, team=NYR)
    m.edit = lambda i, ch: (_ for _ in ()).throw(ValueError('player has no rating row'))
    assert 'left as it was' in players.retire(m, 0) and calls == [('move', 0)]
