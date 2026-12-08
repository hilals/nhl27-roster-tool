"""Replace players on national, classic and PWHL teams (issue 23).

Every roster row has its own link record (ZBac: the row's key -> the player's game id). Replacing a player on a
national team re-points that one record at the new player, so his club, his club roster row and the old player's
club and rows stay exactly as they are; the row keeps its line spots, dressed state and number.

The synthetic tests run on CI: a fixture with two NHL clubs (team numbers 1 and 2) and a team 200 that the tests
treat as a national team (the fixture's team field is too narrow for the real national band, 318-381). The
real-save tests (skipped without NHL27_TEST_SAVE) work on a copy of a test slot in memory: nothing is written back.
"""
import pytest

import leagues
import ops
from synthetic_db import make_synthetic_db
from test_lines_any_league import FixtureDB, LinesModel

NATIONAL = 200                      # treated as a national team by the autouse fixture below
NHL_C, NHL_G = 0, 18                # an Anaheim centre and goalie (ids 0-21 are team 1)
NAT_C, NAT_C2, NAT_G = 44, 45, 62   # the national block's players: ids 44-65, same role layout


@pytest.fixture(autouse=True)
def _national_200(monkeypatch, request):
    if 'real_save' in request.fixturenames:              # on a real save team 200 is a club (Lukko)
        return
    real = leagues.league_of
    monkeypatch.setattr(leagues, 'league_of', lambda n: leagues.LEAGUES['national'] if n == NATIONAL else real(n))


def fresh():
    d = FixtureDB(make_synthetic_db(teams=(0, 1, NATIONAL - 1)))
    return LinesModel(d)


def _changed(before, after):
    return [i for i in range(len(before)) if before[i] != after[i]]


def test_replace_repoints_one_link_and_nothing_else():
    m = fresh(); d = m.d
    club_before = (d.player_get(NHL_C, 'dXSB'), d.roster_row(NHL_C))
    pv = ops.national.replace_preview(m, NATIONAL, [[NAT_C, NHL_C]])
    assert pv['can_apply'] and pv['errors'] == [] and len(pv['swaps']) == 1
    before = bytes(d.db)
    msg = ops.national.replace(m, NATIONAL, [[NAT_C, NHL_C]])
    assert 'in for' in msg
    offs = _changed(before, bytes(d.db))
    L = d.L
    assert offs and all(L.rec0 <= o < L.rec0 + L.cap * L.rs for o in offs)          # only the link table
    assert {(o - L.rec0) // L.rs for o in offs} == {NAT_C}                           # one link record: the row's
    team = {i for _, _, ps in ops.national._rows(m, NATIONAL - 1) for i in ps}
    assert NHL_C in team and NAT_C not in team
    assert (d.player_get(NHL_C, 'dXSB'), d.roster_row(NHL_C)) == club_before         # his club row is untouched
    assert NHL_C in m.edited and NAT_C in m.edited


def test_several_changes_apply_together():
    m = fresh()
    ops.national.replace(m, NATIONAL, [[NAT_C, NHL_C], [NAT_C2, NHL_C + 1]])
    team = {i for _, _, ps in ops.national._rows(m, NATIONAL - 1) for i in ps}
    assert {NHL_C, NHL_C + 1} <= team and not {NAT_C, NAT_C2} & team


@pytest.mark.parametrize('pairs, fragment', [
    ([[NAT_C, NHL_G]], 'a forward with a forward'),
    ([[NAT_C, NAT_C2]], 'already on this team'),
    ([[NAT_C, NHL_C], [NAT_C2, NHL_C]], 'picked twice'),
    ([[NHL_C, NHL_C + 1]], 'not on this team'),
    ([], 'at least one'),
])
def test_refusals_write_nothing(pairs, fragment):
    m = fresh(); d = m.d
    before = bytes(d.db)
    pv = ops.national.replace_preview(m, NATIONAL, pairs)
    assert not pv['can_apply'] and any(fragment in e for e in pv['errors']), pv['errors']
    with pytest.raises(ValueError, match=fragment):
        ops.national.replace(m, NATIONAL, pairs)
    assert bytes(d.db) == before


def test_a_spot_sharing_its_link_is_refused():
    m = fresh(); d = m.d
    key = d.get(d.E, d.ef, NAT_C, 'XSWT')
    d.put(d.E, d.ef, 22, 'XSWT', key)                      # a roster row on another team now uses the same link
    d._maps = None
    pv = ops.national.replace_preview(m, NATIONAL, [[NAT_C, NHL_C]])
    assert any('shares its link' in e for e in pv['errors']), pv['errors']



def test_a_leftover_row_past_the_record_count_does_not_block():
    """eGlu keeps leftover rows past its record count, and some still carry a live row's key (on a test slot a
    row of "team 759" holds the key of Leon Muggli's Switzerland juniors spot). They are not roster spots, so the
    spot is not shared and the change goes through."""
    m = fresh(); d = m.d; E = d.E
    last = E.n - 1
    assert d.get(E, d.ef, last, 'toWX') > 0 and last != NAT_C
    d.put(E, d.ef, last, 'XSWT', d.get(E, d.ef, NAT_C, 'XSWT'))       # the leftover uses the same key,
    d.put(E, d.ef, last, 'dXSB', 0)                                    # is on another team
    E.rec_cnt = last                                                   # ...and sits past the record count
    d._maps = None
    pv = ops.national.replace_preview(m, NATIONAL, [[NAT_C, NHL_C]])
    assert pv['can_apply'] and pv['errors'] == [], pv['errors']
    ops.national.replace(m, NATIONAL, [[NAT_C, NHL_C]])
    assert NHL_C in {i for r, _, ps in ops.national._rows(m, NATIONAL - 1) if r < last for i in ps}

OTHER = 201                         # a second national team; its players are ids 66-87, same role layout
OTHER_C = 66


def _two_countries(monkeypatch, names):
    real = leagues.league_of
    monkeypatch.setattr(leagues, 'league_of',
                        lambda n: leagues.LEAGUES['national'] if n in (NATIONAL, OTHER) else real(n))
    m = LinesModel(FixtureDB(make_synthetic_db(teams=(0, 1, NATIONAL - 1, OTHER - 1))))
    real_name = m.club_name
    m.club_name = lambda n: names.get(n) or real_name(n)
    return m


def test_a_player_of_another_country_is_refused(monkeypatch):
    m = _two_countries(monkeypatch, {NATIONAL: 'Canada', OTHER: 'Sweden'}); d = m.d
    before = bytes(d.db)
    pv = ops.national.replace_preview(m, NATIONAL, [[NAT_C, OTHER_C]])
    assert not pv['can_apply']
    assert any('already plays for Sweden, so he cannot play for Canada' in e for e in pv['errors']), pv['errors']
    with pytest.raises(ValueError, match='already plays for Sweden'):
        ops.national.replace(m, NATIONAL, [[NAT_C, OTHER_C]])
    assert bytes(d.db) == before
    assert ops.national.replace_preview(m, NATIONAL, [[NAT_C, NHL_C]])['can_apply']   # a club player with no national spot is fine


def test_the_same_country_another_age_group_is_allowed(monkeypatch):
    m = _two_countries(monkeypatch, {NATIONAL: 'Canada', OTHER: 'Canada'})        # e.g. the senior and junior Canada
    pv = ops.national.replace_preview(m, NATIONAL, [[NAT_C, OTHER_C]])
    assert pv['can_apply'], pv['errors']


def _nat(d, ids, code, birth):
    for i in ids:
        d.player_put(i, 'Lelh', code); d.player_put(i, 'QvxI', birth)


def _canada():
    """The national block as Team Canada (nationality 0, born in Ontario, code 9)."""
    m = fresh(); _nat(m.d, range(44, 66), 0, 9)
    return m


def test_a_player_of_another_nationality_is_refused():
    m = _canada(); d = m.d
    _nat(d, [NHL_C], 69, 69)                                                      # a Swede with no national spot
    before = bytes(d.db)
    pv = ops.national.replace_preview(m, NATIONAL, [[NAT_C, NHL_C]])
    assert not pv['can_apply'] and any('is from another country' in e for e in pv['errors']), pv['errors']
    with pytest.raises(ValueError, match='is from'):
        ops.national.replace(m, NATIONAL, [[NAT_C, NHL_C]])
    assert bytes(d.db) == before


@pytest.mark.parametrize('birth', [9, 127])                                     # an Ontario birthplace, or not known
def test_a_canadian_fits_canada(birth):
    m = _canada(); _nat(m.d, [NHL_C], 0, birth)
    pv = ops.national.replace_preview(m, NATIONAL, [[NAT_C, NHL_C]])
    assert pv['can_apply'] and pv['warnings'] == [], pv


def test_a_zero_born_abroad_is_unclear_and_only_warned():
    m = _canada(); _nat(m.d, [NHL_C], 0, 69)                                      # "Canadian", born in Sweden
    pv = ops.national.replace_preview(m, NATIONAL, [[NAT_C, NHL_C]])
    assert pv['can_apply'] and pv['errors'] == []
    assert any('country is unclear' in w for w in pv['warnings']), pv['warnings']
    ops.national.replace(m, NATIONAL, [[NAT_C, NHL_C]])                          # a warning does not block


def test_a_team_without_a_clear_country_checks_nobody():
    m = fresh(); d = m.d
    for n, i in enumerate(range(44, 66)):
        _nat(d, [i], 66 + n % 4, 66 + n % 4)                                      # four nationalities, none at 60%
    _nat(d, [NHL_C], 69, 69)
    assert ops.national.replace_preview(m, NATIONAL, [[NAT_C, NHL_C]])['can_apply']


def test_fit_marks_the_search_results():
    m = _canada(); d = m.d
    _nat(d, [NHL_C], 69, 69); _nat(d, [NHL_C + 1], 0, 9); _nat(d, [NHL_C + 2], 0, 69)
    f = ops.national.fit(m, NATIONAL, [NHL_C, NHL_C + 1, NHL_C + 2])
    p = f['players']
    assert p[str(NHL_C)]['fits'] is False
    assert p[str(NHL_C + 1)]['fits'] is True
    assert p[str(NHL_C + 2)] == {'country': None, 'fits': None}
    assert ops.national.fit(m, 2, [NHL_C])['players'][str(NHL_C)]['fits'] is None   # a club team checks nothing


def test_junior_teams_lists_only_the_junior_national_teams(monkeypatch):
    m = fresh()
    m.teams = lambda league='nhl', rules=None: [{'team': '200', 'number': NATIONAL}, {'team': '300', 'number': 300}]
    assert ops.national.junior_teams(m) == []                                     # the fixture's players are born 1996
    monkeypatch.setattr(ops.national, 'born', lambda m, i: 2007 if 44 <= i < 66 else 1996)
    assert [t['number'] for t in ops.national.junior_teams(m)] == [NATIONAL]      # 300 has no players: not junior


@pytest.mark.parametrize('code, birth', [(0, 127), (14, 127), (69, 69)])
def test_set_country_sets_nationality_and_a_matching_birthplace(code, birth):
    m = fresh(); d = m.d
    ops.national.set_country(m, NHL_C, code)
    assert (d.player_get(NHL_C, 'Lelh'), d.player_get(NHL_C, 'QvxI')) == (code, birth)
    assert ops.national.nationality(m, NHL_C) == code                             # never "unclear"


def test_set_country_refuses_an_unknown_code():
    m = fresh(); d = m.d
    before = bytes(d.db)
    with pytest.raises(ValueError):
        ops.national.set_country(m, NHL_C, 5)
    assert bytes(d.db) == before


def test_create_form_country_list_matches_the_measured_codes():
    import os
    import re
    html = open(os.path.join(os.path.dirname(__file__), '..', 'tool', 'gui', 'index.html'), encoding='utf8').read()
    sel = re.search(r'<select id="cCountry">(.*?)</select>', html, re.S).group(1)
    opts = dict((name, int(v)) for v, name in re.findall(r'<option value="(\d+)">([^<]+)</option>', sel))
    assert opts == ops.national.COUNTRIES


def test_create_validates_the_country_first():
    from ops.players import _country
    assert _country({}) is None and _country({'country': ''}) is None
    assert _country({'country': '69'}) == 69
    with pytest.raises(ValueError, match='unknown country'):
        _country({'country': '5'})


def test_club_teams_are_refused():
    m = fresh()
    with pytest.raises(ValueError, match='national, classic and PWHL'):
        ops.national.replace_preview(m, 2, [[22, NHL_C]])


def test_junior_rule():
    class M:                                              # birth years by player id
        class d:
            years = {}
            @classmethod
            def player_get(cls, i, tag):
                assert tag == 'qFnd'; return cls.years[i] - 1900
    M.d.years = {i: 2006 + i % 3 for i in range(20)}
    assert ops.national.is_junior(M, range(20))
    M.d.years.update({i: 1995 for i in range(5)})          # a quarter of the team born before 2004
    assert not ops.national.is_junior(M, range(20))
    assert ops.national.BORN_FROM == ops.national.JUNIOR_YEAR - 20 == 2007


# ---- real save (skipped without NHL27_TEST_SAVE)

CANADA_JUNIORS = 343


def _model(real_save):
    import os
    import model
    model.SAVES = os.path.dirname(real_save)
    return model.Model(os.path.basename(real_save))


def test_real_save_world_juniors_teams_are_marked(real_save):
    import leagueteams
    m = _model(real_save)
    juniors = [t for t in range(318, 382) if leagueteams.roster_for(m, t).get('junior')]
    assert juniors == list(range(342, 352))                 # the ten World Juniors teams on the test slot
    page = leagueteams.roster_for(m, CANADA_JUNIORS)
    assert page['junior'] == {'year': 2027, 'born_from': 2007}
    assert all(p['too_old'] == (p['born'] < 2007) for p in page['players'])
    assert any(p['too_old'] for t in range(342, 352) for p in leagueteams.roster_for(m, t)['players'])
    assert leagueteams.roster_for(m, 320).get('junior') is None   # the senior Team Canada is not junior


def test_real_save_a_swede_cannot_join_canada(real_save):
    import leagueteams
    m = _model(real_save)
    out = next(p for p in leagueteams.roster_for(m, CANADA_JUNIORS)['players'] if p['group'] == 'F')
    swede = next(p for p in leagueteams.roster_for(m, 349)['players'] if p['group'] == 'F')   # Sweden juniors
    pv = ops.national.replace_preview(m, CANADA_JUNIORS, [[out['id'], swede['id']]])
    assert any('already plays for Sweden' in e for e in pv['errors']), pv['errors']
    junior = {p['id'] for p in leagueteams.roster_for(m, CANADA_JUNIORS)['players']}
    canadian = next(p for p in leagueteams.roster_for(m, 320)['players']
                    if p['group'] == 'F' and p['id'] not in junior)
    pv = ops.national.replace_preview(m, CANADA_JUNIORS, [[out['id'], canadian['id']]])
    assert not any('already plays for' in e for e in pv['errors']), pv['errors']   # senior Canada counts as Canada


def test_real_save_everyone_in_the_lines_is_on_the_page(real_save):
    """A national team's page lists every player its lines use. Canada juniors' 25th row (key 8192) has its
    real link at ZBac record 7254 plus leftover records past the count; when those leftovers were read, the
    page resolved the row to nobody while the lines dressed Harrison Brunicke on it."""
    import leagueteams
    from ops import lines
    m = _model(real_save)
    for t in range(318, 382):
        page = leagueteams.roster_for(m, t)
        st = lines.lines_state(m, t)
        if st.get('lines_problem'):
            continue
        used = set(st['default']['F'] + st['default']['D'] + st['default']['G']) - {None}
        missing = used - {p['id'] for p in page['players']}
        assert not missing, (t, sorted(missing))
    can = leagueteams.roster_for(m, CANADA_JUNIORS)
    assert len(can['players']) == 25                                              # one player per row
    assert any(p['last'] == 'Brunicke' and p['row'] == 8581 for p in can['players'])


def test_real_save_world_juniors_list(real_save):
    m = _model(real_save)
    assert [t['number'] for t in ops.national.junior_teams(m)] == list(range(342, 352))


@pytest.mark.parametrize('country, fits', [(0, True), (69, False)])
def test_real_save_a_created_player_gets_his_country(real_save, country, fits):
    import leagueteams
    m = _model(real_save); d = m.d
    newp, _ = ops.create(m, {'first': 'Jack', 'last': 'Testbitt', 'pos': 'C', 'dob': '2007-01-01', 'number': 20,
                             'ovr': 70, 'role': 0, 'pot': 'HIGH', 'country': str(country)})
    assert d.player_get(newp, 'Lelh') == country
    out = next(p for p in leagueteams.roster_for(m, CANADA_JUNIORS)['players'] if p['group'] == 'F')
    pv = ops.national.replace_preview(m, CANADA_JUNIORS, [[out['id'], newp]])
    if fits:
        assert pv['can_apply'] and pv['warnings'] == [], pv
    else:
        assert any('is from Sweden' in e for e in pv['errors']), pv['errors']


def test_real_save_nationality(real_save):
    import leagueteams
    m = _model(real_save); d = m.d
    nat = ops.national._national_rows(m)
    names = ops.national._code_names(m, nat)
    assert names[0] == 'Canada' and names[14] == 'USA' and names[69] == 'Sweden' and names[67] == 'Finland'
    out = next(p for p in leagueteams.roster_for(m, CANADA_JUNIORS)['players'] if p['group'] == 'F')
    on_national = {i for ids in nat.values() for i in ids}
    swede = next(i for i in range(d.P.n) if m.names[i][1] and i not in on_national and d.player_get(i, 'Lelh') == 69
                 and m.summary(i)['pos'] in ('C', 'LW', 'RW') and d.player_get(i, 'wBIz'))
    pv = ops.national.replace_preview(m, CANADA_JUNIORS, [[out['id'], swede]])
    assert any('is from Sweden, so he cannot play for Canada' in e for e in pv['errors']), pv['errors']
    f = ops.national.fit(m, CANADA_JUNIORS, [swede])
    assert f['team_country'] == 'Canada' and f['players'][str(swede)] == {'country': 'Sweden', 'fits': False}


def test_real_save_replace_on_canada_juniors_changes_one_link(real_save):
    import leagueteams
    m = _model(real_save); d = m.d
    page = leagueteams.roster_for(m, CANADA_JUNIORS)
    out = next(p for p in page['players'] if p['group'] == 'F')
    on = {p['id'] for p in page['players']}
    inn = next(i for i in range(d.P.n) if i not in on and m.names[i][1] and d.player_get(i, 'wBIz')
               and ops.national.born(m, i) >= 2008 and m.summary(i)['pos'] in ('C', 'LW', 'RW')
               and 1 <= d.player_get(i, 'dXSB') and not ops.national.replace_preview(m, CANADA_JUNIORS, [[out['id'], i]])['errors'])
    clubs = (d.player_get(inn, 'dXSB'), d.player_get(out['id'], 'dXSB'))
    before = bytes(d.db)
    ops.national.replace(m, CANADA_JUNIORS, [[out['id'], inn]])
    offs = _changed(before, bytes(d.db))
    L = d.L
    assert all(L.rec0 <= o < L.rec0 + L.cap * L.rs for o in offs)
    assert len({(o - L.rec0) // L.rs for o in offs}) == 1
    assert (d.player_get(inn, 'dXSB'), d.player_get(out['id'], 'dXSB')) == clubs
    ids = {p['id'] for p in leagueteams.roster_for(m, CANADA_JUNIORS)['players']}
    assert inn in ids and out['id'] not in ids
    import lineup
    assert lineup.read_lines(m, CANADA_JUNIORS - 1) is not None              # the lines still read cleanly


SWITZERLAND_JUNIORS = 350


def test_real_save_muggli_can_be_replaced_on_switzerland_juniors(real_save):
    """Reported by a user: Leon Muggli's spot on the Switzerland juniors was refused as "shares its link". A
    leftover roster row past eGlu's record count (team 759) carries his row's key; it is not a roster spot."""
    import leagueteams
    m = _model(real_save); d = m.d
    assert m.club_name(SWITZERLAND_JUNIORS) == 'Switzerland'
    page = leagueteams.roster_for(m, SWITZERLAND_JUNIORS)
    muggli = next(p for p in page['players'] if p['last'] == 'Muggli')
    on = {p['id'] for p in page['players']}
    inn = next(i for i in range(d.P.n) if i not in on and m.names[i][1] and d.player_get(i, 'wBIz')
               and m.summary(i)['pos'] in ('LD', 'RD')
               and not ops.national.replace_preview(m, SWITZERLAND_JUNIORS, [[muggli['id'], i]])['errors'])
    ops.national.replace(m, SWITZERLAND_JUNIORS, [[muggli['id'], inn]])
    ids = {p['id'] for p in leagueteams.roster_for(m, SWITZERLAND_JUNIORS)['players']}
    assert inn in ids and muggli['id'] not in ids


def test_real_save_only_leftover_rows_share_keys(real_save):
    """Below eGlu's record count no two in-use roster rows share a key; every shared key involves a row past it."""
    from collections import Counter
    m = _model(real_save); d = m.d; E = d.E
    used = [r for r in range(E.n) if d.get(E, d.ef, r, 'toWX') > 0]
    below = Counter(d.get(E, d.ef, r, 'XSWT') for r in used if r < E.rec_cnt)
    assert max(below.values()) == 1
    assert any(r >= E.rec_cnt for r in used)                                      # the leftovers this is about
