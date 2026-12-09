"""Roster patch export/import tests (plan item 26, issue #26).

Part 1 runs the pure matching/validation logic (no game data, no network) on a
hand-built fake model: _validate_patch, _resolve and preview_patch, covering
the conflict cases the issue's acceptance criteria call for (not found,
ambiguous, team differs, already exists, not on a roster). Part 2 is the issue
acceptance test - a patch made on one save previews and applies cleanly to
another save with the same players, reports conflicts otherwise, and carries no
portraits or EA ratings - and only runs when NHL27_TEST_SAVE points at a test
slot (the conftest fixture refuses the Main slot and hands out a copy).
"""
import json
import os

import pytest

import model
import ops


# ---- part 1: pure matching/validation, on a fake model (no game)

class _FakeDB:
    class P:
        def __init__(self, n):
            self.n = n
    E = object()
    ef = object()

    def __init__(self, players):
        self.P = _FakeDB.P(len(players))
        self._p = players
        self._rows = {p['i']: [p['i']] for p in players if p.get('on_roster')}

    def player_get(self, i, field):
        p = self._p[i]
        if field == 'qFnd':
            return p['birth_year'] - 1900
        if field == 'dXSB':
            return p.get('dXSB', 0)
        return 0

    def get(self, T, f, r, col):
        return 1  # every roster row the fake returns is occupied

    def in_use(self, r):                  # rostermod.DB.in_use; the fake has no row whose toWX is 0
        return self.get(None, None, r, 'toWX') > 0

    def roster_row(self, i, team0=None):     # same signature as rostermod.DB.roster_row
        return self._rows.get(i, [])


class FakePatchModel:
    """Just enough of model.Model for ops._resolve / preview_patch: names, birth
    years, teams and roster membership. No rating tables, no edits - those only
    exist on a real save (part 2)."""

    slot = 'RosterCustom5'

    def __init__(self, players):
        self.d = _FakeDB(players)
        self.names = [(p['first'], p['last']) for p in players]
        self._p = {p['i']: p for p in players}

    def team_tri(self, i):
        p = self._p[i]
        return p.get('team', '')

    def summary(self, i):
        p = self._p[i]
        return {'team': p.get('team', ''), 'pos': p.get('pos', 'C'), 'ovr': p.get('ovr', 80)}


def _mp(*specs):
    """Build a FakePatchModel from (first, last, birth_year, **kw) tuples."""
    players = []
    for i, s in enumerate(specs):
        d = {'i': i, 'first': s[0], 'last': s[1], 'birth_year': s[2]}
        d.update(s[3] if len(s) > 3 else {})
        players.append(d)
    return FakePatchModel(players)


def test_validate_patch_accepts_dict_list_and_json_string():
    rec = {'op': 'edit', 'name': {'first': 'A', 'last': 'B'}, 'changes': {'ovr': 90}}
    assert ops._validate_patch([rec])[0]['op'] == 'edit'
    assert ops._validate_patch({'format': ops.PATCH_FORMAT, 'players': [rec]})[0]['op'] == 'edit'
    assert ops._validate_patch({'players': [rec]})[0]['op'] == 'edit'  # a dict with no format field
    assert ops._validate_patch(json.dumps({'players': [rec]}))[0]['op'] == 'edit'
    assert ops._validate_patch(json.dumps([rec]))[0]['op'] == 'edit'


def test_validate_patch_rejects_bad_format():
    with pytest.raises(ValueError):
        ops._validate_patch({'format': 'other/9', 'players': []})
    with pytest.raises(ValueError):
        ops._validate_patch({'players': 'nope'})
    with pytest.raises(ValueError):
        ops._validate_patch([{'op': 'teleport', 'name': {'first': 'A', 'last': 'B'}}])
    with pytest.raises(ValueError):
        ops._validate_patch([{'op': 'edit', 'name': {'first': 'A'}}])  # missing last


def test_resolve_edit_ok_and_team_differs_warning():
    m = _mp(('Connor', 'McDavid', 1997, {'team': 'EDM'}), ('Nathan', 'MacKinnon', 1995, {'team': 'COL'}))
    # same team as the patch -> no warning
    p = {'players': [{'op': 'edit', 'name': {'first': 'Connor', 'last': 'McDavid'}, 'birth_year': 1997, 'team': 'EDM'}]}
    out = ops.preview_patch(m, p)['records'][0]
    assert out['status'] == 'ok' and out['warnings'] == []
    # patch says WPG but the player is on EDM here -> a soft warning, still ok
    p['players'][0]['team'] = 'WPG'
    out = ops.preview_patch(m, p)['records'][0]
    assert out['status'] == 'ok' and out['warnings'] and 'EDM' in out['warnings'][0]


def test_resolve_not_found_and_ambiguous():
    m = _mp(('Connor', 'McDavid', 1997, {'team': 'EDM'}), ('Connor', 'McDavid', 2001, {'team': 'WPG'}))
    p = {'players': [{'op': 'edit', 'name': {'first': 'Connor', 'last': 'McDavid'}, 'birth_year': 2005, 'team': 'EDM'}]}
    out = ops.preview_patch(m, p)['records'][0]
    assert out['status'] == 'conflict' and 'not found' in out['reason']
    # two players share the name and the patch gives no birth year -> ambiguous
    p = {'players': [{'op': 'edit', 'name': {'first': 'Connor', 'last': 'McDavid'}, 'team': 'EDM'}]}
    out = ops.preview_patch(m, p)['records'][0]
    assert out['status'] == 'conflict' and '2 players match' in out['reason'] and len(out['matches']) == 2
    # the birth year disambiguates to the 1997 one
    p = {'players': [{'op': 'edit', 'name': {'first': 'Connor', 'last': 'McDavid'}, 'birth_year': 1997, 'team': 'EDM'}]}
    out = ops.preview_patch(m, p)['records'][0]
    assert out['status'] == 'ok'


def test_resolve_create_conflict_and_ok():
    m = _mp(('Connor', 'McDavid', 1997, {'team': 'EDM'}))
    out = ops.preview_patch(m, {'players': [{'op': 'create', 'name': {'first': 'Connor', 'last': 'McDavid'}, 'birth_year': 1997, 'spec': {}}]})['records'][0]
    assert out['status'] == 'conflict' and 'already exists' in out['reason']
    out = ops.preview_patch(m, {'players': [{'op': 'create', 'name': {'first': 'Zed', 'last': 'Newman'}, 'birth_year': 2000, 'spec': {}}]})['records'][0]
    assert out['status'] == 'ok' and 'free agent' in out['reason']


def test_resolve_release_requires_a_roster():
    on = _mp(('Alex', 'Out', 1995, {'team': 'EDM', 'dXSB': 32, 'on_roster': True}),
             ('Free', 'Agent', 1990, {'team': '', 'dXSB': 0}))
    rec = {'op': 'release', 'name': {'first': 'Alex', 'last': 'Out'}, 'birth_year': 1995, 'team': 'EDM'}
    out = ops.preview_patch(on, {'players': [rec]})['records'][0]
    assert out['status'] == 'ok'
    # a player who is a free agent here has no roster row to release
    rec = {'op': 'release', 'name': {'first': 'Free', 'last': 'Agent'}, 'birth_year': 1990}
    out = ops.preview_patch(on, {'players': [rec]})['records'][0]
    assert out['status'] == 'conflict' and 'roster' in out['reason']


# ---- part 2: the issue acceptance test on a real (test-slot) save


def _load_copy(real_save, dest):
    import shutil
    shutil.copytree(real_save, dest, dirs_exist_ok=True)
    return dest


def test_export_preview_apply_roundtrip(real_save, tmp_path, monkeypatch):
    """A patch made on one save previews and applies cleanly to another save with
    the same players, and the patch file carries no portraits, offsets or EA
    ratings the user did not create."""
    monkeypatch.setattr(model, 'SAVES', str(tmp_path))
    import shutil
    a_path = tmp_path / 'A'; b_path = tmp_path / 'B'
    shutil.copytree(real_save, str(a_path)); shutil.copytree(real_save, str(b_path))
    a = model.Model('A'); b = model.Model('B')

    # make a card change on A for a skater who has a rating row
    target = None
    for i in range(a.d.P.rec_cnt):
        if a.rows(i)[0] == 'S':
            target = i
            break
    assert target is not None
    kind, r = a.rows(target)
    cols = model.eaattr.SKATER
    a.journal.begin('edit', 'edit')
    a.edit(target, {'ovr': 99, 'role': 1, 'pot': 'HIGH', 'attrs': {sorted(cols)[0]: 95}})
    a.journal.commit(label='edit %s' % ops._label(a, target), players=[target])

    # and create a brand-new free agent on A (a player the other save does not have)
    a.journal.begin('create')
    newp, msg = ops.create_free_agent(a, {'first': 'Zed', 'last': 'Patchman', 'pos': 'C',
                                          'dob': '1998-01-01', 'number': 99, 'ovr': 85, 'role': 3, 'pot': 'MED'})
    a.journal.commit(label=msg, players=[newp])

    patch = ops.export_patch(a)
    doc = json.loads(json.dumps(patch))  # must be JSON-safe
    assert doc['format'] == ops.PATCH_FORMAT
    recs = {json.dumps(x['name'], sort_keys=True): x for x in doc['players']}
    tname = json.dumps({'first': a.names[target][0], 'last': a.names[target][1]}, sort_keys=True)
    assert tname in recs, 'the edited player is in the patch'
    er = recs[tname]
    assert er['op'] == 'edit'
    assert er['changes'].get('ovr') == 99 and er['changes'].get('role') == 1
    assert er['changes'].get('attrs') and list(er['changes']['attrs'])[0] == sorted(cols)[0]
    # pot is exported only if it actually changed; if present it is the value we set
    if 'pot' in er['changes']:
        assert er['changes']['pot'] == 'HIGH'
    # the created player is a create record whose spec can rebuild him (the tool
    # may reassign the requested number, so the spec carries the assigned one)
    cr = recs[json.dumps({'first': 'Zed', 'last': 'Patchman'}, sort_keys=True)]
    assert cr['op'] == 'create' and cr['spec']['pos'] == 'C' and cr['spec']['ovr'] == 85
    assert cr['spec']['number'] == a.d.player_get(newp, 'sVRt')
    # no raw DB plumbing leaked into the patch
    flat = json.dumps(doc)
    for banned in ('"off"', '"table"', '"row"', '.dds', 'wBIz'):
        assert banned not in flat, 'patch must not carry DB offsets/rows/portraits: %s' % banned

    # B is the same save with none of the change: the patch must preview clean
    pv = ops.preview_patch(b, patch)
    assert pv['conflicts'] == 0 and pv['ok'] == len(patch['players'])
    res = ops.apply_patch(b, patch)
    assert res['skipped'] == [] and len(res['applied']) == len(patch['players'])
    # the target player on B now matches the change A made
    j = None
    for i in range(b.d.P.rec_cnt):
        if b.names[i] == a.names[target]:
            j = i
            break
    assert j is not None
    assert b.detail(j)['ovr'] == 99
    assert b.detail(j)['attrs'][sorted(cols)[0]] == 95
    # the player A created now exists on B (as a free agent)
    zed = [i for i in range(b.d.P.rec_cnt) if b.names[i] == ('Zed', 'Patchman')]
    assert zed, 'the patch created the new player on B'
    assert b.d.player_get(zed[0], 'dXSB') == 0
    assert b.d.player_get(zed[0], 'sVRt') == a.d.player_get(newp, 'sVRt')  # the number round-trips


def test_patch_reports_conflicts_on_a_save_missing_the_player(real_save, tmp_path, monkeypatch):
    """A patch whose player does not exist on the target save is a conflict, not a
    silent skip or a crash."""
    monkeypatch.setattr(model, 'SAVES', str(tmp_path))
    import shutil
    a_path = tmp_path / 'A'; b_path = tmp_path / 'B'
    shutil.copytree(real_save, str(a_path)); shutil.copytree(real_save, str(b_path))
    a = model.Model('A'); b = model.Model('B')
    # edit a player on A, then hand B a patch for a name nobody has
    patch = {'format': ops.PATCH_FORMAT, 'players': [
        {'op': 'edit', 'name': {'first': 'Nobody', 'last': 'Missing'}, 'birth_year': 1990, 'changes': {'ovr': 80}}]}
    pv = ops.preview_patch(b, patch)
    assert pv['ok'] == 0 and pv['conflicts'] == 1
    rec = pv['records'][0]
    assert rec['status'] == 'conflict' and 'not found' in rec['reason']
    res = ops.apply_patch(b, patch)
    assert res['applied'] == [] and res['skipped'][0]['reason'] == 'player not found on this save'
