"""Manual league rosters source tests (issue #22, plan item 22).

One generic ManualCsvSource per league that has no acceptable automated feed
(sources/manual_csv.py; the per-league reviews are in docs/sync-sources.md,
section 6). Every test is offline: the league file is a temp copy in
tmp_path (the module's _DATA_DIR is patched, never the repo's data folder),
and the routes run on the synthetic in-memory fixture through the
fresh() / req() / srv() helpers of tests/test_move_to.py. The shared parser
is ahl_match.load_ahl - the file format is the ahl_rosters.txt one - so the
tests reuse the _players / _teams / _sp helpers of tests/test_ahl_sync.py
and the swap scenario of tests/test_sync_diff.py.
"""
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_REPO, "tool"))
sys.path.insert(0, os.path.join(_REPO, "tool", "gui"))
sys.path.insert(0, _HERE)

from sources import ahl_sync
from sources import get_source
from sources import links as links_mod
from sources import manual_csv
from test_move_to import fresh, req, srv, no_spare_spots
from test_ahl_sync import _players, _sp, _teams
from test_sync_diff import _swapped_ahl


@pytest.fixture
def linkfile(tmp_path, monkeypatch):
    """Point the links store at a temp file (never the repo's data/links.json)."""
    monkeypatch.setattr(links_mod, '_LINKS', str(tmp_path / 'links.json'))
    return tmp_path / 'links.json'


def _write_file(tmp_path, monkeypatch, key, text):
    """Point the sources at tmp_path and drop the league's file there."""
    monkeypatch.setattr(manual_csv, '_DATA_DIR', str(tmp_path))
    (tmp_path / manual_csv.FILES[key]).write_text(text, encoding='utf8')


# ---------------------------------------------------------------- registration

def test_registry_has_a_source_per_manual_league():
    """The issue's league list, one class per league file, all rosters-only
    and offline, and registered in the package registry (the Sync page's
    picker and the routes are driven by it)."""
    assert set(manual_csv.SOURCES) == set(manual_csv.MANUAL_LEAGUES) == {
        'echl', 'ohl', 'whl', 'qmjhl', 'shl', 'liiga', 'del', 'swiss_nl', 'czech'}
    for key, cls in manual_csv.SOURCES.items():
        assert (cls.key, cls.league) == (key, key)
        assert cls.file == 'manual_rosters_%s.txt' % key
        assert cls.needs_network is False
        assert cls.capabilities == {'rosters': True, 'lines': False, 'injuries': False, 'stats': False}
        assert cls.name.endswith('(manual CSV)')
        assert get_source(key) is cls


# ---------------------------------------------------------------- the file

def test_fetch_teams_reads_the_league_file(tmp_path, monkeypatch):
    """The file format is the ahl_rosters.txt one: `== <club>` sections,
    `name|pos|dob` lines, `#` comments - parsed by the shared load_ahl."""
    _write_file(tmp_path, monkeypatch, 'echl',
                '# echl test file\n'
                '== Club001\n'
                'Test01 Skater01|RW|1996-01-01\n'
                'Test02 Skater02|LD|1996-01-01\n'
                '== Club002\n'
                'Test23 Skater23|C|1996-01-01\n')
    src = manual_csv.SOURCES['echl']()
    teams = src.fetch_teams()
    assert [t.name for t in teams] == ['Club001', 'Club002']
    assert all(t.slug == t.name and t.tri == '' for t in teams)
    p = teams[0].roster[0]
    assert (p.name, p.pos, p.dob) == ('Test01 Skater01', 'RW', '1996-01-01')
    got = src.fetch_player('Test23 Skater23')
    assert got is not None and got.pos == 'C'
    assert src.fetch_player('No Such Player Xyz') is None


def test_absent_file_is_no_data_not_an_error(tmp_path, monkeypatch):
    """No league file: fetch_teams() is empty and the change set is empty -
    the Sync page shows the guidance, it never errors."""
    monkeypatch.setattr(manual_csv, '_DATA_DIR', str(tmp_path))
    src = manual_csv.SOURCES['shl']()
    assert src.fetch_teams() == []
    cs = src.changeset(None)
    assert (cs.source, cs.league, cs.changes, cs.unmatched) == ('shl', 'shl', [], [])


def test_changeset_carries_the_league_keys_and_the_other_table():
    """The change set is stamped with the league's own keys (journal / UI),
    and a player the plan creates falls back to the #21 policy's 'other'
    base table: an unknown league key is a minor/European league (58 F base,
    not the AHL's 62) - the 1996-born test players are 30 in the 2026 era,
    so the age adjustment takes 4 off."""
    m = fresh()
    teams = _teams(m, _players(m, 0, 22), _players(m, 22, 44), _players(m, 44, 66))
    cs = manual_csv.SOURCES['liiga']().changeset(m, teams)   # matches: nothing to do
    assert (cs.source, cs.league, cs.changes, cs.unmatched) == ('liiga', 'liiga', [], [])
    t1 = _players(m, 1, 22) + [_sp('Zoe Newforward', 'RW')]      # one forward leaves the file: his row is Zoe's
    teams = _teams(m, t1, _players(m, 22, 44), None)
    p = ahl_sync.plan(m, teams, source_key='qmjhl', league='qmjhl')
    assert len(p['adds']) == 1
    assert p['adds'][0]['rating'] == {'ovr': 54, 'role': 5, 'pot': 'LOW', 'from': 'formula'}
    cs = manual_csv.SOURCES['qmjhl']().changeset(m, teams)
    assert (cs.source, cs.league) == ('qmjhl', 'qmjhl')
    acts = [c for c in cs.changes if c.kind != 'note']
    assert [c.kind for c in acts] == ['add'] and acts[0].player == 'Zoe Newforward'


# ---------------------------------------------------------------- routes

def test_manual_league_preview_apply_one_entry_and_undo(srv, linkfile, monkeypatch, no_spare_spots):
    """The Sync page round trip on a manual league (the same swap scenario
    test_sync_diff uses for the AHL file): the preview is byte-pinning with
    stable ids and the manual source's actionable kinds; applying a subset
    writes exactly those changes as ONE 'sync' journal entry; one Undo
    restores the bytes."""
    import server as servermod
    servermod.STATE['m'] = None
    m = fresh()
    servermod.STATE['m'] = m
    d = m.d
    orig = bytes(d.db)
    monkeypatch.setattr(manual_csv, 'load_ahl', lambda path=None: _swapped_ahl(m))
    code, r = req(srv, '/api/sync/preview?source=echl')
    assert code == 200 and r['ok'] and (r['source'], r['league']) == ('echl', 'echl'), r
    assert [c['id'] for c in r['changes']] == ['c000', 'c001']
    assert {(c['player_id'], c['team']) for c in r['changes']} == {(44, 'Club001'), (1, 'Club037')}
    assert all(c['kind'] == 'move' and c['actionable'] for c in r['changes'])
    assert r['counts'] == {'move': 2} and r['teams'] == ['Club001', 'Club037'] and r['unmatched'] == []
    assert d.player_get(44, 'dXSB') == 37 and d.player_get(1, 'dXSB') == 1
    assert m.journal.entries == []
    code, r = req(srv, '/api/sync/apply', {'source': 'echl', 'selected': ['c000']})
    assert code == 200 and r['applied'] == 1 and not r['failed'], r
    assert r['pending'] == 1 and d.player_get(44, 'dXSB') == 1 and d.player_get(1, 'dXSB') == 37
    code, j = req(srv, '/api/pending')
    assert [e['kind'] for e in j['entries']] == ['sync'], j
    code, r = req(srv, '/api/sync/preview?source=echl')
    assert r['ok'] and r['changes'] == [] and r['unmatched'] == [], r
    code, r = req(srv, '/api/journal/undo', {})
    assert code == 200 and r['pending'] == 0
    assert bytes(d.db) == orig and d.player_get(44, 'dXSB') == 37 and d.player_get(1, 'dXSB') == 1


def test_manual_league_no_data_guidance(srv, monkeypatch, tmp_path):
    """A manual league whose file the user has not created: the preview and
    the apply both name the exact file and the template to start from, and
    nothing is written."""
    import server as servermod
    servermod.STATE['m'] = None
    servermod.STATE['m'] = fresh()
    monkeypatch.setattr(manual_csv, '_DATA_DIR', str(tmp_path))
    code, r = req(srv, '/api/sync/preview?source=del')
    assert code == 200 and r['ok'] is False, r
    assert 'manual_rosters_del.txt' in r['error'] and 'manual_rosters_template.txt' in r['error'], r
    code, r = req(srv, '/api/sync/apply', {'source': 'del', 'selected': ['c000']})
    assert code == 200 and r['applied'] == 0 and r['failed'], r
    assert 'manual_rosters_del.txt' in r['failed'][0], r
    assert r['pending'] == 0
