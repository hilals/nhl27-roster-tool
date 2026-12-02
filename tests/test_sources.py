"""Sync source plugins (issue #17) - offline tests.

No network anywhere: the Daily Faceoff tests use the recorded copy in
data/dfo_cache.json (gitignored, local only) and skip when it is absent,
as on CI; the real-save tests follow the NHL27_TEST_SAVE convention of
test_real_save.py (a tmp copy, in-memory only, Main slot refused).
"""
import os

import pytest

import dfo_match
import model
import sync
from sources import ahl as ahl_mod
from sources import base
from sources import dailyfaceoff as dfo_mod
from sources import get_source, manual_csv, sources

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _dfo_source_or_skip():
    """A DailyFaceoffSource whose CACHE resolves to the recorded copy, or skip (CI machines)."""
    if not os.path.isfile(dfo_mod.CACHE):
        pytest.skip('data/dfo_cache.json not present (recorded Daily Faceoff copy, gitignored)')
    return dfo_mod.DailyFaceoffSource()


def test_registry_has_all_sources():
    reg = sources()
    # the two built-in sources plus the manual league files (issue #22)
    assert set(reg) == {'dailyfaceoff', 'ahl'} | set(manual_csv.MANUAL_LEAGUES)
    assert get_source('dailyfaceoff') is dfo_mod.DailyFaceoffSource
    assert get_source('ahl') is ahl_mod.AhlSource
    for key, cls in manual_csv.SOURCES.items():
        assert get_source(key) is cls
    with pytest.raises(KeyError):
        get_source('nope')


def test_sources_declare_their_capabilities():
    d = get_source('dailyfaceoff')
    assert (d.league, d.needs_network) == ('nhl', True)
    assert d.capabilities == {'rosters': True, 'lines': True, 'injuries': True, 'stats': False}
    a = get_source('ahl')
    assert (a.league, a.needs_network) == ('ahl', False)
    assert a.capabilities == {'rosters': True, 'lines': False, 'injuries': False, 'stats': False}
    e = get_source('echl')     # the manual league files: offline, rosters only
    assert (e.league, e.needs_network) == ('echl', False)
    assert e.capabilities == {'rosters': True, 'lines': False, 'injuries': False, 'stats': False}


def test_shared_matcher_is_reexported_not_copied():
    assert base.Matcher is dfo_match.Matcher
    assert base.norm is dfo_match.norm


def test_sources_carry_human_labels_and_preview_info():
    # issue #20: the Sync page is driven by the registry - every source
    # announces itself with a label and an (optional) preview info dict
    assert get_source('dailyfaceoff').name == 'Daily Faceoff'
    assert get_source('ahl').name == 'AHL rosters (static file)'
    assert get_source('echl').name == 'ECHL rosters (manual CSV)'
    assert base.Source().preview_info() == {}
    assert get_source('echl')().preview_info() == {}


def test_norm_handles_accents_and_punctuation():
    assert dfo_match.norm('Rémy') == 'remy'
    assert dfo_match.norm("O'Neill") == 'oneill'
    assert dfo_match.norm('  M. McDavid  ') == 'mmcdavid'
    assert dfo_match.norm('') == ''


def test_src_shapes_have_documented_defaults():
    p = base.SrcPlayer(name='A B', pos='C')
    assert (p.shoots, p.dob, p.stats, p.ratings, p.extra) == ('', '', {}, {}, {})
    t = base.SrcTeam(name='X', tri='ANA')
    assert (t.slug, t.roster, t.lines, t.injuries) == ('', [], None, [])
    c = base.Change('line', 'NYR', 'A B', 3, 'slot: - -> A B')
    assert (c.kind, c.team, c.player, c.player_id, c.detail) == ('line', 'NYR', 'A B', 3, 'slot: - -> A B')
    cs = base.ChangeSet(source='dailyfaceoff', league='nhl')
    assert (cs.as_of, cs.changes, cs.unmatched) == ('', [], [])
    assert set(base.CHANGE_KINDS) == {'add', 'move', 'remove', 'line', 'injury', 'note'}


def test_source_base_requires_implementations():
    s = base.Source()
    for fn in (s.fetch_teams, lambda: s.fetch_player('x'), lambda: s.changeset(None)):
        with pytest.raises(NotImplementedError):
            fn()


def test_dailyfaceoff_fetch_teams_offline():
    src = _dfo_source_or_skip()
    teams = src.fetch_teams(refresh=False)
    assert {t.tri for t in teams} == set(sync.TRI_TEAM0)
    for t in teams:
        assert t.name and t.slug == t.tri and t.roster
        for p in t.roster:
            assert p.name and 'group' in p.extra and 'injury' in p.extra
        marked = {p.name for p in t.roster if (p.extra['group'] == 'ir' and p.extra['injury'] != 'dtd') or p.extra['injury'] in dfo_mod.OUT}
        assert set(t.injuries) == marked


def test_dailyfaceoff_fetch_player_offline():
    src = _dfo_source_or_skip()
    want = src.fetch_teams(refresh=False)[0].roster[0].name
    p = src.fetch_player(want)
    assert p is not None and p.name == want
    assert src.fetch_player('No Such Player Xyz') is None


def test_dailyfaceoff_changeset_offline_and_readonly(real_save):
    """plan_all structural invariants on a real save, and the changeset must write nothing."""
    _dfo_source_or_skip()
    orig_saves = model.SAVES
    model.SAVES = os.path.dirname(real_save)
    try:
        m = model.Model(os.path.basename(real_save))
        data, info = dfo_mod.fetch_all(refresh=False)
        assert info['source'] == 'saved'
        plans = dfo_mod.plan_all(m, data)
        assert set(plans) == set(sync.TRI_TEAM0)
        ok = [p for p in plans.values() if p['status'] == 'ok']
        assert ok, 'no team planned ok - the save or the recorded copy looks wrong'
        for p in ok:
            assert len(p['F']) == 12 and len(set(p['F'])) == 12, p['tri']
            assert len(p['D']) == 6 and len(set(p['D'])) == 6, p['tri']
            assert len(p['G']) == 2 and len(set(p['G'])) == 2, p['tri']
            assert set(p['notes']) == {'injured', 'missing', 'filled', 'kept_injured', 'dropped'}, p['tri']
            for key, n in (('PP1', 5), ('PP2', 5), ('PK1', 4), ('PK2', 4)):
                if key in p.get('special', {}):
                    assert len(p['special'][key]) == n, (p['tri'], key)
        cs = dfo_mod.DailyFaceoffSource().changeset(m)
        assert (cs.source, cs.league) == ('dailyfaceoff', 'nhl')
        assert cs.changes and all(c.kind in base.CHANGE_KINDS for c in cs.changes)
        assert not m.edited and not m.log, 'the changeset must be read-only'
    finally:
        model.SAVES = orig_saves


def test_ahl_source_from_static_file():
    if not os.path.isfile(os.path.join(REPO_ROOT, 'data', 'ahl_rosters.txt')):
        pytest.skip('data/ahl_rosters.txt not present (local static data)')
    src = ahl_mod.AhlSource()
    teams = src.fetch_teams()
    assert teams
    for t in teams:
        assert t.name and t.slug == t.name and t.tri == '' and t.roster
        for p in t.roster:
            assert p.name and p.pos and len(p.dob) == 10
    first = teams[0].roster[0].name
    p = src.fetch_player(first)
    assert p is not None and p.name == first
    assert src.fetch_player('No Such Player Xyz') is None
    # issue #19: the changeset now exists (pure core in sources/ahl_sync); it
    # needs a model, so the shape-only degradation test below covers the
    # no-data case and the scenario tests live in test_ahl_sync.py


def test_ahl_changeset_degrades_gracefully_without_data():
    """No data/ahl_rosters.txt -> fetch_teams() is empty -> an empty change set,
    not an error (the GUI shows what to do instead of failing)."""
    if os.path.isfile(os.path.join(REPO_ROOT, 'data', 'ahl_rosters.txt')):
        pytest.skip('data/ahl_rosters.txt present locally - the no-file path cannot be exercised')
    src = ahl_mod.AhlSource()
    cs = src.changeset(None)
    assert (cs.source, cs.league, cs.changes, cs.unmatched) == ('ahl', 'ahl', [], [])
