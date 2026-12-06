"""League registry tests (plan item 07, issue #7).

Pure data checks: no game installed, no save opened (CI has neither).
"""
import pytest

import leagues
import sync
from leagues import LEAGUES, NHL_ROSTER_RULES, RosterRules, TeamRef, health_issues, league_of, number_of, team0_of, teams_in

# Per-league team counts = number of team numbers in each band, per docs/leagues.md
# (NHL 27 section, issue 19 re-measured from a read-only RC1 copy). top_prospects
# and circuit_9 keep their keys with empty bands: NHL 27 has no Top Prospects
# teams, and the old circuit_9 numbers (501/502) lost their kOtt names while the
# named Circuit 9 teams moved into the circuit band (706-717).
EXPECTED_TEAM_COUNTS = {
    "nhl": 32,
    "ahl": 32,
    "echl": 30,
    "ohl": 20,
    "qmjhl": 18,
    "whl": 23,
    "top_prospects": 0,
    "swedish_2nd": 14,
    "shl": 14,
    "liiga": 17,
    "del": 14,
    "czech": 14,
    "swiss_nl": 14,
    "mixed_europe": 19,
    "classic": 37,
    "national": 64,
    "pwhl": 12,
    "chel": 4,
    "circuit": 121,
    "circuit_9": 0,
    "unknown": 498,  # 33-36, 160-161, 268-278, 316-317, 394-396, 401-600, 722-997
}

PLAYABLE_FALSE = {"chel", "circuit", "circuit_9", "unknown"}


def test_league_keys_match_the_plan():
    assert set(LEAGUES) == set(EXPECTED_TEAM_COUNTS)
    assert all(league.key == key for key, league in LEAGUES.items())


def test_every_band_endpoint_classifies_to_its_league():
    for league in LEAGUES.values():
        for lo, hi in league.team_numbers:
            assert league_of(lo) is league, f"band start {lo} of {league.key}"
            assert league_of(hi) is league, f"band end {hi} of {league.key}"


def test_real_league_bands_do_not_leak_outwards():
    # Just outside a real league's band, the number must not classify as that league.
    for league in LEAGUES.values():
        if league is leagues.UNKNOWN:
            continue
        for lo, hi in league.team_numbers:
            assert league_of(lo - 1) is not league, f"{league.key} claims {lo - 1}"
            assert league_of(hi + 1) is not league, f"{league.key} claims {hi + 1}"


def test_neighbours_of_the_unknown_bands_are_classified():
    expected = {
        32: "nhl", 37: "ahl", 159: "whl", 162: "swedish_2nd", 248: "swiss_nl",
        249: "mixed_europe", 267: "mixed_europe", 279: "classic", 315: "classic",
        318: "national", 381: "national", 382: "pwhl", 393: "pwhl", 397: "chel",
        400: "chel", 601: "circuit", 721: "circuit", 722: "unknown", 1023: "unknown",
    }
    for number, key in expected.items():
        assert league_of(number).key == key, f"number {number} -> {league_of(number).key}, wanted {key}"


def test_every_number_1_to_1023_returns_a_league():
    # Acceptance: every number a 10-bit dXSB can hold is classified or explicitly
    # "unknown" (never None).
    for number in range(1, 1024):
        assert league_of(number) is not None


def test_no_number_1_to_997_belongs_to_two_leagues():
    for number in range(1, 998):
        owners = [league for league in LEAGUES.values() if league.has(number)]
        assert len(owners) == 1, f"number {number} in {[l.key for l in owners]}"
    # 998-1023: representable in a 10-bit dXSB but no band claims them;
    # league_of() still returns the UNKNOWN fallback (never None, never two).
    for number in range(998, 1024):
        assert not any(league.has(number) for league in LEAGUES.values())
        assert league_of(number) is leagues.UNKNOWN


def test_all_bands_exactly_cover_1_to_997():
    # The bands tile 1..997 (the highest team number the checked save carries);
    # 998-1023 fall through league_of() to the UNKNOWN fallback.
    covered = set()
    for league in LEAGUES.values():
        for lo, hi in league.team_numbers:
            band = set(range(lo, hi + 1))
            assert not (covered & band), f"overlap with {league.key} at {sorted(covered & band)[:5]}"
            covered |= band
    assert covered == set(range(1, 998))


def test_out_of_save_numbers_and_specials_go_to_unknown():
    for number in (0, -1, -37, 998, 1023, 1024):
        assert league_of(number) is leagues.UNKNOWN, f"number {number}"
    # the explicit special in-save numbers
    specials = (list(range(33, 37)) + list(range(160, 162)) + list(range(268, 279))
                + list(range(316, 318)) + list(range(394, 397)) + [401, 500, 501, 502, 600, 722, 997])
    for number in specials:
        assert league_of(number) is leagues.UNKNOWN, f"number {number}"


def test_special_numbers_keep_their_real_leagues():
    # 501/502 lost their kOtt names in NHL 27 and are 'unknown' now; the named
    # Circuit 9 teams (706-717) sit inside the circuit band.
    assert league_of(501).key == "unknown" and league_of(502).key == "unknown"
    assert league_of(706).key == "circuit" and league_of(717).key == "circuit"
    # boundary pairs around the NHL 27 ranges
    assert league_of(98).key == "echl" and league_of(99).key == "ohl"
    assert league_of(159).key == "whl" and league_of(160).key == "unknown"
    assert league_of(161).key == "unknown" and league_of(162).key == "swedish_2nd"
    assert league_of(381).key == "national" and league_of(382).key == "pwhl"
    assert league_of(393).key == "pwhl" and league_of(394).key == "unknown"
    assert league_of(396).key == "unknown" and league_of(397).key == "chel"
    assert league_of(600).key == "unknown" and league_of(601).key == "circuit"
    assert league_of(721).key == "circuit" and league_of(722).key == "unknown"


def test_empty_band_leagues_list_no_teams():
    # top_prospects and circuit_9 keep their keys with empty bands (issue 19).
    assert teams_in("top_prospects") == []
    assert teams_in("circuit_9") == []


def test_team0_number_off_by_one():
    # ANA is team0 0 and team number 1; SEA is team0 31 and team number 32.
    assert team0_of(1) == 0 and number_of(0) == 1
    assert team0_of(32) == 31 and number_of(31) == 32
    nhl = {r.number: r for r in teams_in("nhl")}
    for tri, team0 in sync.TRI_TEAM0.items():
        assert sync.TEAM_NAME[team0] == tri  # TEAM_NAME is the team0 -> tri inverse
        assert nhl[number_of(team0)].tri == tri  # registry agrees with sync at number = team0 + 1


def test_playable_flags_and_tiers():
    for key, league in LEAGUES.items():
        assert league.playable is (key not in PLAYABLE_FALSE), f"{key} playable"
        expected_tier = {"nhl": 1, "ahl": 2, "echl": 3}.get(key)
        assert league.tier == expected_tier, f"{key} tier"


# The own-held leagues the issue #51 lines-readability spike measured with the
# standard 18 skaters + 2 goalies dressed on every team that has rows
# (docs/lines-readability.md, "teams with rows == d=20" column). Every other
# registry entry keeps roster_rules = None: cross-held / unconfirmed blocks
# (classic, national) and the unplayable / non-league buckets (issue #12).
RULED_LEAGUES = {
    "nhl", "ahl", "echl", "ohl", "qmjhl", "whl",
    "swedish_2nd", "shl", "liiga", "del", "czech", "swiss_nl", "mixed_europe",
}


def test_roster_rules_are_data_in_the_registry_not_code():
    for key, league in LEAGUES.items():
        if key in RULED_LEAGUES:
            assert league.roster_rules is not None, f"{key} should carry rules"
            assert league.roster_rules.league == key
            assert league.roster_rules.name == league.name  # messages say the league name
            assert league.roster_rules.dressed_skaters == 18, f"{key} skaters"
            assert league.roster_rules.dressed_goalies == 2, f"{key} goalies"
            # game per-league roster caps are not measurable from a save: no guessing
            assert league.roster_rules.max_roster is None, f"{key} max_roster"
        else:
            assert league.roster_rules is None, f"{key} must stay rule-less (info only)"
    assert LEAGUES["nhl"].roster_rules is NHL_ROSTER_RULES


def test_health_issues_nhl_legacy_wording_unchanged():
    # rules=None and NHL_ROSTER_RULES both fall back to the pre-issue-12 NHL
    # wording (these exact strings are pinned by the team-view tests too).
    for rules in (None, NHL_ROSTER_RULES):
        assert health_issues(rules, 18, 2) == []
        got = health_issues(rules, 0, 0, 1, ["F L"])
        assert got == ["0 skaters dressed (should be 18)", "0 goalies dressed (should be 2)",
                       "1 empty roster row(s)",
                       "on the team but without an NHL roster row (not dressable): F L"]


def test_health_issues_other_leagues_name_the_rule():
    ahl = LEAGUES["ahl"].roster_rules
    assert health_issues(ahl, 3, 1) == \
        ["3 skaters dressed (AHL rule: should be 18)", "1 goalies dressed (AHL rule: should be 2)"]
    assert health_issues(ahl, 18, 2) == []  # healthy under the league's rules


def test_health_issues_none_fields_are_skipped_and_max_roster_is_checked():
    quiet = RosterRules(league="x", name="X", dressed_skaters=None, dressed_goalies=None)
    assert health_issues(quiet, 0, 0, 3, ["F L"]) == \
        ["3 empty roster row(s)", "on the team but without a roster row (not dressable): F L"]
    capped = RosterRules(league="x", name="X", dressed_skaters=18, dressed_goalies=2, max_roster=20)
    assert health_issues(capped, 18, 2, 0, (), 21) == ["21 players on the roster (max 20 in X)"]
    assert health_issues(capped, 18, 2, 0, (), 20) == []


def test_teams_in_per_league_counts_and_bands():
    for key, count in EXPECTED_TEAM_COUNTS.items():
        refs = teams_in(key)
        assert len(refs) == count, f"{key}: {len(refs)} teams, expected {count}"
        numbers = [r.number for r in refs]
        expected = [n for lo, hi in LEAGUES[key].team_numbers for n in range(lo, hi + 1)]
        assert numbers == expected, f"{key} team-number order"


def test_teams_in_nhl_matches_tri_team0():
    refs = teams_in("nhl")
    assert [r.number for r in refs] == list(range(1, 33))
    tris = [r.tri for r in refs]
    assert len(set(tris)) == 32
    assert set(tris) == set(sync.TRI_TEAM0)  # tri codes are the keys of TRI_TEAM0
    for ref in refs:
        assert ref.tri == sync.TEAM_NAME[ref.number - 1]
    assert refs[0] == TeamRef(1, "Team 1", "ANA")
    assert refs[31] == TeamRef(32, "Team 32", "SEA")


def test_teams_in_without_names_uses_placeholders_and_no_tri_outside_nhl():
    refs = teams_in("ohl")
    assert all(r.tri is None for r in refs)
    assert refs[0] == TeamRef(99, "Team 99", None)
    assert refs[-1] == TeamRef(118, "Team 118", None)


def test_teams_in_with_caller_names():
    refs = teams_in("nhl", names={1: "Anaheim", 32: "Seattle"})
    assert refs[0].name == "Anaheim"
    assert refs[1].name == "Team 2"  # unsupplied numbers keep the placeholder
    assert refs[31].name == "Seattle"
    refs = teams_in("unknown", names={33: "Atlantic"})
    by_number = {r.number: r.name for r in refs}
    assert by_number[33] == "Atlantic"
    assert by_number[34] == "Team 34"


def test_teams_in_unknown_key_raises_value_error():
    with pytest.raises(ValueError, match="unknown league key"):
        teams_in("not_a_league")
