"""Jersey numbers (issue 13). A player's number is kept twice in the save: on the player (ubPc sVRt) and on his roster
spot (eGlu sVRt). On NHL teams the two always agree in the shipped rosters, and rostermod.swap_players carries both, so
every write here sets both. Two players on one team never share a number: an edit to a taken number is refused, and
after a move or a real-roster sync `settle` gives the player who has to give way a free number."""

FIRST, LAST = 1, 99
# order a free number is handed out in when a player has to give way: the 40s-90s first (rarely the "real" numbers of
# stars), then the teens to 30s, then 1-9 (goalies 1/30/31/35 are just numbers here: nothing in the save ties a range to a position)
PREFER = list(range(40, LAST + 1)) + list(range(10, 40)) + list(range(FIRST, 10))


def team_of(m, i):
    """1-based team number (dXSB) of player i; 0 = free agent."""
    return m.d.player_get(i, 'dXSB')


def teammates(m, t, but=None):
    """Named players on team t (never free agents: t = 0 has no numbers to clash), except `but`."""
    if not t: return []
    d = m.d
    return [p for p in range(d.P.n) if p != but and m.names[p][1] and d.player_get(p, 'dXSB') == t]


def worn(m, t, but=None):
    """{number: player} on team t, except `but`."""
    d = m.d
    return {d.player_get(p, 'sVRt'): p for p in teammates(m, t, but)}


def free_numbers(m, i):
    """Numbers player i can wear on his current team: 1-99 minus his teammates' numbers (his own is included)."""
    used = worn(m, team_of(m, i), but=i)
    return [n for n in range(FIRST, LAST + 1) if n not in used]


def check(m, i, n):
    """ValueError unless n is a number player i may wear on his team."""
    n = int(n)
    if not FIRST <= n <= LAST: raise ValueError('a jersey number must be %d-%d' % (FIRST, LAST))
    other = worn(m, team_of(m, i), but=i).get(n)
    if other is not None:
        raise ValueError('#%d is already worn by %s on this team; pick a free number' % (n, _name(m, other)))
    return n


def spots(m, i):
    """Player i's roster spots (eGlu rows in use, toWX > 0) on his current team. Rows not in use are left alone: in the
    shipped saves some keys reach thousands of unused rows of a team."""
    d = m.d
    if not team_of(m, i): return []
    return [r for r in d.roster_row(i) if d.get(d.E, d.ef, r, 'toWX') > 0]


def set_number(m, i, n):
    """Write number n on player i and on his roster spot on his current team. No checks (see `check`). -> old number."""
    d = m.d; old = d.player_get(i, 'sVRt')
    if old != n: d.player_put(i, 'sVRt', n)
    for r in spots(m, i):
        if d.get(d.E, d.ef, r, 'sVRt') != n: d.put(d.E, d.ef, r, 'sVRt', n)
    if old != n and getattr(m, 'edited', None) is not None: m.edited.add(i)     # counts as an edited player until Save
    return old


def settle(m, t, want=None, real=None, newcomers=()):
    """Make every number on team t unique. `want` {player: number} are set first (the real NHL numbers of the players being
    synced); the other players keep theirs unless it is now taken. Who gives way: a player not wearing his real number
    before one who does, and a newcomer (`newcomers`, just moved in) before a player who was already there. A player who gives way gets his number from `real` {player: number} if that is
    free, otherwise the first free number of PREFER. -> [(player, old, new)] of the numbers that changed."""
    d = m.d; want = dict(want or {}); real = real or {}
    d._maps = None                                 # the move before this changed roster keys: read the spots afresh
    on = teammates(m, t)
    if not on: return []
    fin = {}; taken = set()
    for p in on:                                   # wanted numbers first; two players wanting one number: the first keeps it
        n = want.get(p)
        if n is not None and FIRST <= n <= LAST and n not in taken:
            fin[p] = n; taken.add(n)
    rest = [p for p in on if p not in fin]
    # who keeps a shared number: a player wearing his real number (Levi's 27, not Graves's), then a resident before a newcomer
    rest.sort(key=lambda p: (real.get(p) != d.player_get(p, 'sVRt'), p in newcomers))
    losers = []
    for p in rest:
        n = d.player_get(p, 'sVRt')
        if FIRST <= n <= LAST and n not in taken: fin[p] = n; taken.add(n)
        else: losers.append(p)
    for p in losers:
        n = real.get(p)
        if n is None or not FIRST <= n <= LAST or n in taken:
            n = next((x for x in PREFER if x not in taken), None)
            if n is None: continue                 # 99 numbers taken: nothing free (cannot happen on a game roster)
        fin[p] = n; taken.add(n)
    out = []
    for p, n in fin.items():
        if d.player_get(p, 'sVRt') != n:         # only the players whose number changes are written
            out.append((p, set_number(m, p, n), n))
    return out


def keep_unique(m, fn):
    """Run fn() (a trade, replace or move), then settle the numbers on every team a player moved to: a player who moved
    in keeps his number unless a player already there wears it, then he takes a free one (Larkin to MTL, where Evans
    wears 71). -> (fn's result, log lines)."""
    d = m.d
    before = [d.player_get(p, 'dXSB') for p in range(d.P.n)]
    res = fn()
    moved = {p for p in range(d.P.n) if p >= len(before) or d.player_get(p, 'dXSB') != before[p]}
    log = []
    for t in sorted({team_of(m, p) for p in moved} - {0}):
        log += describe(m, settle(m, t, newcomers=moved), team_label(m, t))
    return res, log


def with_note(m, fn):
    """keep_unique for an action that returns a message: the number changes are added to it."""
    msg, log = keep_unique(m, fn)
    return msg + (' Numbers: ' + '; '.join(log) + '.' if log else '')


def team_label(m, t):
    import sync
    return sync.TEAM_NAME.get(t - 1, 'team %d' % t) if 1 <= t <= 32 else (m.club_name(t) or 'team %d' % t)


def describe(m, changes, team_label=None):
    """Log lines for `settle` results: 'Dylan Larkin: #71 → #89 (MTL)'."""
    return ['%s: #%d → #%d%s' % (_name(m, p), old, new, ' (%s)' % team_label if team_label else '')
            for p, old, new in changes if old != new]


def _name(m, p):
    f, l = m.names[p]
    return (f + ' ' + l).strip() or 'player %d' % p
