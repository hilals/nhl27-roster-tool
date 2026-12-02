"""Manual league rosters as sync sources (issue #22, plan item 22).

One generic source per league that has no acceptable automated feed. The
#18/#22 source reviews (docs/sync-sources.md, section 6) found, league by
league, that either the site's terms ban automated access, no readable ToS
could be verified, or no machine-readable league-wide roster feed exists -
so the user maintains a plain-text file in the EXACT format of
data/ahl_rosters.txt (`== <club name>` section lines, `name|pos|dob` player
lines, `#` comments) at `data/manual_rosters_<league>.txt`, and the tool
syncs from it through the shared issue #19 plan / changeset / apply
machinery (sources/ahl_sync.py) - the same one the AHL source uses.

The per-league files are the user's own local data: gitignored, never
committed (DATA_POLICY.md - league rosters are third-party data; only the
empty placeholder template is committed). An absent file means the source
simply has no data: the Sync page shows what to do, it never errors.

Rosters only: the file carries no lines, injuries or stats, so this source
declares `rosters` alone. Section names must be the club names the game
knows (the kOtt names - the Teams tab shows them); a section the save has
no club for is noted and its players listed as unmatched, never created on
a team that does not exist.
"""
import os, time

from ahl_match import load_ahl      # the shared parser: the file format is the ahl_rosters.txt one

from . import base

_DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '..', 'data')

#: league key (the tool/leagues.py key) -> human name, in the issue's order of value
MANUAL_LEAGUES = {
    'echl': 'ECHL',
    'ohl': 'OHL',
    'whl': 'WHL',
    'qmjhl': 'QMJHL',
    'shl': 'SHL (Sweden)',
    'liiga': 'Liiga (Finland)',
    'del': 'DEL (Germany)',
    'swiss_nl': 'Swiss National League',
    'czech': 'Czech league',
}

#: league key -> the data file the source reads (local-only, gitignored)
FILES = {key: 'manual_rosters_%s.txt' % key for key in MANUAL_LEAGUES}


class ManualCsvSource(base.Source):
    """Rosters for one league from the user's manual file (issue #22).
    Static, offline, rosters only: a file with no lines, injuries or stats
    cannot sync them, so the source declares `rosters` alone."""
    key = ''
    league = ''
    name = ''
    file = ''
    needs_network = False
    capabilities = {'rosters': True, 'lines': False, 'injuries': False, 'stats': False}

    def path(self):
        """Absolute path of this league's manual rosters file."""
        return os.path.join(_DATA_DIR, self.file)

    def fetch_teams(self):
        """-> [SrcTeam], one per file section (empty when the file is absent:
        the source has no data, and the Sync page shows the guidance)."""
        out = []
        for name, players in load_ahl(self.path()).items():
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
        """Last modification of the file as YYYY-MM-DD ('' when absent)."""
        if not os.path.isfile(self.path()):
            return ''
        return time.strftime('%Y-%m-%d', time.localtime(os.path.getmtime(self.path())))

    def changeset(self, m, teams=None):
        """The issue #19 change set (the shared ahl_sync core) for this
        league's file. With no teams given they come from fetch_teams();
        when the file is absent there is no data and the change set is
        empty, not an error."""
        if teams is None:
            teams = self.fetch_teams()
        if not teams:
            return base.ChangeSet(source=self.key, league=self.league)
        from . import ahl_sync
        return ahl_sync.changeset(m, teams, as_of=self._as_of(), source_key=self.key, league=self.league)


def _make(key):
    """The ManualCsvSource class for one manual league file."""
    return type('ManualCsvSource%s' % (key[:1].upper() + key[1:]), (ManualCsvSource,), {
        'key': key, 'league': key, 'file': FILES[key],
        'name': '%s rosters (manual CSV)' % MANUAL_LEAGUES[key]})


#: key -> the ManualCsvSource class for that league's manual file
SOURCES = {key: _make(key) for key in MANUAL_LEAGUES}
