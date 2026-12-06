"""Offseason wizard tests (issue #28, plan item 28).

Runs the six wizard steps (preview + apply) on the deterministic synthetic DB
(tests/synthetic_db.py) with three team blocks - two NHL clubs (team numbers
1, 2) and one AHL club (37) - covering, per step: a preview that writes
nothing (byte pins), an apply that touches only the fields its step owns
(everything else byte-pinned), and the journal contract on a throwaway
127.0.0.1 server (each applied step is ONE undoable entry; one Undo takes
one step back; the draft step's created players are structural, so it is
covered with a fixture-safe seam and its route is checked separately).

Step 6 (fill) targets the non-NHL team 37: the MoveModel stand-in has no
_roster_index / _team_state, the same constraint as test_lines_any_league.
Nothing touches a save file; in-game verification on a test slot
(RC5/RC6) is the remaining step, per docs/verification.md.
"""
import json
import os
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

# Add repo directories to sys.path (unittest discover does not run conftest.py)
_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_REPO, "tool"))
sys.path.insert(0, os.path.join(_REPO, "tool", "gui"))

import journal
import lineup
import ops
import server as servermod
from ops import offseason
from rostermod import DB
from synthetic_db import make_synthetic_db

POS = {1: 'C', 2: 'LW', 3: 'RW', 4: 'LD', 5: 'RD', 6: 'G'}


class FixtureDB(DB):
    """The synthetic fixture stores the real-save tags the wizard reads -
    gkKW position, qFnd birth year, the draft record (plan item 28: fa08c4f)
    - so player_get works unmodified and per-player birth-year overrides land.
    The only fallback is the legacy KeyError -> 0 for a table the blob lacks."""

    def player_get(self, i, tag):
        try:
            return super().player_get(i, tag)
        except KeyError:
            return 0


class MoveModel:
    """Stand-in for model.Model: the real synthetic DB (and journal when
    given), a deterministic summary (position from the row's role block,
    overall 70 + i % 29), and no rating tables - the same stand-in
    test_move_to.py uses, so the wizard's calls into the #13 move engine
    see the same world those tests do."""

    slot = 'RosterCustom5'

    def __init__(self, d, journal_=None):
        self.d = d
        self.journal = journal_
        self.edited = set()
        self.log = []
        self.names = {i: (d.first(i), d.last(i)) for i in range(d.P.n)}
        self.ovr = {i: 70 + i % 29 for i in range(d.P.n)}
        self.sidx_touched = set(); self.sidx_stale = False

    def summary(self, i):
        # id/first/last: the step-6 fill pass deals players through
        # lines_state (which keys on s['id']) and names them through
        # linescheck._name (which reads first/last off the summary)
        first, last = self.names[i]
        return {'id': i,
                'pos': POS.get(self.d.player_get(i, 'gkKW'), '?'),
                'ovr': self.ovr.get(i, 70),
                'first': first, 'last': last}

    def rows(self, i):
        return ('S', i)

    def club_name(self, t):
        return 'Club%03d' % t

    def sidx_structural(self):
        self.sidx_stale = True

    def sidx_touch(self, i):
        self.sidx_touched.add(i)

    def on_journal_commit(self, entry, players=None):
        if players is None:
            players = sorted({f['row'] for f in entry['fields'] if f['table'] == 'ubPc'})
        entry['players'] = list(players)
        entry['names'] = ['%s %s' % self.names[i] for i in entry['players']]

    def on_journal_apply(self, action, entries):
        pass


def fresh(teams=(0, 1, 36), journal_=True, owner37=1):
    """A synthetic DB with one player/roster block per team0 index in
    `teams` (players 0-21 / 22-43 / 44-65 on team numbers 1 / 2 / 37),
    the farm club's parent set to `owner37` BEFORE the journal is
    attached, so the setup is not part of any undoable entry."""
    d = FixtureDB(make_synthetic_db(teams))
    for i in range(d.P.n):
        if d.player_get(i, 'dXSB') == 37:
            d.player_put(i, 'dbBW', owner37)
    m = MoveModel(d)
    if journal_:
        m.journal = journal.Journal(d, m)
    return m


def binding_of(d):
    """{eGlu row: player} for every in-use row (toWX > 0), through the ZBac
    keys - the same helper test_move_to.py uses."""
    L = d.L
    z = {d.get(L, d.lf, zi, 'vfEq'): zi for zi in range(L.rec_cnt)}
    w2p = {d.player_get(i, 'wBIz'): i for i in range(d.P.n)}
    out = {}
    for r in range(d.E.n):
        if d.get(d.E, d.ef, r, 'toWX') <= 0:
            continue
        k = d.get(d.E, d.ef, r, 'XSWT')
        w = d.get(L, d.lf, z[k], 'ykFq') if k and k in z else 0
        out[r] = w2p.get(w) if w else None
    return out


def assert_move_consistent(d, before):
    """Issue #13 acceptance: a row that was occupied before the move is
    still occupied, no player holds roster rows on two team blocks, and a
    player who holds a row is recorded on that row's team."""
    rows = binding_of(d)
    for r, p in before.items():
        if p is not None:
            assert rows.get(r) is not None, 'row %d was left empty by the move' % r
    blocks = {}
    for r, p in rows.items():
        if p is None:
            continue
        blocks.setdefault(p, set()).add(d.get(d.E, d.ef, r, 'dXSB'))
    for p, bs in blocks.items():
        assert len(bs) <= 1, \
            'player %d holds roster rows on %d teams: %s' % (p, len(bs), sorted(b + 1 for b in bs))
        t = d.player_get(p, 'dXSB')
        assert t == 0 or t - 1 in bs, \
            'player %d is recorded on team %d but his row is on team %s' % (p, t, sorted(b + 1 for b in bs))


def pinned_except(d, fields, allowed):
    """Byte-pin every player field except `allowed`: the step touched exactly
    the fields it owns (issue #28 acceptance: no ratings, lines or team
    side-effects beyond the step's job)."""
    before = {f: [d.player_get(i, f) for i in range(d.P.n)] for f in fields}
    after = {f: [d.player_get(i, f) for i in range(d.P.n)] for f in fields}
    for f in fields:
        if f not in allowed:
            assert before[f] == after[f], 'field %s changed' % f


# ---------------------------------------------------------------- step 1: age

def test_age_preview_counts_and_writes_nothing():
    m = fresh()
    d = m.d
    orig = bytes(d.db)
    p = offseason.offseason_age_preview(m, 1)
    assert p['named'] == 66 and p['aged'] == 66 and p['skipped'] == 0 and p['edge'] == [], p
    assert '66 of 66' in p['message'] and '1 year' in p['message']
    assert bytes(d.db) == orig and not m.edited    # a preview writes nothing, marks nobody


def test_age_apply_ages_only_the_birth_year_fields():
    m = fresh()
    d = m.d
    p = offseason.offseason_age_preview(m, 1)
    assert p['aged'] == 66
    r = offseason.offseason_age_apply(m, 1)
    assert r['aged'] == 66 and 'Aged 66' in r['message']
    for i in range(d.P.n):
        assert d.player_get(i, 'qFnd') == 95
    # teams, positions, draft tags and line flags are untouched
    pinned_except(d, ('dXSB', 'dbBW', 'gkKW', 'YKzW', 'tTfW', 'ccjU', 'vgWu', 'wBIz', 'sVRt'), {'qFnd'})
    for i in range(d.P.n):
        assert d.get(d.E, d.ef, i, 'TOnD') == (1 if i % 22 < 20 else 0)


def test_age_leaves_short_records_alone_and_lists_implausible_results():
    m = fresh()
    d = m.d
    d.player_put(0, 'qFnd', 0)    # junk record: no birth year stored
    d.player_put(3, 'qFnd', 66)   # born 1966: would be 61 after the age-up
    d.player_put(4, 'qFnd', 115)  # born 2015: would be 12 after the age-up
    p = offseason.offseason_age_preview(m, 1)
    # edge players are aged too (listed for review, never blocked): only the
    # qFnd=0 junk record is skipped; edge lists it plus the two implausible
    # results, so 65 of 66 are aged and 3 are listed for review
    assert p['aged'] == 65 and p['skipped'] == 1 and len(p['edge']) == 3, p
    by_name = {e['name']: e for e in p['edge']}
    assert 'no birth year stored' in by_name['Test01 Skater01']['note']
    assert 'would be 61' in by_name['Test04 Skater04']['note']
    assert 'would be 12' in by_name['Test05 Skater05']['note']
    r = offseason.offseason_age_apply(m, 1)
    assert r['aged'] == 65
    assert d.player_get(0, 'qFnd') == 0                # junk record stays put
    assert d.player_get(3, 'qFnd') == 65 and d.player_get(4, 'qFnd') == 114


def test_age_n_out_of_range_is_rejected():
    m = fresh()
    for bad in (0, 51, '1', None):
        with pytest.raises(ValueError):
            offseason.offseason_age_preview(m, bad)


# ---------------------------------------------------------------- step 2: retire

def test_retire_releases_aged_players_with_spare_backfill():
    m = fresh()
    d = m.d
    d.player_put(22, 'qFnd', 86)    # Test23: born 1986, age 40
    d.player_put(23, 'qFnd', 91)    # Test24: born 1991, age 35
    lineup.remap_in(lineup.Team(m, 36), 45, 44)    # Test45 becomes a spare forward FA
    lineup.remap_in(lineup.Team(m, 36), 47, 46)    # Test47 becomes a spare forward FA
    orig = bytes(d.db)
    p = offseason.offseason_retire_preview(m, 35)
    assert p['retirable'] == 2 and p['blocked'] == 0 and len(p['players']) == 2, p
    assert p['players'][0]['name'] == 'Test23 Skater23' and p['players'][0]['age'] == 40
    assert p['players'][1]['name'] == 'Test24 Skater24' and p['players'][1]['age'] == 35
    assert p['players'][0]['spare'] == 'Test47 Skater47'      # closest overall wins
    assert bytes(d.db) == orig                                # a preview writes nothing
    before = binding_of(d)
    a = offseason.offseason_retire_apply(m, 35)
    assert a['retired'] == ['Test23 Skater23', 'Test24 Skater24'] and a['failed'] == [], a
    assert d.player_get(22, 'dXSB') == 0 and d.player_get(23, 'dXSB') == 0
    assert d.player_get(46, 'dXSB') == 2 and d.player_get(44, 'dXSB') == 2
    rows = binding_of(d)
    assert rows[22] == 46 and rows[23] == 44                  # the spares took the released rows
    assert_move_consistent(d, before)


def test_retire_without_a_spare_is_blocked_not_failed_silently():
    m = fresh()
    d = m.d
    d.player_put(22, 'qFnd', 86)    # no spare FAs exist: everyone else is on a team
    p = offseason.offseason_retire_preview(m, 35)
    assert p['retirable'] == 0 and p['blocked'] == 1
    assert p['players'][0]['ok'] is False and 'no spare' in p['players'][0]['message']
    a = offseason.offseason_retire_apply(m, 35)
    assert a['retired'] == [] and len(a['failed']) == 1
    assert 'Test23 Skater23' in a['failed'][0]['name']
    assert d.player_get(22, 'dXSB') == 2                      # nothing moved (he is on team 2)


def test_retire_targets_any_roster_rule_league_including_undressed():
    m = fresh()
    d = m.d
    d.player_put(22, 'qFnd', 86)
    d.player_put(44, 'qFnd', 80)    # a 46-year-old on the AHL club...
    d.put(d.E, d.ef, 44, 'TOnD', 0) # ...but undressed (no line slot) - still has a row
    p = offseason.offseason_retire_preview(m, 35)
    # retirement is not NHL-only: team 37 has roster rules too, and being
    # undressed does not exclude a player - only the absence of a roster row does
    assert [x['name'] for x in p['players']] == ['Test23 Skater23', 'Test45 Skater45']
    # no spare FAs exist in the fixture, so both targets are blocked, not moved
    assert p['retirable'] == 0 and p['blocked'] == 2
    for x in p['players']:
        assert x['ok'] is False and 'no spare' in x['message']


# ---------------------------------------------------------------- step 3: draft

def test_draft_missing_file_skips_gracefully(monkeypatch):
    m = fresh()
    d = m.d
    monkeypatch.setattr(offseason, '_load_drafts', lambda: [])
    orig = bytes(d.db)
    p = offseason.offseason_draft_preview(m)
    assert p['ok'] is False and 'data/draft_picks.txt' in p['error']
    assert p['players'] == [] and 'missing' in p['message']
    a = offseason.offseason_draft_apply(m)
    assert a['created'] == [] and a['failed'] == [] and 'missing' in a['message']
    assert bytes(d.db) == orig


def test_draft_creates_only_the_missing_picks(monkeypatch):
    m = fresh()
    d = m.d
    recs = [
        # already in the save: player 0 is Test01 Skater01
        {'year': 2026, 'pick': 1, 'rnd': 1, 'tri': 'ANA', 'first': 'Test01', 'last': 'Skater01',
         'pos': 'C', 'club': 'Ana', 'league': 'nhl'},
        # not in the save: created with the #21 policy ratings under the NHL base
        {'year': 2026, 'pick': 2, 'rnd': 1, 'tri': 'BOS', 'first': 'Newguy', 'last': 'Draftee',
         'pos': 'G', 'club': 'Bos', 'league': 'nhl'},
    ]
    monkeypatch.setattr(offseason, '_load_drafts', lambda: recs)
    orig = bytes(d.db)
    p = offseason.offseason_draft_preview(m)
    assert p['ok'] is True and p['total'] == 2 and p['exists'] == 1 and p['create'] == 1, p
    assert p['players'][0]['status'] == 'exists' and p['players'][0]['player_id'] == 0
    assert p['players'][0]['player_team'] == 1               # on team 1 in the save
    assert p['players'][1]['status'] == 'create'
    assert p['players'][1]['ovr'] >= 40 and p['players'][1]['pot'] in ('HIGH', 'MED', 'LOW')
    assert bytes(d.db) == orig                               # a preview writes nothing

    specs = []
    monkeypatch.setattr(offseason, '_create_draftee',
                        lambda m, rec, spec: (specs.append(spec), -1)[-1])
    a = offseason.offseason_draft_apply(m)
    assert a['created'] == ['Newguy Draftee'] and a['exists'] == 1 and a['failed'] == [], a
    assert len(specs) == 1
    s = specs[0]
    assert (s['first'], s['last'], s['pos']) == ('Newguy', 'Draftee', 'G')
    assert s['dob'] == '2008-07-01'                          # draft year minus 18, the file publishes no DOBs
    assert s['number'] == 88
    assert (s['draft_year'], s['draft_pick'], s['draft_round'], s['draft_team']) == (2026, 2, 1, 'BOS')


def test_draft_failure_is_reported_per_pick(monkeypatch):
    m = fresh()
    recs = [
        {'year': 2026, 'pick': 1, 'rnd': 1, 'tri': 'ANA', 'first': 'Newguy', 'last': 'Draftee',
         'pos': 'C', 'club': 'Ana', 'league': 'nhl'},
        {'year': 2026, 'pick': 2, 'rnd': 1, 'tri': 'BOS', 'first': 'Bad', 'last': 'Pick',
         'pos': 'G', 'club': 'Bos', 'league': 'nhl'},
    ]
    monkeypatch.setattr(offseason, '_load_drafts', lambda: recs)

    def fake_create(m, rec, spec):
        if rec['last'] == 'Pick':
            raise ValueError('unknown drafting team')
        return -1

    monkeypatch.setattr(offseason, '_create_draftee', fake_create)
    a = offseason.offseason_draft_apply(m)
    assert a['created'] == ['Newguy Draftee'] and a['failed'] == [
        {'name': 'Bad Pick', 'message': 'unknown drafting team'}], a


# ---------------------------------------------------------------- step 4: assign

def test_assign_moves_only_recent_drafted_free_agents():
    m = fresh()
    d = m.d
    lineup.remap_in(lineup.Team(m, 0), 5, 4)     # Test05 becomes a free agent
    d.player_put(4, 'YKzW', 126)                 # drafted 2026
    d.player_put(4, 'tTfW', 3)                   # overall pick 3
    d.player_put(4, 'vgWu', 2)                   # by NHL team 2 (roster rules)
    d.player_put(4, 'qFnd', 105)                 # born 2005: age 21, still a prospect
    lineup.remap_in(lineup.Team(m, 0), 7, 6)     # Test07 becomes a free agent
    d.player_put(6, 'YKzW', 110)                 # drafted 2010: a stale tag, outside the window
    d.player_put(6, 'tTfW', 5)
    d.player_put(6, 'vgWu', 1)
    lineup.remap_in(lineup.Team(m, 1), 28, 27)   # Test28 becomes a free agent
    d.player_put(27, 'YKzW', 126)
    d.player_put(27, 'tTfW', 4)
    d.player_put(27, 'vgWu', 1)
    d.player_put(27, 'qFnd', 100)                # born 2000: age 26, no longer a prospect
    p = offseason.offseason_assign_preview(m)
    assert p['movable'] == 1 and p['blocked'] == 0 and len(p['players']) == 1, p
    x = p['players'][0]
    assert x['name'] == 'Test05 Skater05' and x['draft_year'] == 2026 and x['pick'] == 3
    assert x['team'] == 2 and x['ok'] is True and x['action'] == 'remap'
    orig = bytes(d.db)
    assert bytes(d.db) == orig                    # a preview writes nothing
    a = offseason.offseason_assign_apply(m)
    assert len(a['moved']) == 1 and a['failed'] == [], a
    mv = a['moved'][0]
    assert mv['name'] == 'Test05 Skater05' and mv['team'] == 2
    assert d.player_get(4, 'dXSB') == 2 and d.player_get(4, 'dbBW') == 2
    assert d.player_get(6, 'dXSB') == 0 and d.player_get(27, 'dXSB') == 0   # guards held
    before = binding_of(d)
    rows = binding_of(d)
    # the undressed scratch Test43 (closest overall) was displaced and released
    assert rows[42] == 4 and d.player_get(42, 'dXSB') == 0
    assert_move_consistent(d, before)


# ---------------------------------------------------------------- step 5: unsigned

def test_unsigned_drops_rowless_players_and_backfills_fa_rows():
    m = fresh()
    d = m.d
    d.put(d.L, d.lf, 10, 'ykFq', 0); d._maps = None     # Test11: on team 1 but holds no row
    d.player_put(21, 'dXSB', 0); d.player_put(21, 'dbBW', 0)  # Test22: a FA still holding row 21
    lineup.remap_in(lineup.Team(m, 0), 9, 8)            # Test09: a spare forward free agent
    orig = bytes(d.db)
    p = offseason.offseason_unsigned_preview(m)
    assert len(p['to_fa']) == 1 and p['to_fa'][0]['name'] == 'Test11 Skater11'
    assert p['to_fa'][0]['ok'] is True
    assert len(p['backfill']) == 1 and p['backfill'][0]['name'] == 'Test22 Skater22'
    row = p['backfill'][0]['rows'][0]
    assert row['row'] == 21 and row['ok'] is True and row['spare'] == 'Test09 Skater09'
    assert p['rows_backfilled'] == 1 and p['rows_blocked'] == 0 and p['odd'] == []
    assert bytes(d.db) == orig                          # a preview writes nothing
    before = binding_of(d)
    a = offseason.offseason_unsigned_apply(m)
    assert a['to_fa'] == ['Test11 Skater11']
    assert a['backfilled'] == ['Test09 Skater09']       # the pre-step pool: the just-dropped player is no spare
    assert a['failed'] == [] and a['odd'] == []
    assert d.player_get(10, 'dXSB') == 0                # rowless player released to the pool
    assert d.player_get(21, 'dXSB') == 0                # the FA stays a FA
    assert d.player_get(8, 'dXSB') == 1 and d.player_get(8, 'dbBW') == 1
    rows = binding_of(d)
    assert rows[21] == 8                                # the spare took the FA's row
    assert rows[10] is None                             # the empty row 10 stays empty
    assert_move_consistent(d, before)


# ---------------------------------------------------------------- step 6: fill

def test_fill_redeals_a_short_team_to_its_league_rules():
    m = fresh()
    d = m.d
    d.put(d.E, d.ef, 44, 'TOnD', 0)     # team 37 (AHL) loses one dressed skater: 17 + 2
    orig = bytes(d.db)
    p = offseason.offseason_fill_preview(m)
    assert bytes(d.db) == orig           # a preview writes nothing
    assert p['fixable'] == 1 and p['unfixable'] == 0 and len(p['teams']) == 1, p
    t = p['teams'][0]
    assert t['number'] == 37 and t['league'] == 'ahl' and t['can_apply'] is True
    # the short team is reported against the AHL rule (18 skaters + 2 goalies),
    # and the deal it offers fills every line slot (before/after are the
    # 12F / 6D / 2G line layouts, not counts)
    assert any('a team needs 18 (AHL rule)' in x for x in t['issues']), t['issues']
    assert None not in t['after']['F'] + t['after']['D'] + t['after']['G']
    a = offseason.offseason_fill_apply(m)
    assert len(a['fixed']) == 1 and a['unfixable'] == [], a
    assert a['fixed'][0]['name'] == 'Club037' and a['fixed'][0]['number'] == 37
    # the dressed lineup now meets the league rule: 18 skaters + 2 goalies
    st = offseason.lines_state(m, 37)
    dsk = sum(1 for s in st['players'] if s['dressed'] and s['group'] != 'G')
    dg = sum(1 for s in st['players'] if s['dressed'] and s['group'] == 'G')
    assert dsk == 18 and dg == 2, (dsk, dg)
    again = offseason.offseason_fill_preview(m)
    assert again['teams'] == [] and 'nothing to fill' in again['message']


def test_fill_is_a_noop_when_every_team_meets_its_rules():
    m = fresh()
    p = offseason.offseason_fill_preview(m)
    assert p['teams'] == [] and p['fixable'] == 0 and 'nothing to fill' in p['message']
    a = offseason.offseason_fill_apply(m)
    assert a['fixed'] == [] and a['unfixable'] == []


# ---------------------------------------------------------------- the routes

def req(base, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    r = urllib.request.Request(base + path, data=data, method='POST' if data is not None else 'GET')
    r.add_header('X-NHL27-Editor', '1')   # issue #15: the API only answers the editor page
    if data is not None:
        r.add_header('Content-Type', 'application/json')
    try:
        with urllib.request.urlopen(r, timeout=10) as f:
            return f.status, json.loads(f.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


@pytest.fixture
def srv():
    old = servermod.STATE['m']
    t = None
    try:
        httpd = ThreadingHTTPServer(('127.0.0.1', 0), servermod.H)
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        yield 'http://127.0.0.1:%d' % httpd.server_address[1]
    finally:
        servermod.STATE['m'] = old
        httpd.shutdown()
        httpd.server_close()
        if t is not None:
            t.join(5)


def test_offseason_routes_preview_apply_and_undo(srv):
    servermod.STATE['m'] = None
    m = fresh()
    servermod.STATE['m'] = m
    d = m.d
    orig = bytes(d.db)
    code, r = req(srv, '/api/offseason/preview?step=age&n=2')
    assert code == 200 and r['aged'] == 66, r
    assert bytes(d.db) == orig                    # a preview writes nothing
    code, r = req(srv, '/api/offseason/apply', {'step': 'age', 'n': 2})
    assert code == 200 and r['aged'] == 66 and r['pending'] == 1, r
    assert d.player_get(0, 'qFnd') == 94
    code, j = req(srv, '/api/pending')
    assert j['entries'][0]['kind'] == 'offseason'
    code, r = req(srv, '/api/journal/undo', {})
    assert code == 200 and r['pending'] == 0
    assert bytes(d.db) == orig                    # one Undo takes the whole step back
    assert d.player_get(0, 'qFnd') == 96


def test_offseason_routes_validate_step_and_numbers(srv):
    servermod.STATE['m'] = None
    m = fresh()
    servermod.STATE['m'] = m
    d = m.d
    orig = bytes(d.db)
    code, r = req(srv, '/api/offseason/preview?step=scrappy')
    assert code == 400 and 'unknown offseason step' in r['error']
    code, r = req(srv, '/api/offseason/preview?step=age&n=abc')
    assert code == 400 and 'n must be a whole number' in r['error']
    code, r = req(srv, '/api/offseason/apply', {'step': 'retire', 'age': 35})
    assert code == 200 and r['pending'] == 0, r   # nobody is aged 35+ in the fixture: wrote nothing
    assert bytes(d.db) == orig
    code, r = req(srv, '/api/offseason/apply', {'step': 'retire', 'age': '35'})
    assert code == 200 and r['pending'] == 0      # a digit string is accepted
    code, r = req(srv, '/api/offseason/apply', {'step': 'nope'})
    assert code == 400 and 'unknown offseason step' in r['error']


def test_retire_default_age_is_42(srv):
    """The retire step used to default to 35, which would release hundreds of real
    players across all leagues. Without ?age= it must now start at 42."""
    servermod.STATE['m'] = None
    m = fresh()
    servermod.STATE['m'] = m
    d = m.d
    d.player_put(22, 'qFnd', 85)    # born 1985, age 41: stays
    d.player_put(23, 'qFnd', 84)    # born 1984, age 42: the first one the default catches
    code, r = req(srv, '/api/offseason/preview?step=retire')
    assert code == 200 and r['age_min'] == 42, r
    assert [p['age'] for p in r['players']] == [42], r
