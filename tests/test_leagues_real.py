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