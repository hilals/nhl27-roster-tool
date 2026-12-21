"""Created players get their real draft year / team / pick and birth country.

Create missing passed no draft, so every player it made was stored as undrafted (draft year 255), even first-round
picks; and the Create form dropped a draft year given without a team. The game shows 255 with pick, round and team 0
as "Undrafted" (checked in game 2026-12-21 on the shipped Panarin and on a created player). It files picks of moved
franchises under the club there now: Atlanta under Winnipeg, Phoenix / Arizona under Utah.
No network: the NHL answers below are made up in the shape of api-web.nhle.com /player/<id>/landing.
"""
import json
import os

import pytest

import model
import nhlapi
import ops
import sync
from ops import players as player_ops
from ops import sync_ops

DRAFTED = {'draftDetails': {'year': 2023, 'teamAbbrev': 'BUF', 'round': 2, 'pickInRound': 5, 'overallPick': 37},
           'birthCountry': 'SWE'}
UNDRAFTED = {'birthCountry': 'NLD'}


def test_parse_landing():
    assert nhlapi.parse_landing(DRAFTED) == {'draft': [2023, 'BUF', 2, 37], 'country': 'SWE'}
    assert nhlapi.parse_landing(UNDRAFTED) == {'draft': None, 'country': 'NLD'}


@pytest.mark.parametrize('tri, club', [('BUF', 'BUF'), ('ARI', 'UTA'), ('PHX', 'UTA'), ('ATL', 'WPG'), ('QUE', None), ('', None)])
def test_draft_team(tri, club):
    assert nhlapi.draft_team(tri) == club


def test_birth_countries_are_game_countries():
    assert set(nhlapi.BIRTH_COUNTRY.values()) <= set(ops.national.COUNTRIES)


def test_bios_caches_and_stops_after_a_failed_download(tmp_path):
    path = str(tmp_path / 'bios.json'); calls = []

    def fetch(pid):
        calls.append(pid)
        if pid == 2: raise OSError('offline')
        return nhlapi.parse_landing(DRAFTED)

    out = nhlapi.bios([1, 2, 3], path, fetch=fetch)
    assert list(out) == [1] and calls == [1, 2]          # 3 is not tried after 2 failed
    assert json.load(open(path)) == {'1': {'draft': [2023, 'BUF', 2, 37], 'country': 'SWE'}}
    calls.clear()
    assert nhlapi.bios([1], path, fetch=fetch) == {1: out[1]} and calls == []   # from the cache


def test_draft_from_spec():
    assert player_ops._draft({}) is None
    assert player_ops._draft({'draft_year': '', 'draft_team': 'BOS'}) is None
    assert player_ops._draft({'draft_year': '2016', 'draft_pick': '7', 'draft_round': '1', 'draft_team': 'ARI'}) == \
        (2016, 7, 1, sync.TRI_TEAM0['UTA'] + 1)
    with pytest.raises(ValueError, match='team that drafted'):
        player_ops._draft({'draft_year': '2020'})          # used to be dropped silently: undrafted
    with pytest.raises(ValueError, match='draft year'):
        player_ops._draft({'draft_year': '2155', 'draft_team': 'BOS'})


def test_bio_spec():
    spec = {}
    note = sync_ops._bio_spec(spec, nhlapi.parse_landing(DRAFTED))
    assert spec == {'draft_year': 2023, 'draft_team': 'BUF', 'draft_round': 2, 'draft_pick': 37,
                    'country': ops.national.COUNTRIES['Sweden']}
    assert note == ', drafted 2023 by BUF, Sweden'
    spec = {}
    assert sync_ops._bio_spec(spec, nhlapi.parse_landing(UNDRAFTED)) == ', undrafted' and spec == {}
    spec = {}
    assert 'not have' in sync_ops._bio_spec(spec, {'draft': [1994, 'QUE', 1, 12], 'country': ''}) and spec == {}
    assert 'not downloaded' in sync_ops._bio_spec(spec, None) and spec == {}


def _model(real_save):
    model.SAVES = os.path.dirname(real_save)
    return model.Model(os.path.basename(real_save))


DRAFT_TAGS = ('YKzW', 'tTfW', 'ccjU', 'vgWu')


@pytest.mark.parametrize('pos', ['C', 'G'])
def test_real_save_created_player_carries_the_draft(real_save, pos):
    m = _model(real_save); d = m.d
    base = {'first': 'Test', 'pos': pos, 'dob': '2005-01-01', 'ovr': 62, 'role': 4 if pos != 'G' else 5, 'pot': 'MED'}
    newp, _ = ops.create_free_agent(m, dict(base, last='Drafted' + pos, draft_year='2023', draft_pick='37',
                                            draft_round='2', draft_team='ATL'))
    assert [d.player_get(newp, t) for t in DRAFT_TAGS] == [123, 37, 2, sync.TRI_TEAM0['WPG'] + 1]
    newp, _ = ops.create_free_agent(m, dict(base, last='Undrafted' + pos))
    assert [d.player_get(newp, t) for t in DRAFT_TAGS] == [255, 0, 0, 0]   # what the game's own undrafted carry
