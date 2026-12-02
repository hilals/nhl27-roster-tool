"""AHL rosters as a sync source (issue #17; change sets land in issue #19).

Wraps the static file data/ahl_rosters.txt (parsed by ahl_match.load_ahl) in
the common Source interface: one section per team, entries are `name|pos|dob`.
The file is local data (not on every machine, and a scrape - see
DATA_POLICY.md), so when it is absent fetch_teams() returns an empty list
rather than an error: the source simply has no data, and a change set built
from it is empty (the GUI shows what to do instead of failing).

Rosters only: the file has no lines, injuries or stats, so this source
declares `rosters` alone. Section names are the source-side club names;
ahl_match.GAME_NAME maps them to the in-game club where the two differ
(Bridgeport -> Hamilton).
"""
import os, time

from ahl_match import load_ahl

from . import base

_DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '..', 'data', 'ahl_rosters.txt')


class AhlSource(base.Source):
    """AHL rosters from data/ahl_rosters.txt. Static, offline, rosters only."""
    key = 'ahl'
    league = 'ahl'
    name = 'AHL rosters (static file)'
    needs_network = False
    capabilities = {'rosters': True, 'lines': False, 'injuries': False, 'stats': False}

    def fetch_teams(self):
        """-> [SrcTeam], one per file section (empty when data/ahl_rosters.txt is absent)."""
        out = []
        for name, players in load_ahl().items():
            roster = [base.SrcPlayer(name=n, pos=pos, dob=dob) for n, pos, dob in players]
            out.append(base.SrcTeam(name=name, slug=name, tri='', roster=roster))
        return out

    def fetch_player(self, ref):
        """ref = the full name exactly as written in the file. -> SrcPlayer or None."""
        for t in self.fetch_teams():
            for p in t.roster:
                if p.name == ref:
                    return p
        return None

    def _as_of(self):
        """Last modification of the static file as YYYY-MM-DD ('' when absent)."""
        if not os.path.isfile(_DATA):
            return ''
        return time.strftime('%Y-%m-%d', time.localtime(os.path.getmtime(_DATA)))

    def changeset(self, m, teams=None):
        """The issue #19 change set for this source (pure core in ahl_sync).
        With no teams given they come from fetch_teams(); when the static file
        is absent there is no data and the change set is empty, not an error.
        """
        if teams is None:
            teams = self.fetch_teams()
        if not teams:
            return base.ChangeSet(source=self.key, league=self.league)
        from . import ahl_sync
        return ahl_sync.changeset(m, teams, as_of=self._as_of(), source_key=self.key)
