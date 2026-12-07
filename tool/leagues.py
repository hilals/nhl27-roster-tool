"""League registry: which team numbers belong to which league (plan item 07, issue #7).

Built from docs/leagues.md (plan item 06, measured from read-only copies of
test slots RC5/RC6; re-measured for NHL 27 in issue 19 from a read-only RC1
copy - see the "NHL 27" section of docs/leagues.md). The save contains no
league/conference/division table of any kind (see "Table-list findings" in
docs/leagues.md), so membership is hard-coded here as team-number bands.
Re-run scripts/dump_leagues.py on a test slot to re-verify the bands before
trusting them on a new game version.

TEAM NUMBER CONVENTION (easy to get wrong)
    This module works in team numbers = the `dXSB` value = team index + 1.
    `sync.TRI_TEAM0` and `lineup.Team` use the 0-based "team0" index instead:
    ANA is team0 0 = team number 1 here; SEA is team0 31 = team number 32.
    Convert with team0_of() / number_of().

league_of() contract (see also the module-level UNKNOWN note below)
    - a team number inside a league's band -> that league;
    - any other in-save team number that belongs to no league, i.e. the
      documented special bands 33-36, 160-161, 268-278, 316-317, 394-396,
      401-600 and 722-997 -> LEAGUES["unknown"];
    - 0 (free agent) -> LEAGUES["unknown"];
    - negative numbers -> LEAGUES["unknown"];
    - numbers above 997 -> LEAGUES["unknown"] (NHL 27 kOtt carries 587 records
      with buDa up to team 997; dXSB is 10 bits, so 998-1023 are representable
      but carry no team in the checked save).
    With the current table league_of() therefore always returns a League;
    the `None` in the signature is kept for the issue #7 API shape in case a
    future table revision leaves a number unclassified.

No save access and no GUI: this is a pure data module. Later issues pass
kOtt names to teams_in() via its `names` argument.
"""
import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sync import TEAM_NAME  # noqa: E402  inverse of sync.TRI_TEAM0 (team0 -> tri)

_TIER_DOC = """Tier is set only where the doc/ROADMAP gives one (NHL=1, AHL=2, ECHL=3); None elsewhere."""


@dataclass(frozen=True)
class RosterRules:
    """Per-league roster health rules (issue #12, plan item 12).

    One instance per league that has measurable rules: what a healthy team of
    the league has in the game, as far as the tool can verify from a save. A
    field set to None is "no rule" - the health check is skipped (the listing
    stays info-only). The dressed counts below are the measured values from
    the issue #51 lines-readability spike (docs/lines-readability.md, read-only
    copies of test slots RC5/RC6): every own-held league shows exactly 20
    dressed rows on every team that has rows, and with the uniform 20-slot
    line layout (12 forward + 6 defence + 2 goalie slots, tool/slotmap.py)
    that is 18 skaters + 2 goalies. `max_roster` is None for every league:
    the game's per-league roster caps are not measurable from a save and the
    issue forbids guessing them (docs/leagues.md, "Roster rules"). The line
    structure itself is one layout measured identical across all leagues, so
    it is deliberately not a per-league field here.
    """

    league: str
    name: str
    dressed_skaters: int | None
    dressed_goalies: int | None
    max_roster: int | None = None


@dataclass(frozen=True)
class League:
    """One league band. `team_numbers` is a tuple of inclusive (lo, hi) team-number pairs."""

    key: str
    name: str
    team_numbers: tuple[tuple[int, int], ...]
    tier: int | None
    playable: bool
    notes: str
    roster_rules: RosterRules | None = None  # per-league health rules (issue #12); None = no rules, info only
    # issue 22: lines can be edited although the league has no roster rules. Its roster rows hold players of other
    # clubs (a national team's rows point at NHL players), so the lines editor reads each slot's player from the row,
    # not from the player's club. No roster rules on purpose: the offseason wizard, Check all lines and Repair lines
    # keep leaving these teams alone.
    lines_from_rows: bool = False

    def has(self, number: int) -> bool:
        return any(lo <= number <= hi for lo, hi in self.team_numbers)


@dataclass(frozen=True)
class TeamRef:
    """One team: its team number, a display name, and (NHL only) its tri code."""

    number: int
    name: str
    tri: str | None


#: The NHL keeps its pre-issue-12 rules and the legacy wording byte for byte
#: (the tests pin those exact strings); every other league with rules names
#: its league in the messages instead (issue #12).
NHL_ROSTER_RULES = RosterRules(league="nhl", name="NHL", dressed_skaters=18, dressed_goalies=2)


LEAGUES: dict[str, League] = {
    "nhl": League(
        key="nhl", name="NHL", team_numbers=((1, 32),), tier=1, playable=True,
        notes=("NHL 27 (issue 19): 32 clubs, all with roster rows; all names match NHL clubs "
               "(sync.TEAM_NAME). tri codes come from sync.TRI_TEAM0 (team0 = team number - 1)."),
        roster_rules=NHL_ROSTER_RULES,  # 18 skaters + 2 goalies dressed, as before issue #12
    ),
    "ahl": League(
        key="ahl", name="AHL", team_numbers=((37, 68),), tier=2, playable=True,
        notes="NHL 27: 32 teams, all with roster rows.",
        roster_rules=RosterRules(league="ahl", name="AHL", dressed_skaters=18, dressed_goalies=2),
    ),
    "echl": League(
        key="echl", name="ECHL", team_numbers=((69, 98),), tier=3, playable=True,
        notes=("NHL 27: 30 teams (Adirondack ... Worcester, plus 97 Tahoe and 98 Greensboro), "
               "all with roster rows. The old table ended the band at 96 and filed "
               "Tahoe/Greensboro with the next league."),
        roster_rules=RosterRules(league="echl", name="ECHL", dressed_skaters=18, dressed_goalies=2),
    ),
    "ohl": League(
        key="ohl", name="OHL", team_numbers=((99, 118),), tier=None, playable=True,
        notes=("NHL 27: 20 teams (Barrie ... Windsor), all with roster rows. The old table had "
               "OHL at 97-116, but 97/98 are ECHL in NHL 27."),
        roster_rules=RosterRules(league="ohl", name="OHL", dressed_skaters=18, dressed_goalies=2),
    ),
    "qmjhl": League(
        key="qmjhl", name="QMJHL", team_numbers=((119, 136),), tier=None, playable=True,
        notes="NHL 27: 18 teams (Newfoundland ... Victoriaville), all with roster rows.",
        roster_rules=RosterRules(league="qmjhl", name="QMJHL", dressed_skaters=18, dressed_goalies=2),
    ),
    "whl": League(
        key="whl", name="WHL", team_numbers=((137, 159),), tier=None, playable=True,
        notes=("NHL 27: 23 teams (Brandon ... Penticton), all with roster rows. 157/158 "
               "(Victoria, Wenatchee) are WHL clubs here - the old Top Prospects numbers "
               "are ordinary WHL teams in NHL 27."),
        roster_rules=RosterRules(league="whl", name="WHL", dressed_skaters=18, dressed_goalies=2),
    ),
    "top_prospects": League(
        key="top_prospects", name="Top Prospects", team_numbers=(), tier=None, playable=True,
        notes=("No Top Prospects teams exist in NHL 27 (issue 19, measured): the old 157/158 "
               "band is now WHL Victoria/Wenatchee. The key is kept with an empty band so "
               "references by name keep working; the Teams tab hides leagues with no teams."),
    ),
    "swedish_2nd": League(
        key="swedish_2nd", name="Swedish 2nd tier", team_numbers=((162, 175),), tier=None, playable=True,
        notes=("NHL 27: 14 teams (Nybro ... Vimmerby), all with roster rows. 160-161 are "
               "empty (no kOtt record, no players) and stay 'unknown'."),
        roster_rules=RosterRules(league="swedish_2nd", name="Swedish 2nd tier", dressed_skaters=18, dressed_goalies=2),
    ),
    "shl": League(
        key="shl", name="SHL", team_numbers=((176, 189),), tier=None, playable=True,
        notes="NHL 27: 14 teams, all with roster rows.",
        roster_rules=RosterRules(league="shl", name="SHL", dressed_skaters=18, dressed_goalies=2),
    ),
    "liiga": League(
        key="liiga", name="Liiga", team_numbers=((190, 206),), tier=None, playable=True,
        notes="NHL 27: 17 teams (Jokerit ... Espoo), all with roster rows.",
        roster_rules=RosterRules(league="liiga", name="Liiga", dressed_skaters=18, dressed_goalies=2),
    ),
    "del": League(
        key="del", name="DEL", team_numbers=((207, 220),), tier=None, playable=True,
        notes="NHL 27: 14 teams, all with roster rows.",
        roster_rules=RosterRules(league="del", name="DEL", dressed_skaters=18, dressed_goalies=2),
    ),
    "czech": League(
        key="czech", name="Czech", team_numbers=((221, 234),), tier=None, playable=True,
        notes="NHL 27: 14 teams (Brno ... Vítkovice), all with roster rows.",
        roster_rules=RosterRules(league="czech", name="Czech", dressed_skaters=18, dressed_goalies=2),
    ),
    "swiss_nl": League(
        key="swiss_nl", name="Swiss NL", team_numbers=((235, 248),), tier=None, playable=True,
        notes="NHL 27: 14 teams (Kloten ... Zug), all with roster rows.",
        roster_rules=RosterRules(league="swiss_nl", name="Swiss NL", dressed_skaters=18, dressed_goalies=2),
    ),
    "mixed_europe": League(
        key="mixed_europe", name="Mixed European league", team_numbers=((249, 267),), tier=None, playable=True,
        notes=("NHL 27: 19 teams - Austrian, Italian, Hungarian, Slovak, Danish, French, Norwegian "
               "and Polish clubs (Milan, Bolzano, Black Wings ... Tychy), all with roster rows. "
               "The old label is kept. 268-270 are empty shells and 271-273 stay 'unknown' "
               "(271 US College Selects holds 20 players but stays unknown by decision)."),
        roster_rules=RosterRules(league="mixed_europe", name="Mixed European league", dressed_skaters=18, dressed_goalies=2),
    ),
    "classic": League(
        key="classic", name="Classic / legends / all-time", team_numbers=((279, 315),), tier=None, playable=True,
        notes=("NHL 27: club legends 279-311 (current NHL club names + Hartford + Minnesota + "
               "Quebec) and the all-time teams 312-315 (East / West / All-Star / Grit, nearly "
               "empty). The old 269-278 shells stay 'unknown'."),
        lines_from_rows=True,
    ),
    "national": League(
        key="national", name="National teams", team_numbers=((318, 381),), tier=None, playable=True,
        notes=("NHL 27: four stacked blocks of country names (Austria ... France), 64 team "
               "numbers. No All-Time and no PWHL city is inside this band (the old table "
               "mixed them in). The game's international players hold a roster row here at "
               "the same time as their club row."),
        lines_from_rows=True,
    ),
    "pwhl": League(
        key="pwhl", name="PWHL", team_numbers=((382, 393),), tier=None, playable=True,
        notes=("NHL 27: a new league (issue 19), no roster rules; lines editable from the rows "
               "(issue 22). 12 clubs named by city: Minnesota, Montreal, New York, Ottawa, Toronto, "
               "Vancouver, Seattle, Boston, Detroit, Las Vegas, Hamilton, San Jose."),
        lines_from_rows=True,
    ),
    "chel": League(
        key="chel", name="World of CHEL", team_numbers=((397, 400),), tier=None, playable=False,
        notes=("NHL 27: mode teams CHEL1-4 (397-400), all empty shells (0 players). "
               "playable=False: no usable roster data; a later issue may flip the flag "
               "once lines work is verified here."),
    ),
    "circuit": League(
        key="circuit", name="Circuit", team_numbers=((601, 721),), tier=None, playable=False,
        notes=("NHL 27: Circuit 1-5 Team 1-20 (601-700, the numbers are scrambled inside each "
               "circuit), Circuit 9 Team 1-12 (706-717) and Circuit 8 (719-721); a few mode "
               "shells sit inside the range (Team Hughes, Cinco De Mayo, Superheroes, Evil "
               "Cyborgs CPU, Blues, Blackhawks, ProAm). 722 and above are 'unknown'. "
               "playable=False; a later issue may flip the flag once lines work is verified here."),
    ),
    "circuit_9": League(
        key="circuit_9", name="Circuit 9", team_numbers=(), tier=None, playable=False,
        notes=("The old 501/502 band no longer exists in NHL 27 (issue 19): those two numbers "
               "carry 22 players each but no kOtt name (they are 'unknown' now), and the named "
               "Circuit 9 teams moved into the circuit band (706-717). The key is kept with an "
               "empty band so references by name keep working."),
    ),
    "unknown": League(
        key="unknown", name="Unknown / special (non-league)",
        team_numbers=((33, 36), (160, 161), (268, 278), (316, 317), (394, 396), (401, 600), (722, 997)),
        tier=None, playable=False,
        notes=("NHL 27 team numbers that belong to no league (issue 19, measured): 33-36 = NHL "
               "division names (Atlantic, Central, Metropolitan, Pacific; 0 players; purpose "
               "UNCONFIRMED - probably a playoff division-bracket template); 160-161 and "
               "316-317 = empty (no kOtt record, no players); 268-278 = empty shells (Davos, "
               "Frölunda, Mannheim, US College Selects, Ilves, SCL) - 271 US College Selects "
               "holds 20 players but stays unknown by decision; 394-396 = Mascots East / "
               "Mascots West / Fridge Raiders; 401-600 = no kOtt records (a few numbers hold "
               "players: 432-444, 478, 501, 502, 548-571, 592 - shown as 'Team N'); 722-997 = "
               "$-shells ($PACIFIC, $BURNABY), mode teams (EASHL, HUT, Hockey Canada ...) and "
               "empty numbers (a few hold players: 816-987). league_of() also returns this "
               "entry for 0 (free agent), negative numbers and numbers above 997, which are "
               "not team numbers in the checked save."),
    ),
}

#: With the current table, any int not in a league band (including 0, negatives and >997)
#: classifies as the explicit "unknown" entry instead of being left unclassified.
UNKNOWN = LEAGUES["unknown"]


def health_issues(rules, dsk, dg, empty_rows=0, norow_names=(), roster_n=None):
    """Issue strings for one team's state under `rules` (issue #12, plan item 12).

    dsk / dg = dressed skaters / goalies, empty_rows = roster rows without a
    player on them, norow_names = team players without a roster row (display
    names), roster_n = roster size (for the max_roster rule). `rules=None`
    falls back to NHL_ROSTER_RULES, which reproduces the pre-issue-12 NHL
    wording byte for byte (the tests pin those exact strings). Any other rule
    set phrases the same checks as "<league name> rule" messages and skips the
    checks whose value is None, so a league with no rules (classic, national,
    chel, circuit, circuit_9, unknown) never reports a problem. Returns []
    when the team is healthy under its rules.
    """
    if rules is None or rules is NHL_ROSTER_RULES:
        issues = []
        if dsk != NHL_ROSTER_RULES.dressed_skaters:
            issues.append(f"{dsk} skaters dressed (should be {NHL_ROSTER_RULES.dressed_skaters})")
        if dg != NHL_ROSTER_RULES.dressed_goalies:
            issues.append(f"{dg} goalies dressed (should be {NHL_ROSTER_RULES.dressed_goalies})")
        if NHL_ROSTER_RULES.max_roster is not None and roster_n is not None and roster_n > NHL_ROSTER_RULES.max_roster:
            issues.append(f"{roster_n} players on the roster (max {NHL_ROSTER_RULES.max_roster})")
        if empty_rows:
            issues.append(f"{empty_rows} empty roster row(s)")
        if norow_names:
            issues.append("on the team but without an NHL roster row (not dressable): " + ", ".join(norow_names))
        return issues
    issues = []
    if rules.dressed_skaters is not None and dsk != rules.dressed_skaters:
        issues.append(f"{dsk} skaters dressed ({rules.name} rule: should be {rules.dressed_skaters})")
    if rules.dressed_goalies is not None and dg != rules.dressed_goalies:
        issues.append(f"{dg} goalies dressed ({rules.name} rule: should be {rules.dressed_goalies})")
    if rules.max_roster is not None and roster_n is not None and roster_n > rules.max_roster:
        issues.append(f"{roster_n} players on the roster (max {rules.max_roster} in {rules.name})")
    if empty_rows:
        issues.append(f"{empty_rows} empty roster row(s)")
    if norow_names:
        issues.append("on the team but without a roster row (not dressable): " + ", ".join(norow_names))
    return issues


def league_of(team_number: int) -> League | None:
    """Classify a team number (dXSB value, see module docstring) into a league.

    Returns the league whose band contains `team_number`, or LEAGUES["unknown"]
    for everything else (documented in the module docstring: in-save gaps, 0,
    negatives and >577 all land in "unknown"). `None` is not produced by the
    current table; it is kept in the return type for the issue #7 API shape.
    """
    for league in LEAGUES.values():
        if league is UNKNOWN:
            continue
        if league.has(team_number):
            return league
    return UNKNOWN


def teams_in(league_key: str, names: Mapping[int, str] | None = None) -> list[TeamRef]:
    """All teams of a league as TeamRef(number, name, tri), in team-number order.

    This module does not read a save: `names` is an optional {team_number: name}
    mapping supplied by the caller (later issues pass the kOtt names); without
    it each team gets a placeholder name like "Team 97". `tri` is the NHL
    three-letter code from sync.TRI_TEAM0 (shifted by +1 for team numbers) for
    "nhl" teams only, else None. Raises ValueError for an unknown league key.
    """
    try:
        league = LEAGUES[league_key]
    except KeyError:
        raise ValueError(
            f"unknown league key {league_key!r}; known keys: {', '.join(LEAGUES)}"
        ) from None
    out = []
    for lo, hi in league.team_numbers:
        for number in range(lo, hi + 1):
            tri = TEAM_NAME.get(number - 1) if league.key == "nhl" else None
            name = names.get(number) if names is not None else None
            if name is None:
                name = f"Team {number}"
            out.append(TeamRef(number, name, tri))
    return out


def team0_of(number: int) -> int:
    """Team number (dXSB) -> the 0-based team0 index used by sync.TRI_TEAM0 / lineup.Team."""
    return number - 1


def number_of(team0: int) -> int:
    """0-based team0 index -> team number (dXSB)."""
    return team0 + 1


def lines_editable(lg):
    """True when the lines editor may open and write this league's teams (issue 22): a league with roster rules
    (the club leagues), or one whose lines are read from the roster rows (classic, national, PWHL)."""
    return lg is not None and lg.playable and (lg.roster_rules is not None or lg.lines_from_rows)
