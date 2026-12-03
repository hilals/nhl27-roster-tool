"""League-wide lines check + repair tests (issue #11, plan item 11).

Covers ops.lines_check / lines_repair_preview / lines_repair on the
deterministic synthetic DB (tests/synthetic_db.py) and the
/api/lines/check + /api/lines/repair routes on a throwaway 127.0.0.1
server: a clean league, a team with no goalie on the lines, too few
dressed players, a player on the lines who left the team, the same
player in two or more line slots, an empty roster row (info only, no
auto-repair offered), the rule-less "unknown" league (info-only report,
no repair offered or accepted), the repair fixing exactly what the
check flagged (re-check clean where the re-deal can fix it, preview
matches apply), the route 400s and the single journal entry the apply
leaves behind, and a full-league check timing in under 10 s. Nothing
touches a save file; in-game verification on a test slot (RC5/RC6) is
the remaining step, per docs/verification.md.
"""
import os
import sys
import time

import pytest

# Add repo directories to sys.path (like test_lines_any_league.py, in case
# this file is collected without its sibling first)
_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_REPO, "tool"))
sys.path.insert(0, os.path.join(_REPO, "tool", "gui"))

import journal
import leagues
import ops
import server as servermod
from synthetic_db import KEY_ID0, make_synthetic_db

# Reuse the #10 harness: the fixture DB with its gkKW/qFnd stubs, the
# LinesModel stand-in, the five-team fresh() fixture, the req() helper
# and the srv fixture (a throwaway 127.0.0.1 server around servermod).
from test_lines_any_league import FixtureDB, LinesModel, fresh, req, srv


def one(journal_=False):
    """The fixture reduced to a single NHL team (number 1) so a mutation
    cannot leak into another team's report."""
    m = LinesModel(FixtureDB(make_synthetic_db(teams=(0,))))
    if journal_:
        m.journal = journal.Journal(m.d, m)
    return m


def kinds(team):
    return {i['kind'] for i in team['issues']}


def team_of(report, number):
    t = next((t for t in report['teams'] if t['number'] == number), None)
    assert t is not None, (number, report['teams'])
    return t


# ---- the report itself

def test_clean_leagues_report_no_issues():
    m = fresh()
    # fresh() holds team numbers 1+2 (NHL), 37 (AHL), 69 (ECHL) and 99 (OHL)
    for key, n in (('nhl', 2), ('ahl', 1), ('echl', 1), ('ohl', 1)):
        r = ops.lines_check(m, key)
        assert r['league'] == key and r['line_editable'] is True, key
        assert r['teams_checked'] == n and r['with_issues'] == 0, (key, r)
        for t in r['teams']:
            assert t['ok'] and t['issues'] == [] and t['repair_offered'] is False
    r = ops.lines_check(m, 'unknown')   # no fixture team sits in the read-only bucket
    assert r['line_editable'] is False and r['teams_checked'] == 0
    with pytest.raises(ValueError, match='unknown league key'):
        ops.lines_check(m, 'bogus')


def test_no_goalie_on_the_lines_is_flagged_and_repaired():
    m = one()
    for r in (18, 19):
        m.d.put(m.d.E, m.d.ef, r, 'TOnD', 0)   # both goalies scratched: nobody dresses in a goalie slot
    t = team_of(ops.lines_check(m, 'nhl'), 1)
    assert kinds(t) == {'undressed', 'missing_goalie', 'dressed_goalies'}
    assert t['repair_offered'] is True
    pv = ops.lines_repair_preview(m, 1)
    assert pv['can_apply'] is True and len(pv['fixes']) == len(pv['issues'])
    r = ops.lines_repair(m, 1)
    assert r['backup'] and len(r['backup']) == len(bytes(m.d.db))   # in-memory backup for the journal-less caller
    assert ops.lines_check(m, 'nhl')['with_issues'] == 0   # the re-deal re-dressed both goalies


@pytest.mark.parametrize('with_journal', [True, False])
def test_a_refused_lineup_leaves_the_roster_exactly_as_it_was(monkeypatch, with_journal):
    """Two failed Fix lines on OTT (shipped roster) left 300 changed fields in the open roster. set_lines now
    writes, checks, and puts every byte back when the check fails; the journal keeps no entry for it."""
    import lineup
    m = one(journal_=with_journal)
    st = ops.lines_state(m, 1)['default']
    F, D = list(st['F']), list(st['D'])
    F[0], F[1] = F[1], F[0]                                   # a real change, so set_lineup writes something
    before = bytes(m.d.db)
    monkeypatch.setattr(lineup, 'check_team', lambda m_, t: ['column XvAa held 2x', '19 dressed rows'])
    if with_journal: m.journal.begin('lines')
    with pytest.raises(ValueError) as e:
        ops.set_lines(m, 1, F, D, st['G'])
    assert str(e.value) == ('the new lines would leave line spots mixed up: Line 1 left wing is held by 2 players; '
                            '19 players would be dressed instead of 20')
    assert bytes(m.d.db) == before
    if with_journal: assert m.journal.commit() is None          # nothing left to record


def test_fix_lines_failure_says_nothing_changed(monkeypatch):
    m = one()
    monkeypatch.setattr(ops.players, 'set_lines', lambda *a, **k: (_ for _ in ()).throw(ValueError('its line spots are mixed up')))
    r = ops.autofix(m, '1')
    assert r['fixed'] == [] and r['message'] == "Couldn't fix the lines of 1, so nothing was changed: its line spots are mixed up"


def test_roster_key_0_is_a_player_not_an_empty_row():
    """In the NHL 27 saves Jordan Staal (player 0) holds the roster row with ZBac key 0. The check read key 0 as
    'no player': it reported him without a roster spot, his row as empty and one skater too few dressed."""
    m = one()
    m.d.put(m.d.E, m.d.ef, 0, 'XSWT', 0)       # roster row 0 now carries key 0 ...
    m.d.put(m.d.L, m.d.lf, 0, 'vfEq', 0)       # ... which the first ZBac row binds to player 0, as in the real saves
    assert ops.lines_check(m, 'nhl')['with_issues'] == 0


def test_too_few_dressed_is_flagged_and_repaired():
    m = one()
    for r in range(4):
        m.d.put(m.d.E, m.d.ef, r, 'TOnD', 0)   # scratch four forwards
    t = team_of(ops.lines_check(m, 'nhl'), 1)
    sk = next(i for i in t['issues'] if i['kind'] == 'dressed_skaters')
    assert sk['message'] == '14 skaters dressed for games, but a team needs 18.'
    assert t['advice'].startswith('Repair lines re-deals')
    assert t['repair_offered'] is True
    assert ops.lines_repair_preview(m, 1)['can_apply'] is True
    ops.lines_repair(m, 1)
    assert ops.lines_check(m, 'nhl')['with_issues'] == 0


def test_player_on_lines_who_left_the_team():
    m = one()
    m.d.player_put(5, 'dXSB', 2)   # row 5 still points at him, but the record says team 2
    t = team_of(ops.lines_check(m, 'nhl'), 1)
    assert kinds(t) == {'left_team', 'dressed_skaters'}   # his dressed row is now short one skater
    lt = next(i for i in t['issues'] if i['kind'] == 'left_team')['message']
    assert 'Test06 Skater06' in lt and 'no longer on the team' in lt
    assert t['repair_offered'] is True
    ops.lines_repair(m, 1)
    # the re-deal drops the player who left and backfills his slot from the
    # bench (a scratch centre dresses), so team 1 is clean. The player now
    # sits on team 2 without a row there, which the report flags on that
    # team - a roster problem, out of reach of team 1's lines re-deal.
    rep = ops.lines_check(m, 'nhl')
    assert team_of(rep, 1)['ok'] is True
    assert 'norow' in kinds(team_of(rep, 2))


def test_same_player_in_two_or_more_slots():
    m = one()
    m.d.put(m.d.E, m.d.ef, 1, 'XSWT', KEY_ID0)   # row 1 now also holds the player of row 0
    t = team_of(ops.lines_check(m, 'nhl'), 1)
    assert kinds(t) == {'duplicate', 'norow', 'dressed_skaters'}
    assert t['repair_offered'] is True
    # a lines re-deal cannot fix the duplicate on its own: the duplicated
    # player holds two rows, so no deal can assign him a single one, and
    # the team's row-less player takes his place on the guess. The preview
    # says exactly why, and the apply is refused without writing anything.
    pv = ops.lines_repair_preview(m, 1)
    assert pv['can_apply'] is False and 'no unique roster row' in pv['apply_error']
    before = bytes(m.d.db)
    with pytest.raises(ValueError, match='no unique roster row'):
        ops.lines_repair(m, 1)
    assert bytes(m.d.db) == before
    assert ops.lines_check(m, 'nhl')['with_issues'] == 1


def test_empty_roster_row_is_info_only():
    m = one()
    m.d.put(m.d.E, m.d.ef, 20, 'XSWT', 0)   # a scratch row: the dressed counts are untouched
    t = team_of(ops.lines_check(m, 'nhl'), 1)
    assert kinds(t) == {'empty_rows', 'norow'}   # the row is empty; its player is left without a row
    assert t['repair_offered'] is False          # neither kind is fixed by a re-deal
    pv = ops.lines_repair_preview(m, 1)
    assert pv['can_apply'] is False and pv['fixes'] == []


def test_empty_dressed_row_is_flagged_and_the_count_repaired():
    m = one()
    m.d.put(m.d.E, m.d.ef, 7, 'XSWT', 0)   # a dressed forward slot is now unoccupied
    t = team_of(ops.lines_check(m, 'nhl'), 1)
    assert kinds(t) == {'empty_rows', 'norow', 'dressed_skaters'}
    assert t['repair_offered'] is True      # the short skater count is fixed by a re-deal
    ops.lines_repair(m, 1)
    t2 = team_of(ops.lines_check(m, 'nhl'), 1)
    # the re-deal deals the tags to the rows of the players it picks: the empty
    # row keeps pointing at nobody, so only a player move can fill it
    assert kinds(t2) == {'empty_rows', 'norow'}


def test_rule_less_league_is_info_only_and_cannot_be_repaired():
    # teams 33/34 sit in the registry "unknown" bucket (no roster rules)
    m = LinesModel(FixtureDB(make_synthetic_db(teams=(32, 33))))
    for r in (0, 1, 2, 3, 18, 19):
        m.d.put(m.d.E, m.d.ef, r, 'TOnD', 0)   # team 33 is the first block (rows 0-21)
    rep = ops.lines_check(m, 'unknown')
    assert rep['line_editable'] is False
    t = team_of(rep, 33)
    assert 'undressed' in kinds(t) and 'missing_goalie' in kinds(t)
    assert not (kinds(t) & {'dressed_skaters', 'dressed_goalies', 'norow'})   # the rule checks are skipped
    assert all(team['repair_offered'] is False for team in rep['teams'])
    for fn in (ops.lines_repair_preview, ops.lines_repair):
        with pytest.raises(ValueError, match='no league'):
            fn(m, 33)


def test_repair_preview_matches_apply():
    m = fresh()
    base = 2 * 22   # team 37 is the third block of fresh()'s tuple (0, 1, 36, 68, 98)
    for r in (base + 18, base + 19):
        m.d.put(m.d.E, m.d.ef, r, 'TOnD', 0)
    st0 = ops.lines_state(m, 37)
    pv = ops.lines_repair_preview(m, 37)
    assert pv['league'] == 'ahl' and pv['name'] == 'Club037'
    assert pv['can_apply'] is True and pv['fixes']
    assert pv['before'] == st0['default'] and pv['after'] == st0['auto']
    r = ops.lines_repair(m, 37)
    assert r['message'] == '37 lines set: 12 F, 6 D, 2 G dressed.'
    st1 = ops.lines_state(m, 37)
    assert st1['default'] == {'F': pv['after']['F'], 'D': pv['after']['D'], 'G': pv['after']['G']}
    assert all(i in pv['names'] for i in pv['after']['F'] + pv['after']['D'] + pv['after']['G'])
    assert ops.lines_check(m, 'ahl')['with_issues'] == 0


# ---- the /api/lines/check + /api/lines/repair routes on a throwaway server

def test_check_and_repair_routes(srv):
    servermod.STATE['m'] = None
    m = fresh(journal_=True)
    servermod.STATE['m'] = m
    d = m.d
    # the check route: ?league= against the whole registry, nhl by default
    code, r = req(srv, '/api/lines/check?league=ahl')
    assert code == 200 and r['league'] == 'ahl' and r['line_editable'] is True
    assert r['teams_checked'] == 1 and r['with_issues'] == 0
    code, r = req(srv, '/api/lines/check')
    assert code == 200 and r['league'] == 'nhl' and r['teams_checked'] == 2
    code, r = req(srv, '/api/lines/check?league=unknown')
    assert code == 200 and r['line_editable'] is False and r['teams_checked'] == 0
    for path in ('/api/lines/check?league=bogus', '/api/lines/check?league='):
        code, b = req(srv, path)
        assert code == 400 and 'unknown league' in b['error'], (path, b)
    # the repair route: read-only leagues 400 before anything is read or written
    for team, frag in ((33, 'no league'), (271, "shared with other teams' players"), (382, 'game cannot use')):
        code, b = req(srv, '/api/lines/repair', {'team': team})
        assert code == 400 and frag in b['error'], (team, b)
    # a clean team: the preview says there is nothing to fix; the apply 400s
    code, pv = req(srv, '/api/lines/repair', {'team': 37})
    assert code == 200 and pv['can_apply'] is False and pv['fixes'] == []
    code, b = req(srv, '/api/lines/repair', {'team': 37, 'apply': True})
    assert code == 400 and 'no repairable issue' in b['error']
    # a duplicated roster row: the preview reports that the deal cannot be
    # written, the apply 400s with the same reason and spends no entry
    d.put(d.E, d.ef, 1, 'XSWT', KEY_ID0); d._maps = None   # a raw put does not refresh the roster-row map
    code, pv = req(srv, '/api/lines/repair', {'team': 1})
    assert code == 200 and pv['can_apply'] is False and 'no unique roster row' in pv['apply_error']
    code, b = req(srv, '/api/lines/repair', {'team': 1, 'apply': True})
    assert code == 400 and 'no unique roster row' in b['error'], b
    code, j = req(srv, '/api/pending')
    assert j['pending'] == 0
    d.put(d.E, d.ef, 1, 'XSWT', KEY_ID0 + 1); d._maps = None   # back to the clean fixture layout
    # break team 1 (both goalies scratched), then preview -> apply -> re-check -> undo
    for r in (18, 19):
        d.put(d.E, d.ef, r, 'TOnD', 0)
    broken = bytes(d.db)
    code, pv = req(srv, '/api/lines/repair', {'team': 1})
    assert code == 200 and pv['can_apply'] is True and pv['fixes']
    code, r = req(srv, '/api/lines/repair', {'team': 1, 'apply': True})
    assert code == 200 and r['pending'] == 1 and 'lines set' in r['message'], r
    assert bytes(d.db) != broken
    code, j = req(srv, '/api/pending')
    e = j['entries'][0]
    assert e['kind'] == 'lines'
    assert e['players'] == [int(x) for x in pv['after']['F'] + pv['after']['D'] + pv['after']['G']], e
    code, r = req(srv, '/api/lines/check?league=nhl')
    assert code == 200 and r['with_issues'] == 0       # the repair left both NHL clubs clean
    code, r = req(srv, '/api/journal/undo', {})
    assert code == 200 and r['pending'] == 0 and bytes(d.db) == broken
    code, r = req(srv, '/api/lines/check?league=nhl')
    assert code == 200 and r['with_issues'] == 1       # undo brought the problem back


def test_full_league_check_runs_under_ten_seconds():
    # the widest band the synthetic fixture can express (dXSB is 8-bit:
    # team numbers up to 255), 255 teams / 5610 players; every league key of
    # the registry must scan the whole save well inside the 10 s budget
    m = LinesModel(FixtureDB(make_synthetic_db(teams=tuple(range(255)))))
    assert ops.lines_check(m, 'nhl')['teams_checked'] == 32   # sanity: the fixture is built
    for key in leagues.LEAGUES:
        t0 = time.monotonic()
        ops.lines_check(m, key)
        assert time.monotonic() - t0 < 10, key


def test_lines_repair_all_route(srv):
    servermod.STATE['m'] = None
    m = fresh(journal_=True)
    servermod.STATE['m'] = m
    d = m.d
    # break team 1 (scratch both goalies)
    for r in (18, 19):
        d.put(d.E, d.ef, r, 'TOnD', 0)
    code, r = req(srv, '/api/lines/check?league=nhl')
    assert code == 200 and r['with_issues'] == 1
    code, res = req(srv, '/api/lines/repair-all', {'league': 'nhl'})
    assert code == 200 and len(res['fixed']) == 1
    code, r = req(srv, '/api/lines/check?league=nhl')
    assert code == 200 and r['with_issues'] == 0
