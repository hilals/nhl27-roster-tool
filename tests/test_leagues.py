"""League registry tests (plan item 07, issue #7).

Pure data checks: no game installed, no save opened (CI has neither).
"""
import pytest

import leagues
import sync
from leagues import LEAGUES, NHL_ROSTER_RULES, RosterRules, TeamRef, health_issues, league_of, number_of, team0_of, teams_in

# Per-league team counts = number of team numbers in each band, per docs/leagues.md
# (issue 06 corrected ranges). Note the corrected bands cover more numbers than the
# baseline's stated-range team counts: ohl 20 (18 with players + shells 97/98),
# swedish_2nd 14 (10 with players + shells 159-162), national 74 (379 excluded:
# "Mascots East" mislabel), circuit 40 (Circuit 1 = 386-405, Circuit 2 = 406-425).
EXPECTED_TEAM_COUNTS = {
    "nhl": 32,
    "ahl": 32,
    "echl": 28,
    "ohl": 20,
    "qmjhl": 18,
    "whl": 22,
    "top_prospects": 2,
    "swedish_2nd": 14,
    "shl": 14,
    "liiga": 15,
    "del": 14,
    "czech": 14,
    "swiss_nl": 14,
    "mixed_europe": 25,
    "classic": 34,
    "national": 74,
    "chel": 4,
    "circuit": 40,
    "circuit_9": 2,
    "unknown": 159,  # 33-36, 269-270, 379-381, 426-500, 503-577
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
        32: "nhl", 37: "ahl", 268: "mixed_europe", 271: "classic",
        378: "national", 382: "chel", 425: "circuit", 501: "circuit_9",
        502: "circuit_9", 503: "unknown", 578: "unknown",
    }
    for number, key in expected.items():
        assert league_of(number).key == key, f"number {number} -> {league_of(number).key}, wanted {key}"


def test_every_number_1_to_577_returns_a_league():
    # Acceptance: every number 1..577 is classified or explicitly "unknown" (never None).
    for number in range(1, 578):
        assert league_of(number) is not None


def test_no_number_1_to_577_belongs_to_two_leagues():
    for number in range(1, 578):
        owners = [league for league in LEAGUES.values() if league.has(number)]
        assert len(owners) == 1, f"number {number} in {[l.key for l in owners]}"


def test_all_bands_exactly_cover_1_to_577():
    covered = set()
    for league in LEAGUES.values():
        for lo, hi in league.team_numbers:
            band = set(range(lo, hi + 1))
            assert not (covered & band), f"overlap with {league.key} at {sorted(covered & band)[:5]}"
            covered |= band
    assert covered == set(range(1, 578))


def test_out_of_save_numbers_and_specials_go_to_unknown():
    for number in (0, -1, -37, 578, 603, 1023, 1024):
        assert league_of(number) is leagues.UNKNOWN, f"number {number}"
    # the explicit special in-save numbers
    for number in list(range(33, 37)) + [269, 270] + list(range(379, 382)) + [426, 427, 500]:
        assert league_of(number) is leagues.UNKNOWN, f"number {number}"


def test_special_numbers_keep_their_real_leagues():
    # 501/502 are circuit_9 teams inside the 466-506 shell block, not unknown.
    assert league_of(501).key == "circuit_9"
    assert league_of(502).key == "circuit_9"
    # boundary pairs around the corrected ranges
    assert league_of(97).key == "ohl" and league_of(96).key == "echl"
    assert league_of(159).key == "swedish_2nd" and league_of(158).key == "top_prospects"
    assert league_of(378).key == "national" and league_of(379).key == "unknown"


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
    "nhl", "ahl", "echl", "ohl", "qmjhl", "whl", "top_prospects",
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
    assert refs[0] == TeamRef(97, "Team 97", None)
    assert refs[-1] == TeamRef(116, "Team 116", None)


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
