"""Daily Faceoff lines sync for picked teams only: only those pages are downloaded, the saved copy keeps
every other team (the real-roster check reads its injuries from it), and the preview lists only the
picked teams. No network: _page is replaced by a stand-in."""
import json
import time
import types

import pytest

import sync
from sources import dailyfaceoff as dfo
import ops.sync_ops as so

SLUG = {tri: tri.lower() + '-slug' for tri in sync.TRI_TEAM0}
SLUG['MTL'] = 'montreal-canadiens'


def page_for(slug, tag):
    tri = next(t for t, s in SLUG.items() if s == slug)
    return {'sortedTeams': [{'shortName': t, 'slug': s} for t, s in SLUG.items()],
            'combinations': {'teamAbbreviation': tri, 'teamName': tri + ' ' + tag, 'updatedAt': '',
                             'players': [{'name': tri + ' Player', 'positionIdentifier': 'c', 'groupIdentifier': 'f1'}]}}


class Calls(list):
    tag = 'old'          # the team names carry this, to tell a fresh download from the saved copy


@pytest.fixture
def fake(tmp_path, monkeypatch):
    calls = Calls()
    monkeypatch.setattr(dfo, 'CACHE', str(tmp_path / 'dfo_cache.json'))
    def _page(slug, timeout=20):
        calls.append(slug); return page_for(slug, calls.tag)
    monkeypatch.setattr(dfo, '_page', _page)
    return calls


def test_first_download_of_all_teams(fake):
    data, info = dfo.fetch_all(refresh=True)
    assert set(data) == set(sync.TRI_TEAM0) and info['source'] == 'live'
    assert len(fake) == 32                     # Montreal's page also lists the slugs, so it is fetched once
    c = json.load(open(dfo.CACHE, encoding='utf8'))
    assert set(c['team_fetched']) == set(sync.TRI_TEAM0) and c['slugs']['BOS'] == 'bos-slug'


def test_picked_teams_only_are_downloaded_and_the_rest_is_kept(fake):
    dfo.fetch_all(refresh=True)
    c = json.load(open(dfo.CACHE, encoding='utf8'))
    c['team_fetched'] = {t: v - 3600 for t, v in c['team_fetched'].items()}       # an hour old
    json.dump(c, open(dfo.CACHE, 'w', encoding='utf8'))
    fake.clear(); fake.tag = 'new'
    data, info = dfo.fetch_all(refresh=True, teams=['BOS', 'TOR'])
    assert sorted(fake) == ['bos-slug', 'tor-slug']                            # the slugs come from the saved copy
    assert data['BOS']['name'] == 'BOS new' and data['TOR']['name'] == 'TOR new'
    assert data['MTL']['name'] == 'MTL old' and len(data) == 32                 # every other team kept as it was
    c2 = json.load(open(dfo.CACHE, encoding='utf8'))
    assert c2['teams']['ANA']['name'] == 'ANA old' and c2['teams']['BOS']['name'] == 'BOS new'
    assert c2['team_fetched']['BOS'] > c2['team_fetched']['ANA']
    assert c2['fetched'] == min(c2['team_fetched'].values())                   # "as of" of the whole copy = its oldest team


def test_picked_teams_downloaded_minutes_ago_are_not_downloaded_again(fake):
    dfo.fetch_all(refresh=True); fake.clear()
    data, info = dfo.fetch_all(refresh=True, teams=['BOS'])
    assert fake == [] and info['source'] == 'saved' and 'less than 5 minutes' in info['note']


def test_old_saved_copy_without_per_team_times_still_works(fake):
    json.dump({'fetched': time.time() - 7200, 'teams': {'BOS': {'name': 'BOS older', 'players': []}}},
              open(dfo.CACHE, 'w', encoding='utf8'))
    data, info = dfo.fetch_all(refresh=False, teams=['BOS'])
    assert data['BOS']['name'] == 'BOS older' and info['source'] == 'saved'
    data, info = dfo.fetch_all(refresh=True, teams=['TOR'])
    assert fake[0] == 'montreal-canadiens'                                      # no saved slugs: read them once
    assert data['TOR']['name'] == 'TOR old' and data['BOS']['name'] == 'BOS older'


def test_download_failure_falls_back_to_the_saved_copy(fake, monkeypatch):
    dfo.fetch_all(refresh=True)
    c = json.load(open(dfo.CACHE, encoding='utf8'))
    c['team_fetched'] = {t: v - 3600 for t, v in c['team_fetched'].items()}
    json.dump(c, open(dfo.CACHE, 'w', encoding='utf8'))
    def boom(slug, timeout=20): raise OSError('offline')
    monkeypatch.setattr(dfo, '_page', boom)
    data, info = dfo.fetch_all(refresh=True, teams=['BOS'])
    assert len(data) == 32 and 'offline' in info['warning']


def test_no_team_picked_is_refused(fake):
    with pytest.raises(ValueError, match='at least one team'):
        dfo.fetch_all(refresh=True, teams=[])


def test_lines_window_fill_downloads_and_plans_one_team(fake, monkeypatch):
    """The Fill from Daily Faceoff button of a team's lines window: one page, one plan, the ids the window fills in."""
    seen = {}
    def plan_all(m, data):
        seen['teams'] = sorted(data)
        out = {t: {'tri': t, 'status': 'skip', 'reason': 'no Daily Faceoff data'} for t in sync.TRI_TEAM0}
        out['TOR'] = {'tri': 'TOR', 'name': 'TOR', 'status': 'ok', 'reason': '', 'updated': 'x', 'changed': 3, 'notes': {'injured': ['A B']},
                      'lines': {}, 'F': list(range(12)), 'D': list(range(6)), 'G': [1, 2], 'special': {'PP1': [1, 2, 3, 4, 5]}}
        return out
    monkeypatch.setattr(dfo, 'plan_all', plan_all)
    r = so.dfo_team(types.SimpleNamespace(), 'tor')
    assert fake == ['montreal-canadiens', 'tor-slug']                           # no saved copy yet: slugs read once, then TOR
    assert seen['teams'] == ['TOR'] and r['status'] == 'ok' and r['F'] == list(range(12)) and r['special'] == {'PP1': [1, 2, 3, 4, 5]}
    assert r['info']['source'] == 'live' and r['notes'] == {'injured': ['A B']}
    assert len(json.load(open(dfo.CACHE, encoding='utf8'))['teams']) == 1       # only TOR in the new saved copy


def test_lines_window_fill_is_for_nhl_teams_only(fake):
    with pytest.raises(ValueError, match='32 NHL teams'):
        so.dfo_team(types.SimpleNamespace(), '56')


def test_preview_lists_only_the_picked_teams(fake, monkeypatch):
    dfo.fetch_all(refresh=True)
    seen = {}
    def plan_all(m, data):
        seen['teams'] = sorted(data)
        return {t: {'tri': t, 'name': t, 'status': 'ok', 'reason': '', 'updated': '', 'changed': 1, 'notes': {}, 'lines': {}} for t in data}
    monkeypatch.setattr(dfo, 'plan_all', plan_all)
    m = types.SimpleNamespace()
    r = so.dfo_preview(m, refresh=False, teams=['TOR', 'BOS'])
    assert seen['teams'] == ['BOS', 'TOR'] and [t['tri'] for t in r['teams']] == ['BOS', 'TOR']
    assert sorted(m._dfo_plans) == ['BOS', 'TOR']                               # apply can only reach the picked teams
    assert len(so.dfo_preview(m, refresh=False)['teams']) == 32


def test_team_list_from_current_nhlteams_layout():
    """Late 2026 the page dropped 'sortedTeams' for 'nhlTeams' ({slug, name}); every slug maps to a tri code."""
    teams = [{'slug': s, 'name': s} for s in dfo.SLUG_TRI if s not in ('utah-hockey-club', 'arizona-coyotes')]
    slugs = dfo._slugs({'nhlTeams': teams})
    assert set(slugs) == set(sync.TRI_TEAM0)
    assert slugs['MTL'] == 'montreal-canadiens' and slugs['UTA'] == 'utah-mammoth'
    with pytest.raises(ValueError):
        dfo._slugs({'combinations': {}})
