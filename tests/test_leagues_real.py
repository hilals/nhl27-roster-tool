"""Save-dependent league tests (issue 19).

These only run when NHL27_TEST_SAVE points at a TEST slot (the real_save
fixture refuses the Main slot RosterCustom0) and work on the tmp copy in
memory only - nothing is written back. They pin the three things the bug
report was about, measured on the RC1 copy:

  - the 32 NHL team numbers carry their club city names in sync.TRI_TEAM0
    order (the buDa-based lookup must reproduce the known-good NHL names);
  - the national band (318-381) is country names only - no All-Time teams
    (they sit in the classic band, 312-315) and no PWHL cities (382-393);
  - team 329 is Kazakstan, not the 'USA' the position-based lookup showed.

When the variable is unset (as on CI) the tests are skipped.
"""
import nhlsave
import sync
from leagues import teams_in
from rostermod import DB, team_names

# the 32 NHL club city names, in sync.TRI_TEAM0 key order (ANA, WPG, BOS ...)
NHL_CLUBS = ['Anaheim', 'Winnipeg', 'Boston', 'Buffalo', 'Calgary', 'Carolina', 'Chicago',
             'Colorado', 'Columbus', 'Dallas', 'Detroit', 'Edmonton', 'Florida', 'Los Angeles',
             'Minnesota', 'Montreal', 'Nashville', 'New Jersey', 'NY Islanders', 'NY Rangers',
             'Ottawa', 'Philadelphia', 'Utah', 'Pittsburgh', 'St. Louis', 'San Jose',
             'Tampa Bay', 'Toronto', 'Vancouver', 'Washington', 'Vegas', 'Seattle']


def _names(real_save):
    return team_names(DB(nhlsave.Roster(real_save).db))


def _model(real_save):
    """A real Model over the save copy (the test_sync_diff pattern: point
    model.SAVES at the fixture's folder, load by slot name). In memory only."""
    import os
    import model
    model.SAVES = os.path.dirname(real_save)
    return model.Model(os.path.basename(real_save))


def test_nhl_names_match_the_sync_club_order(real_save):
    assert len(NHL_CLUBS) == len(sync.TRI_TEAM0) == 32
    assert list(sync.TRI_TEAM0.values()) == list(range(32))   # the order the list below follows
    names = _names(real_save)
    for team0, city in enumerate(NHL_CLUBS):
        assert names.get(team0 + 1) == city, f'team {team0 + 1}: {names.get(team0 + 1)!r} != {city!r}'


def test_national_band_has_no_all_time_and_no_pwhl_cities(real_save):
    names = _names(real_save)
    refs = teams_in('national', names=names)
    assert len(refs) == 64 and all(r.name for r in refs), 'every national team number has a kOtt name'
    pwhl = {names.get(n) for n in range(382, 394)}
    assert len(pwhl) == 12, 'the PWHL band carries 12 city names'
    assert not ({r.name for r in refs} & pwhl), 'a PWHL city leaked into the national band'
    assert not any('all-time' in r.name.lower() for r in refs), 'an All-Time team leaked into the national band'
    # the All-Time teams sit in the classic band, right below the national one
    assert [names.get(n) for n in range(312, 316)] == \
        ['All-Time East', 'All-Time West', 'All-Time All-Star', 'All-Time Grit']


def test_team_329_is_kazakstan_not_usa(real_save):
    """The reported bug: the position-based lookup named team 329 'USA' (the
    name sitting at record position 328); buDa says Kazakstan (issue 19).
    'USA' is a national team in its own right - number 351 - so the mismatch
    is a real relocation, not a missing name."""
    names = _names(real_save)
    assert names.get(329) == 'Kazakstan'
    assert names.get(329) != 'USA'
    assert names.get(351) == 'USA'


def test_alias_and_us_chl_names_resolve_to_one_team(real_save):
    """Every club the prospect tool looks up by name resolves to exactly one
    team, in the league the club plays (issue 19 follow-up: the UTF-8 names
    let the accented clubs - Québec, Färjestads, Frölunda, Växjö, Ässät, Köln,
    München, Södertälje - resolve through norm(); leagues measured on the RC1
    copy). 'dusseldorf' is not an alias: NHL 27's DEL band has no Düsseldorf
    club at all."""
    import leagues
    import prospects_apply as pa
    d = DB(nhlsave.Roster(real_save).db)
    placer = pa.Placer(sync.Sync(d), set(range(69, 268)))   # the tool's valid range
    expected = {'quebec': 'qmjhl', 'frolunda': 'shl', 'farjestad': 'shl', 'linkoping': 'shl',
                'timra': 'shl', 'vaxjo': 'shl', 'assat': 'liiga', 'koln': 'del', 'munchen': 'del',
                'sodertalje': 'swedish_2nd', 'brynas': 'shl', 'lulea': 'shl', 'djurgarden': 'shl'}
    assert set(expected) == set(pa.ALIAS), 'ALIAS drifted from the measured clubs'
    us = {'everett': 'whl', 'portland': 'whl', 'seattle': 'whl', 'spokane': 'whl',
          'tricity': 'whl', 'wenatchee': 'whl', 'erie': 'ohl', 'flint': 'ohl', 'saginaw': 'ohl'}
    for want, lg in list(expected.items()) + list(us.items()):
        hits = [t for t, g in placer.names.items() if pa._name_match(g, want)]
        assert len(hits) == 1, f'{want!r} matches {hits}'
        got = leagues.league_of(hits[0]).key
        assert got == lg, f'{want!r} -> team {hits[0]} is in {got}, not {lg}'
    # an accented external name and its ASCII spelling land on the same team
    assert placer.by_club('Québec', 'QMJHL') == placer.by_club('Quebec', 'QMJHL')
    assert placer.by_club('Köln', 'DEL') == placer.by_club('Koln', 'DEL')


def test_national_pages_list_the_rows_players(real_save):
    """Issue 19 follow-up on the RC1 copy: 320 Canada lists the 28 club players
    its rows hold (all on NHL clubs, 20 dressed), 338 USA lists 26; in the
    league list neither is counted empty. Counts and clubs only - no names."""
    import leagueteams
    m = _model(real_save)
    can = leagueteams.roster_for(m, 320)
    usa = leagueteams.roster_for(m, 338)
    assert len(can['players']) == 28, len(can['players'])
    assert len(usa['players']) == 26, len(usa['players'])
    tri = set(sync.TEAM_NAME.values())
    assert all('club' in p and p['club'] in tri for p in can['players']), 'a Canada row holds a non-NHL player'
    assert all('club' in p for p in usa['players'])
    assert can['dressed_skaters'] + can['dressed_goalies'] == 20
    assert len(can.get('notes', [])) == 1
    lst = {e['number']: e for e in leagueteams.league_teams(m, 'national')}
    assert lst[320]['players'] == 28 and lst[338]['players'] == 26
    assert lst[320]['players'] > 0 and lst[338]['players'] > 0   # neither is counted empty
    # 351 (USA juniors): the leftovers past ubPc.rec_cnt are gone, so its 25
    # rows hold exactly 25 players - Caleb Heil on row 8786, the team's own
    # player, not a leftover record sharing his wBIz
    jr = leagueteams.roster_for(m, 351)
    assert len(jr['players']) == 25 and lst[351]['players'] == 25 and lst[351]['roster_rows'] == 25
    assert any(p['first'] == 'Caleb' and p['last'] == 'Heil' and p['row'] == 8786 for p in jr['players'])


def test_classic_rows_once_hidden_by_leftover_links(real_save):
    """Three classic rows that used to look empty (issue 19 follow-up pinned them as the wBIz 0 bucket):
    their keys also appear on leftover link records past ZBac's record count, and those leftovers decided
    the lookup. With ZBac read up to its count (issue 23 follow-up) each row names its real player: classic
    Florida 291 row 7113 Keith Yandle, classic Washington 307 row 7702 Mike Green and row 7703 Jeff
    Schultz. Every row now has a player and the dressed counts are the full 20."""
    import leagueteams
    m = _model(real_save)
    lst = {e['number']: e for e in leagueteams.league_teams(m, 'classic')}
    assert (lst[291]['roster_rows'], lst[291]['players'], lst[291]['dressed']) == (36, 36, 20)
    assert (lst[307]['roster_rows'], lst[307]['players'], lst[307]['dressed']) == (34, 34, 20)
    rows = {(n, p['row']): p['last'] for n in (291, 307) for p in leagueteams.roster_for(m, n)['players']}
    assert rows[(291, 7113)] == 'Yandle' and rows[(307, 7702)] == 'Green' and rows[(307, 7703)] == 'Schultz'
    for n in (291, 307):
        page = leagueteams.roster_for(m, n)
        assert len(page['players']) == lst[n]['players']
        assert page['dressed_skaters'] + page['dressed_goalies'] == 20


def test_club_league_pages_keep_the_own_player_payload(real_save):
    """Every club-league page keeps the own-player payload (issue 19 follow-up):
    no notes / club / shared_row additions, every listed player's own dXSB is
    the team number, and the counts agree with the league list (players with a
    row = the list's roster, the rest not_dressable)."""
    import leagueteams
    m = _model(real_save)
    tri = set(sync.TEAM_NAME.values())
    checked = 0
    for key in ('ahl', 'echl', 'ohl', 'qmjhl', 'whl', 'swedish_2nd', 'shl',
                'liiga', 'del', 'czech', 'swiss_nl', 'mixed_europe'):
        for e in leagueteams.league_teams(m, key):
            if not (e['players'] or e['roster_rows']):
                continue                     # pure shell: nothing to compare
            page = leagueteams.roster_for(m, e['number'])
            assert 'notes' not in page and 'from_rows' not in page
            for p in page['players']:
                assert 'shared_row' not in p
                assert p['club'] not in tri, 'a club-league entry carries the shared page\'s tri code'
                assert m.d.player_get(p['id'], 'dXSB') == e['number']
            assert len(page['players']) == e['roster']
            assert len(page['not_dressable']) == e['players'] - e['roster']
            checked += 1
    assert checked > 100, checked