"""Side-by-side comparison of players and teams (issue #25, plan item 25).

Pure functions over the loaded model. The routes (POST /api/compare/players,
POST /api/compare/teams) call these and render their payloads; the frontend
draws the table and highlights the rows listed in ``diff_fields`` /
``diff_rows`` - a key is listed only when the column values differ, so the
highlighted rows are exactly the interesting ones. A cell that is N/A (a
goalie in a skater attribute row, a player with no rating for a field) never
forces a difference: only the values that exist are compared.
"""
import leagueteams
import sync
from leagues import LEAGUES, league_of

MIN = 2
MAX = 4

# Scalar fields of a player detail dict, by the row key the UI renders.
# 'club' falls back to the NHL team and then to nothing (an FA shows 'Free
# agent' in the UI via detail['club'] which is already set for him).
SCALAR_FIELDS = (
    ('ovr', lambda p: p['ovr']),
    ('age', lambda p: p['age']),
    ('pos', lambda p: p['pos']),
    ('hand', lambda p: p.get('hand')),
    ('pot', lambda p: p.get('pot')),
    ('role', lambda p: p.get('role')),
    ('number', lambda p: p.get('number')),
    ('club', lambda p: p.get('club') or p.get('team') or ''),
    ('league', lambda p: p.get('league')),
    ('birth_year', lambda p: p['bio']['birth_year']),
    ('draft_year', lambda p: p['bio']['draft_year']),
    ('xf', lambda p: frozenset((a['code'], a['level']) for a in p['xf'])),
)


def _check_list(items, what):
    if not isinstance(items, (list, tuple)):
        raise ValueError('%s: that is not a list of %s.' % (what, 'teams' if 'team' in what else 'players'))
    if not MIN <= len(items) <= MAX:
        raise ValueError('Pick %d to %d %s to compare (you picked %d).'
                         % (MIN, MAX, 'teams' if 'team' in what else 'players', len(items)))
    if len(set(items)) != len(items):
        raise ValueError('Each %s may appear once in the comparison.'
                         % ('team' if 'team' in what else 'player'))


def compare_players(m, ids):
    """Details of 2-4 players plus the row keys that differ across them.

    Attribute rows are keyed ``'attr:<key>'`` in diff_fields (a plain key is
    always a scalar row); the attribute rows shown are the union of the
    attributes present in the pick, so a skater-next-to-a-goalie table shows
    both attribute sets with N/A for the other's kind.
    """
    _check_list(ids, 'players')
    players = []
    for i in ids:
        if isinstance(i, bool) or not isinstance(i, int) or i < 0 or i >= m.d.P.n:
            raise ValueError('Player id %r is not a player of the loaded roster.' % (i,))
        if not m.rows(i)[0]:
            first, last = m.names[i]
            raise ValueError('%s %s has no ratings in the game, so there is nothing to compare.' % (first, last))
        players.append(m.detail(i))
    return {'players': players, 'diff_fields': player_diff_fields(players)}


def player_diff_fields(players):
    diffs = []
    for key, get in SCALAR_FIELDS:
        if len({get(p) for p in players}) > 1:
            diffs.append(key)
    for k in sorted({k for p in players for k in p['attrs']}):
        vals = {p['attrs'][k] for p in players if k in p['attrs']}
        if len(vals) > 1:
            diffs.append('attr:%s' % k)
    return diffs


def _team_payload(m, league, t):
    if league == 'nhl':
        if not isinstance(t, str) or t not in sync.TRI_TEAM0:
            raise ValueError('%r is not a team of the loaded NHL roster.' % (t,))
        return m.team(t)
    if isinstance(t, str):
        try:
            t = int(t)
        except ValueError:
            raise ValueError('Team number %r is not a number.' % (t,))
    lg = league_of(t)
    if lg is None:
        raise ValueError('Team %d belongs to no league.' % t)
    if lg.key != league:
        raise ValueError('Team %d is a %s team, not a %s one - team compare stays inside one league.'
                         % (t, lg.name, league))
    return m.team_by_number(t)


def compare_teams(m, league, teams):
    """Payloads for 2-4 teams of one league plus per-group totals/averages.

    Per group (F/D/G): count of rostered players, how many are dressed, and
    the overall/age sum and average of the dressed ones - the lineup that
    actually goes on the ice. A group with nobody dressed reports 0 sums and
    None averages. ``diff_rows`` lists the rendered row keys whose values
    differ across the teams (name, dressed counts, per-group stats, not-
    dressable and issue counts) so the view can highlight them.
    """
    if not isinstance(league, str) or league not in leagueteams.KNOWN_KEYS:
        raise ValueError('Unknown league %r (known: %s).' % (league, ', '.join(leagueteams.KNOWN_KEYS)))
    if league == 'unknown':
        raise ValueError('The "unknown" bucket has no teams to compare.')
    _check_list(teams, 'teams')
    out = []
    for t in teams:
        payload = _team_payload(m, league, t)
        payload['groups'] = group_stats(payload['players'])
        payload['issues_n'] = len(payload.get('issues') or [])
        payload['norow_n'] = len(payload.get('not_dressable') or [])
        out.append(payload)
    return {'league': league, 'league_name': LEAGUES[league].name,
            'teams': out, 'diff_rows': team_diff_rows(out)}


def group_stats(players):
    stats = {}
    for g in ('F', 'D', 'G'):
        dressed = [p for p in players if p.get('group') == g and p.get('dressed')]
        stats[g] = {'count': sum(1 for p in players if p.get('group') == g),
                    'dressed': len(dressed),
                    'ovr_sum': sum(p.get('ovr', 0) for p in dressed),
                    'ovr_avg': round(sum(p.get('ovr', 0) for p in dressed) / len(dressed), 1) if dressed else None,
                    'age_avg': round(sum(p.get('age', 0) for p in dressed) / len(dressed), 1) if dressed else None}
    return stats


TEAM_ROW_KEYS = (
    # m.team(tri) has no 'name' key (that comes from team_by_number), so the
    # NHL payload falls back to its team id (the tri shown on the team page).
    ('name', lambda p: p.get('name') or p['team']),
    ('dsk', lambda p: p['dressed_skaters']),
    ('dg', lambda p: p['dressed_goalies']),
    ('norow_n', lambda p: p['norow_n']),
    ('issues_n', lambda p: p['issues_n']),
) + tuple((g + '_' + f, (lambda g, f: lambda p: p['groups'][g][f])(g, f)) for g in 'FDG'
          for f in ('count', 'dressed', 'ovr_sum', 'ovr_avg', 'age_avg'))


def team_diff_rows(teams):
    return [key for key, get in TEAM_ROW_KEYS if len({get(p) for p in teams}) > 1]
