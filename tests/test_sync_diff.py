"""Sync diff UI tests (issue #20, plan item 20): the search-and-link store
(sources/links.py) and the matcher hooks it feeds, on the synthetic
in-memory fixture (tests/synthetic_db.py through the fresh() / req() / srv()
helpers of tests/test_move_to.py); the generic preview / select / apply ops
of tool/gui/ops/sync_ops.py and the /api/sync + /api/links routes are
covered further down in this file.

Nothing needs the network or a game save, and the links store is always
pointed at a temp file - never the repo's data/links.json (the store's
module global is patched, and it is the same module object the source
plugins consult, so the preview paths see the patched store). The Daily
Faceoff route test additionally needs the recorded copy in
data/dfo_cache.json and a test save (NHL27_TEST_SAVE); it skips on CI.
"""
import json
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_REPO, "tool"))
sys.path.insert(0, os.path.join(_REPO, "tool", "gui"))
sys.path.insert(0, _HERE)

from ahl_match import AhlMatcher
from sources import ahl_sync
from sources import base
from sources import links as links_mod
from test_move_to import fresh, req, srv, no_spare_spots
from test_ahl_sync import _players, _teams, _sp
from test_sources import _dfo_source_or_skip


@pytest.fixture
def linkfile(tmp_path, monkeypatch):
    """Point the links store at a temp file (never the repo's data/links.json)."""
    monkeypatch.setattr(links_mod, '_LINKS', str(tmp_path / 'links.json'))
    return tmp_path / 'links.json'


# ---------------------------------------------------------------- the links store

def test_links_store_round_trip_and_absent_file(linkfile):
    assert links_mod.load_links() == {}
    t = links_mod.link_player('ahl', 'Zoe Newforward', 'Zoe Nforward')
    assert t == {'Zoe Newforward': 'Zoe Nforward'}
    assert links_mod.links_for('ahl') == t
    assert links_mod.links_for('dailyfaceoff') == {}
    # the store file is plain json, source-keyed
    data = json.loads(linkfile.read_text(encoding='utf8'))
    assert data == {'ahl': {'Zoe Newforward': 'Zoe Nforward'}}
    assert links_mod.unlink_player('ahl', 'Zoe Newforward') is True
    assert links_mod.unlink_player('ahl', 'Zoe Newforward') is False
    assert links_mod.load_links() == {}


def test_link_matches_the_game_name_normalised(linkfile):
    m = fresh()
    m.names[6] = ('Rémy', 'Skater07')                 # accented in the save
    links_mod.link_player('ahl', 'Remy Skater07', 'Remy Skater07')
    assert links_mod.linked_player_id(m, 'ahl', 'Remy Skater07') == 6     # accent-insensitive


def test_link_to_a_player_this_save_lacks_falls_back_to_the_matcher(linkfile):
    """A link whose stored game name is not in the open save (or that is not
    stored at all) resolves to None, so the source's normal matcher runs; a
    stored value that looks like a game id is honoured instead."""
    m = fresh()
    links_mod.link_player('ahl', 'Zoe Newforward', 'Zoe Nobody')
    assert links_mod.linked_player_id(m, 'ahl', 'Zoe Newforward') is None
    assert links_mod.linked_player_id(m, 'ahl', 'Somebody Else') is None   # no such link at all
    # a stored game id is honoured when the name matches nobody
    links_mod.link_player('ahl', 'Zoe Newforward', '6')
    assert links_mod.linked_player_id(m, 'ahl', 'Zoe Newforward') == 6


def test_an_unmatched_source_player_becomes_a_move_when_linked(linkfile):
    """The issue's scenario: the file lists a name the matcher cannot match
    (the preview offers it as a creation); the user links it to a game
    player; the next preview shows a move (the linked player goes to his
    source team) instead of a creation. The linked player sits on a club
    with no section in the file, so nothing else in the plan moves."""
    m = fresh()
    t1 = _players(m, 1, 22) + [_sp('Zoe Newforward', 'RW', '1996-01-01')]    # one forward leaves the file: his row is Zoe's
    teams = _teams(m, t1, _players(m, 22, 44), None)      # no section for Club037
    acts = lambda cs: [c for c in cs.changes if c.kind != 'note']       # the unlisted forward is only a note
    cs = ahl_sync.changeset(m, teams)
    assert [c.kind for c in acts(cs)] == ['add'] and cs.unmatched[0]['name'] == 'Zoe Newforward'
    links_mod.link_player('ahl', 'Zoe Newforward', 'Test45 Skater45')   # 44 sits on Club037
    cs = ahl_sync.changeset(m, teams)
    assert [c.kind for c in acts(cs)] == ['move'] and acts(cs)[0].player_id == 44
    assert acts(cs)[0].detail == 'Club037 -> Club001' and cs.unmatched == []
    # unlinking restores the creation
    assert links_mod.unlink_player('ahl', 'Zoe Newforward') is True
    cs = ahl_sync.changeset(m, teams)
    assert [c.kind for c in acts(cs)] == ['add'] and cs.unmatched[0]['name'] == 'Zoe Newforward'


def test_a_link_beats_the_name_matcher(linkfile):
    """The link is a first-pass override: the name matcher would resolve the
    source entry to the stronger of two same-surnamed players (already on the
    source team - so no change); a user link to a different player wins, and
    the player the matcher would have used is no longer covered by the file.
    He is owned by an NHL club (dbBW 1), so the plan leaves him in place with
    a note instead of dumping him to the free agents
    (fix-transfers-multi-team-rows)."""
    m = fresh()
    m.names[8] = ('Al', 'Twins')                        # overall 78, on Club001
    m.names[29] = ('Bo', 'Twins')                       # overall 70, on Club002
    # the file's Club001 section lists Al Twins only once (his own entry, re-named by the matcher's split)
    t1 = [p for p in _players(m, 0, 22) if p.name != 'Al Twins'] + [_sp('Al Twins', 'RW')]
    teams = _teams(m, t1, _players(m, 22, 44), None)    # no sections for 2 / 37
    assert AhlMatcher(m).find('Al Twins', 'RW') == 8    # the matcher's own pick
    assert links_mod.linked_player_id(m, 'ahl', 'Al Twins') is None
    cs = ahl_sync.changeset(m, teams)
    assert cs.changes == [] and cs.unmatched == []      # the local twin covers the entry
    links_mod.link_player('ahl', 'Al Twins', 'Test45 Skater45')   # the file really means 44 (Club037)
    assert links_mod.linked_player_id(m, 'ahl', 'Al Twins') == 44
    cs = ahl_sync.changeset(m, teams)
    moves = [c for c in cs.changes if c.kind == 'move']
    notes = [c for c in cs.changes if c.kind == 'note']
    assert moves and moves[0].player_id == 44 and moves[0].detail == 'Club037 -> Club001'
    # 8 is no longer covered, but an NHL-owned player is never dumped to the
    # free agents: the plan notes him and leaves him on the club
    assert not any(c.player_id == 8 for c in moves)
    assert any(c.player_id == 8 for c in notes)


# ---------------------------------------------------------------- the generic ops and routes


def _swapped_ahl(m):
    """The same swap test_ahl_sync uses: the file lists 44 on Club001 and
    1 on Club037, the save has the reverse (22 players per club)."""
    t1 = _players(m, 0, 22)
    t1.remove(t1[1]); t1.append(_sp('Test45 Skater45', 'RW'))
    t37 = _players(m, 44, 66)
    t37.remove(t37[0]); t37.append(_sp('Test02 Skater02', 'RW'))
    return {
        'Club001': [(p.name, p.pos, p.dob) for p in t1],
        'Club002': [(p.name, p.pos, p.dob) for p in _players(m, 22, 44)],
        'Club037': [(p.name, p.pos, p.dob) for p in t37]}


def _matching_ahl(m):
    """The file describes the open roster exactly (plus, per caller, more)."""
    return {
        'Club001': [(p.name, p.pos, p.dob) for p in _players(m, 0, 22)],
        'Club002': [(p.name, p.pos, p.dob) for p in _players(m, 22, 44)],
        'Club037': [(p.name, p.pos, p.dob) for p in _players(m, 44, 66)]}


def test_sync_sources_route_lists_the_registry(srv):
    """GET /api/sync/sources: the Sync page's source picker is registry-driven
    (no roster needed), one entry per registered source, sorted by key."""
    import server as servermod
    servermod.STATE['m'] = None
    code, r = req(srv, '/api/sync/sources')
    assert code == 200, r
    by_key = {s['key']: s for s in r['sources']}
    assert list(by_key) == ['ahl', 'czech', 'dailyfaceoff', 'del', 'echl', 'liiga',
                           'ohl', 'qmjhl', 'shl', 'swiss_nl', 'whl']     # sorted order of the registry
    for s in r['sources']:
        assert set(s) == {'key', 'name', 'league', 'needs_network', 'capabilities'}, s
    assert by_key['ahl']['needs_network'] is False and by_key['ahl']['capabilities']['rosters'] is True
    assert by_key['dailyfaceoff']['needs_network'] is True and by_key['dailyfaceoff']['capabilities']['lines'] is True


def test_sync_preview_apply_subset_one_entry_and_undo(srv, linkfile, monkeypatch, no_spare_spots):
    """The full round trip of the Sync page on a registered source: the
    preview is byte-pinning (nothing written, no journal entry) with stable
    ids and per-source actionable flags; applying a subset writes exactly
    those changes as ONE 'sync' journal entry; one Undo restores the bytes;
    applying everything is then idempotent."""
    import server as servermod
    from sources import ahl as ahl_mod
    servermod.STATE['m'] = None
    m = fresh()
    servermod.STATE['m'] = m
    d = m.d
    orig = bytes(d.db)
    monkeypatch.setattr(ahl_mod, 'load_ahl', lambda path=None: _swapped_ahl(m))
    # preview: stable ids in changeset order (c000 = 44's move, c001 = 1's),
    # moves actionable on this source, nothing written
    code, r = req(srv, '/api/sync/preview?source=ahl')
    assert code == 200 and r['ok'] and (r['source'], r['league']) == ('ahl', 'ahl'), r
    assert [c['id'] for c in r['changes']] == ['c000', 'c001']
    assert {(c['player_id'], c['team']) for c in r['changes']} == {(44, 'Club001'), (1, 'Club037')}
    assert all(c['kind'] == 'move' and c['actionable'] for c in r['changes'])
    assert r['counts'] == {'move': 2} and r['teams'] == ['Club001', 'Club037'] and r['unmatched'] == []
    assert d.player_get(44, 'dXSB') == 37 and d.player_get(1, 'dXSB') == 1
    assert m.journal.entries == []
    # apply only c000: 44 goes to Club001 and, by the move engine's swap,
    # 1 - whom the file lists on Club037 - takes 44's row on Club037, all as
    # ONE 'sync' journal entry
    code, r = req(srv, '/api/sync/apply', {'source': 'ahl', 'selected': ['c000']})
    assert code == 200 and r['applied'] == 1 and not r['failed'], r
    assert r['pending'] == 1 and d.player_get(44, 'dXSB') == 1 and d.player_get(1, 'dXSB') == 37
    code, j = req(srv, '/api/pending')
    assert [e['kind'] for e in j['entries']] == ['sync'], j
    # the swap already put both players where the file lists them: nothing left
    code, r = req(srv, '/api/sync/preview?source=ahl')
    assert r['ok'] and r['changes'] == [] and r['unmatched'] == [], r
    # one Undo takes the whole batch back
    code, r = req(srv, '/api/journal/undo', {})
    assert code == 200 and r['pending'] == 0
    assert bytes(d.db) == orig and d.player_get(44, 'dXSB') == 37 and d.player_get(1, 'dXSB') == 1
    # applying everything is then idempotent: the re-preview shows nothing left
    code, r = req(srv, '/api/sync/apply', {'source': 'ahl', 'selected': ['c000', 'c001']})
    assert code == 200 and r['applied'] == 2 and not r['failed'], r
    code, r = req(srv, '/api/sync/preview?source=ahl')
    assert r['ok'] and r['changes'] == [] and r['unmatched'] == [], r


def test_sync_apply_reports_a_stale_selected_id(srv, linkfile, monkeypatch):
    """A selected id that is gone from the recomputed changeset (the state
    moved on after the preview) is reported failed - never silently skipped."""
    import server as servermod
    from sources import ahl as ahl_mod
    servermod.STATE['m'] = None
    m = fresh()
    servermod.STATE['m'] = m
    d = m.d
    monkeypatch.setattr(ahl_mod, 'load_ahl', lambda path=None: _swapped_ahl(m))
    code, r = req(srv, '/api/sync/preview?source=ahl')
    assert r['ok'] and [c['id'] for c in r['changes']] == ['c000', 'c001']
    # the state now matches the file exactly (both players on their file clubs),
    # so the recomputed changeset is empty and both ids are stale. Written
    # outside the journal, so it is not part of any entry.
    d.player_put(44, 'dXSB', 1); d.player_put(44, 'dbBW', 1)
    d.player_put(1, 'dXSB', 37); d.player_put(1, 'dbBW', 1)
    code, r = req(srv, '/api/sync/apply', {'source': 'ahl', 'selected': ['c000', 'c001']})
    assert code == 200 and r['applied'] == 0, r
    assert len(r['failed']) == 2 and all('no longer in the changeset' in f for f in r['failed']), r
    assert r['pending'] == 0


def test_sync_apply_rejects_a_note_change(srv, linkfile, monkeypatch):
    """'note' changes (an unmapped source team, a player listed twice) are
    informational: the preview marks them non-actionable and the apply path
    refuses to select them."""
    import server as servermod
    from sources import ahl as ahl_mod
    servermod.STATE['m'] = None
    m = fresh()
    servermod.STATE['m'] = m
    data = _matching_ahl(m)
    data['NoSuchClub'] = [('One Player', 'RW', '1996-01-01'), ('Two Player', 'LD', '1996-01-01')]
    monkeypatch.setattr(ahl_mod, 'load_ahl', lambda path=None: data)
    code, r = req(srv, '/api/sync/preview?source=ahl')
    assert code == 200 and r['ok'] and len(r['changes']) == 1, r
    c = r['changes'][0]
    assert c['id'] == 'c000' and c['kind'] == 'note' and c['actionable'] is False
    assert c['team'] == 'NoSuchClub' and 'not in the save' in c['detail']
    assert [u['name'] for u in r['unmatched']] == ['One Player', 'Two Player']
    code, r = req(srv, '/api/sync/apply', {'source': 'ahl', 'selected': ['c000']})
    assert code == 200 and r['applied'] == 0, r
    assert 'informational' in r['failed'][0] and 'NoSuchClub' in r['failed'][0]
    assert r['pending'] == 0


def test_sync_apply_empty_selection_is_a_noop(srv):
    """An empty selection writes nothing and leaves no journal entry behind."""
    import server as servermod
    servermod.STATE['m'] = None
    m = fresh()
    servermod.STATE['m'] = m
    orig = bytes(m.d.db)
    code, r = req(srv, '/api/sync/apply', {'source': 'ahl', 'selected': []})
    assert code == 200 and r['applied'] == 0 and not r['failed'], r
    assert r['lines'] == ['Nothing selected - nothing to do.']
    assert r['pending'] == 0 and m.journal.entries == [] and bytes(m.d.db) == orig


def test_sync_apply_route_validation(srv):
    """The route rejects a missing source key, a non-list / non-string
    selection, and (with a non-empty selection) an unknown source key."""
    import server as servermod
    servermod.STATE['m'] = None
    servermod.STATE['m'] = fresh()
    code, r = req(srv, '/api/sync/apply', {'selected': []})
    assert code == 400 and 'missing source key' in r['error'], r
    code, r = req(srv, '/api/sync/apply', {'source': 'ahl', 'selected': 'c000'})
    assert code == 400 and 'selected must be a list' in r['error'], r
    code, r = req(srv, '/api/sync/apply', {'source': 'ahl', 'selected': [1]})
    assert code == 400 and 'selected must be a list' in r['error'], r
    code, r = req(srv, '/api/sync/apply', {'source': 'nope', 'selected': ['c000']})
    assert code == 400 and 'unknown sync source' in r['error'], r
    assert servermod.STATE['m'].journal.entries == []


def test_sync_preview_and_apply_guide_without_data(srv, linkfile, monkeypatch):
    """A registered source with no data: the preview and the apply both say
    what to do instead of failing, and nothing is written."""
    import server as servermod
    from sources import ahl as ahl_mod
    servermod.STATE['m'] = None
    servermod.STATE['m'] = fresh()
    monkeypatch.setattr(ahl_mod, 'load_ahl', lambda path=None: {})
    code, r = req(srv, '/api/sync/preview?source=ahl')
    assert code == 200 and r['ok'] is False and 'ahl_rosters.txt' in r['error'], r
    code, r = req(srv, '/api/sync/apply', {'source': 'ahl', 'selected': ['c000']})
    assert code == 200 and r['applied'] == 0 and r['failed'] and 'ahl_rosters.txt' in r['failed'][0], r
    assert r['pending'] == 0


def test_sync_apply_refuses_a_source_without_an_apply_path(srv, linkfile, monkeypatch):
    """A registered source the Sync page can preview but that has no apply
    path yet (a future source) is refused loudly: the preview works, the
    apply applies nothing and says why, and nothing is written."""
    import server as servermod
    import sources as sources_mod

    class Dummy(base.Source):
        key = 'dummy'
        league = 'dummy'
        name = 'Dummy Source'
        needs_network = False
        capabilities = {'rosters': True, 'lines': False, 'injuries': False, 'stats': False}

        def fetch_teams(self):
            return [base.SrcTeam(name='Club001', slug='Club001',
                                 roster=[base.SrcPlayer(name='Nobody Home', pos='RW', dob='1996-01-01')])]

        def changeset(self, m, teams=None):
            if teams is None:
                teams = self.fetch_teams()
            cs = base.ChangeSet(source='dummy', league='dummy')
            for t in teams:
                for p in t.roster:
                    cs.changes.append(base.Change('add', t.name, p.name, None, 'created on %s' % t.name))
                    cs.unmatched.append({'team': t.name, 'name': p.name, 'pos': p.pos, 'detail': 'test entry'})
            return cs

    servermod.STATE['m'] = None
    servermod.STATE['m'] = fresh()
    monkeypatch.setattr(sources_mod, 'REGISTRY', {**sources_mod.REGISTRY, 'dummy': Dummy})
    code, r = req(srv, '/api/sync/preview?source=dummy')
    assert code == 200 and r['ok'] and r['name'] == 'Dummy Source' and r['league'] == 'dummy', r
    assert r['changes'][0]['id'] == 'c000' and r['changes'][0]['kind'] == 'add'
    assert r['changes'][0]['actionable'] is True     # the default actionable kinds
    code, r = req(srv, '/api/sync/apply', {'source': 'dummy', 'selected': ['c000']})
    assert code == 200 and r['applied'] == 0, r
    assert 'Dummy Source' in r['failed'][0] and 'no apply path yet' in r['failed'][0]
    assert r['pending'] == 0


def test_links_routes_search_and_link_and_unlink(srv, linkfile):
    """The unmatched list's search box and the link / unlink routes (the
    store pointed at a temp file, never the repo's data/links.json)."""
    import server as servermod
    servermod.STATE['m'] = None
    m = fresh()
    servermod.STATE['m'] = m
    code, r = req(srv, '/api/links/search?source=ahl&q=skater07')
    assert code == 200 and len(r['players']) == 1, r
    p = r['players'][0]
    assert p['id'] == 6 and p['name'] == 'Test07 Skater07' and p['ovr'] == 76 and p['pos'] == 'LW'
    code, r = req(srv, '/api/links/search?source=ahl&q=')
    assert code == 200 and r['players'] == [], r
    code, r = req(srv, '/api/links/search?source=ahl&q=skater')
    assert code == 200 and 1 <= len(r['players']) <= 30, r
    code, r = req(srv, '/api/links/link', {'source': 'ahl', 'name': 'Zoe Newforward', 'link': 'Test45 Skater45'})
    assert code == 200 and r['linked'] and r['links'] == {'Zoe Newforward': 'Test45 Skater45'}, r
    code, r = req(srv, '/api/links/unlink', {'source': 'ahl', 'name': 'Zoe Newforward'})
    assert code == 200 and r['unlinked'] and r['links'] == {}, r
    code, r = req(srv, '/api/links/link', {'source': 'ahl', 'name': 'Zoe Newforward'})
    assert code == 400 and 'game player' in r['error'], r
    code, r = req(srv, '/api/links/unlink', {'name': 'Zoe Newforward'})
    assert code == 400 and 'source key' in r['error'], r


def test_sync_preview_route_dailyfaceoff_from_the_recorded_copy(srv, real_save):
    """The same generic preview serves Daily Faceoff (the recorded copy in
    data/dfo_cache.json; skipped on CI): stable ids in changeset order, the
    per-source actionable kinds (line / injury; the plan's add / remove / note changes are informational), and no writes."""
    import model
    import server as servermod
    from ops.sync_ops import ACTIONABLE_KINDS
    _dfo_source_or_skip()
    orig_saves = model.SAVES
    model.SAVES = os.path.dirname(real_save)
    try:
        servermod.STATE['m'] = None
        m = model.Model(os.path.basename(real_save))
        servermod.STATE['m'] = m
        code, r = req(srv, '/api/sync/preview?source=dailyfaceoff')
        assert code == 200 and r['ok'] is True and (r['source'], r['league']) == ('dailyfaceoff', 'nhl'), r
        assert [c['id'] for c in r['changes']] == ['c%03d' % i for i in range(len(r['changes']))]
        # the DFO changeset also carries the line plan's 'filled' / 'dropped' notes as informational
        # 'add' / 'remove' changes (sources/dailyfaceoff.py note_kind); only line and injury are actionable
        for c in r['changes']:
            assert c['kind'] in base.CHANGE_KINDS
            assert c['actionable'] == (c['kind'] in ACTIONABLE_KINDS['dailyfaceoff'])
        assert {c['kind'] for c in r['changes'] if c['actionable']} <= {'line', 'injury'}
        assert not any(c['actionable'] for c in r['changes'] if c['kind'] in ('add', 'remove', 'note'))
        assert isinstance(r['info'], dict)
        assert not m.edited and m.journal.entries == []
    finally:
        model.SAVES = orig_saves
