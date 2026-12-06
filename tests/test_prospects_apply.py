"""prospects_apply places prospects with pools that come from the leagues.py
registry, not fixed team numbers (issue 19): the old fixed ranges (CHL 97-156,
LEAGUE_POOL 173-243, US_CHL 138/144/.../112, ALIAS numbers) named different
clubs in NHL 27. These tests pin that every pool lands inside its league's
band and that the club lists are resolved by name through the buDa-based map.
No save is opened; the Placer runs on a fake Sync.
"""
import types

import leagues
import prospects_apply as pa

# the NHL 27 numbers of the US-based CHL clubs, measured on the RC1 copy
US_CHL_NUMS = {140: 'Everett', 146: 'Portland', 152: 'Seattle', 153: 'Spokane', 155: 'Tri-City',
               158: 'Wenatchee', 100: 'Erie', 101: 'Flint', 114: 'Saginaw'}


def _placer(names_by_number=None, valid=None):
    """Placer on a fake Sync: tname keyed by team0 (team number - 1), the way
    Sync builds it from the buDa field. Default names 'Club<N>' so no club-name
    lookup matches unless a test supplies real names."""
    tname = {t - 1: 'Club%d' % t for t in range(1, 1024)}
    for n, name in (names_by_number or {}).items():
        tname[n - 1] = name
    sy = types.SimpleNamespace(tname=tname)
    return pa.Placer(sy, set(range(69, 268)) if valid is None else valid)


def test_chl_pools_match_the_registry_bands():
    for key in ('ohl', 'qmjhl', 'whl'):
        assert pa.CHL[key.upper()] == leagues.LEAGUES[key].team_numbers[0]


def test_junior_euro_range_spans_ohl_to_mixed_europe():
    assert pa.JUNIOR_EURO == (leagues.LEAGUES['ohl'].team_numbers[0][0],
                              leagues.LEAGUES['mixed_europe'].team_numbers[0][1])


def test_league_pool_bands_match_the_registry():
    expected = {'SWEDEN': 'shl', 'FINLAND': 'liiga', 'CZECHIA': 'czech',
                'SWISS': 'swiss_nl', 'GERMANY': 'del'}
    assert set(pa.LEAGUE_POOL) == set(expected)
    for country, key in expected.items():
        lo, hi = leagues.LEAGUES[key].team_numbers[0]
        assert pa.LEAGUE_POOL[country] == list(range(lo, hi + 1)), country


def test_standin_pools_land_on_the_right_leagues():
    p = _placer()
    for lg, key in (('ECHL', 'echl'), ('OHL', 'ohl'), ('HIGH-ON', 'ohl'), ('QMJHL', 'qmjhl'),
                    ('WHL', 'whl'), ('SWEDEN', 'shl'), ('FINLAND', 'liiga'), ('CZECHIA', 'czech'),
                    ('SWISS', 'swiss_nl'), ('GERMANY', 'del'), ('SLOVAKIA', 'qmjhl'),
                    ('RUSSIA', 'qmjhl'), ('DENMARK', 'qmjhl')):
        lo, hi = leagues.LEAGUES[key].team_numbers[0]
        t = p.standin(lg)
        assert lo <= t <= hi, f'standin({lg!r}) -> {t}, outside {key} {lo}-{hi}'


def test_us_chl_clubs_are_chosen_by_name():
    p = _placer(names_by_number=US_CHL_NUMS)
    us = set(US_CHL_NUMS)
    for _ in range(20):                      # balance() cycles through the pool
        assert p.standin('SOMETHING-ELSE') in us
    assert p.by_club('Everett', 'WHL') == 140
    assert p.by_club('Tri-City', 'WHL') == 155
    assert p.by_club('Saginaw', 'OHL') == 114


def test_alias_clubs_resolve_by_name_not_by_old_number():
    p = _placer(names_by_number={180: 'Frolunda', 165: 'Brynas'})
    assert p.by_club('Frolunda', 'SHL') == 180
    assert p.by_club('Brynas', 'SHL') == 165
    # an alias club missing from the save falls through to the range search and
    # then to the stand-in, instead of returning a stale fixed number
    p2 = _placer()
    assert p2.by_club('Frolunda', 'SHL') is None


def test_junk_means_not_a_club_league():
    """Issue 19 follow-up: junk = free agent or a team whose league is not one
    of the club leagues. National, classic and PWHL are playable in the game
    but are not club rosters, so a prospect parked on one (the old t >= 257
    rule kept them off; "not playable" alone would let them stay on team 351,
    the USA juniors) is junk."""
    assert pa.junk(0)                        # free agent
    assert pa.junk(33)                       # unknown bucket (division template)
    assert pa.junk(397) and pa.junk(601)     # CHEL / circuits
    assert pa.junk(501)                      # the old circuit_9 numbers are 'unknown' now
    assert pa.junk(351)                      # national team (USA juniors: Eiserman, Zellers...)
    assert pa.junk(318)                      # national team (Austria)
    assert pa.junk(312)                      # classic / all-time team
    assert pa.junk(382)                      # PWHL
    assert not pa.junk(1) and not pa.junk(37)   # NHL / AHL
    assert not pa.junk(157)                  # 157/158 are WHL clubs in NHL 27, not top-prospect junk
    assert not pa.junk(162) and not pa.junk(249)  # Swedish 2nd tier / Mixed European