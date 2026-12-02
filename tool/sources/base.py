"""Common interface for roster sync sources (issue #17).

A Source is a read-only plugin: it fetches teams / players from one external
origin (Daily Faceoff line combinations, the static AHL rosters file, ...) and
declares which aspects it can sync (`capabilities`). A source never writes to
the save: it produces a change set (below), which the Sync page (#20) previews
and the user selectively applies.

Adding a league is a small plugin: one module in this package exposing a
`Source` subclass, registered in `__init__.py`. The name matcher is shared by
all sources - it re-exports dfo_match (normalisation, accents, nicknames); a
source that needs extra tie-breakers extends it (AHL adds date of birth in
`ahl_match.AhlMatcher`). Nothing is duplicated here.
"""
from dataclasses import dataclass, field

from dfo_match import Matcher, norm  # noqa: F401  shared matcher, re-exported for sources


@dataclass
class SrcPlayer:
    """One player as a source describes him; everything except name/pos may be empty."""
    name: str
    pos: str = ''              # e.g. 'LW' / 'C' / 'RW' / 'LD' / 'RD' / 'G' (DFO) or 'LW/C' (AHL file)
    shoots: str = ''           # 'L' / 'R' / ''
    dob: str = ''              # ISO date, '' when the source does not publish one
    stats: dict = field(default_factory=dict)     # {} when the source has no stats
    ratings: dict = field(default_factory=dict)   # e.g. {'ovr': 78}, {} when none
    extra: dict = field(default_factory=dict)     # source-specific (DFO injury status / line group)


@dataclass
class SrcTeam:
    name: str
    tri: str = ''              # NHL tri code when the source has one (AHL: '')
    slug: str = ''             # source-specific team key (DFO: the tri code, AHL: the team name)
    roster: list = field(default_factory=list)    # [SrcPlayer]
    lines: dict | None = None  # the source's line-combination data, None when it has none
    injuries: list = field(default_factory=list)  # [player names] the source lists as out


class Source:
    """Base class for a sync source. Subclasses set key / league / needs_network /
    capabilities and implement fetch_teams() (usually fetch_player() too)."""
    key = ''
    league = ''
    name = ''                  # human label for the UI (issue #20); defaults to the key
    needs_network = False
    capabilities = {'rosters': False, 'lines': False, 'injuries': False, 'stats': False}

    def fetch_teams(self):
        """-> [SrcTeam] for every team the source covers."""
        raise NotImplementedError

    def fetch_player(self, ref):
        """Look up one player by a source-specific ref (usually his full name). -> SrcPlayer or None."""
        raise NotImplementedError

    def changeset(self, m, teams=None):
        """What syncing `teams` (default: every team with data) would change in the open model `m`.
        -> ChangeSet. Read-only: never writes the save (the Sync page, #20, applies it)."""
        raise NotImplementedError

    def preview_info(self):
        """Extra info for the sync preview page (issue #20): source label, as-of stamp,
        a warning when the data is a fallback copy. {} when the source has none."""
        return {}


# ----------------------------------------------------------------- change set
# the shape #20 previews / selects / applies; sources only ever produce these
CHANGE_KINDS = ('add', 'move', 'remove', 'line', 'injury', 'note')


@dataclass
class Change:
    kind: str                      # one of CHANGE_KINDS
    team: str                      # tri code or the source's slug
    player: str                    # the player's name on the source side
    player_id: int | None = None   # matched in-game player id, None when unmatched
    detail: str = ''               # human-readable: slot, target team, reason


@dataclass
class ChangeSet:
    source: str
    league: str
    as_of: str = ''
    changes: list = field(default_factory=list)    # [Change]
    unmatched: list = field(default_factory=list)  # [dicts {'name','team','pos','detail'}] no game player matched; plain name strings are tolerated - the Sync preview normalizes them (issue #20)
