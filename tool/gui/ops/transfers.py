"""Trade and replace: two players swap roster rows between teams (issue #3: moved from ops.py).
Also move_to / plan_move: a generalised move between any two teams of any league,
including free agents (issue #13, plan item 13)."""
import collections
import sync, lineup, leagues
from .common import G_, _label, _mark, _team_of, _has_row, _same_kind, _spare_fas
from .lines import lines_state

def trade(m, a, b):
    """a and b trade places (team, parent club, roster row incl. line spot). Same position group only."""
    if a == b: raise ValueError('pick two different players')
    ga, gb = G_(m.summary(a)['pos']), G_(m.summary(b)['pos'])
    if ga != gb: raise ValueError('trade a forward for a forward, a defenceman for a defenceman, a goalie for a goalie (they swap roster rows)')
    tma, ta = _team_of(m, a); tmb, tb = _team_of(m, b)
    if ta == tb: raise ValueError('both players are on the same team')
    lineup.swap_rows(tma, a, b)
    na, nb = m.summary(a), m.summary(b)
    _mark(m, [a, b], 'Trade', f'{_label(m, a)} <-> {_label(m, b)}')
    m.sidx_structural()   # issue #34: both players changed team/league/club
    return f'{_label(m, a)} is now with {na["team"] or na.get("club")}, {_label(m, b)} with {nb["team"] or nb.get("club")}. Each took the other\'s line spot.'

def replace(m, out, inn):
    """`inn` (free agent / any player without a row on that team) takes `out`'s roster row; `out` goes to inn's old team or becomes a free agent."""
    if out == inn: raise ValueError('pick two different players')
    if G_(m.summary(out)['pos']) != G_(m.summary(inn)['pos']): raise ValueError('same position group only (forward / defence / goalie)')
    tm, t = _team_of(m, out); d = m.d
    ti = d.player_get(inn, 'dXSB')
    if ti == t: raise ValueError('he is already on that team')
    par = d.player_get(out, 'dbBW') if t > 32 else None
    if ti >= 1 and lineup.Team(m, ti - 1).row_of(inn, ti - 1) is not None:
        lineup.swap_rows(tm, out, inn); how = f'{_label(m, out)} went to his old team'
    else:
        lineup.remap_in(tm, inn, out, parent=par); how = f'{_label(m, out)} is now a free agent'
    _mark(m, [inn, out], 'Replace', f'{_label(m, inn)} in, {_label(m, out)} out')
    m.sidx_structural()   # issue #34: inn takes out's team, out moves or is released
    return f'{_label(m, inn)} took the roster row; {how}.'


def _send_down_choice(m, pl, x, tri, real):
    """Who on `tri`'s NHL roster goes down to the farm team to make room for x, and why. In order: a player who is not on
    the team's real roster; else a real player who is out injured (Daily Faceoff, m._injured); else the weakest healthy
    real player, but only if he is weaker than x (moving a worse player up would only push a better one down).
    Within a tier the same position kind as x first, then the lowest overall. -> (player id, reason) or (None, None)."""
    injured = getattr(m, '_injured', None) or set()
    xs = m.summary(x); xo = xs.get('ovr') or 0
    tiers = (([p for p in pl if real.get(p['id']) != tri], 'not on the real %s roster' % tri),
             ([p for p in pl if real.get(p['id']) == tri and p['id'] in injured], 'injured'),
             ([p for p in pl if real.get(p['id']) == tri and p['id'] not in injured and (p.get('ovr') or 0) < xo], 'weaker than %s' % _label(m, x)))
    for cands, why in tiers:
        if cands:
            best = min(cands, key=lambda p: (not _same_kind(p['pos'], xs['pos']), p.get('ovr') or 0))
            return best['id'], why
    return None, None


def _set_owner(m, A, ids):
    """A player on an NHL team is owned by that team; on an AHL team by its NHL affiliate (ahl_apply.Ahl majority rule).
    lineup.swap_rows swaps the owners too, which left a sent-down player owned by someone else's club."""
    d = m.d
    for i in ids:
        t = d.player_get(i, 'dXSB')
        own = t if 1 <= t <= 32 else (A.parent.get(t - 1) if 37 <= t <= 68 else None)
        if own and d.player_get(i, 'dbBW') != own:
            d.player_put(i, 'dbBW', own)


def _bump_in(m, x, tri, g, real):
    """`tri` has no spare player of that position, so one of its own players goes down to its AHL affiliate (parent = the NHL
    club) and x takes his roster row and line spot. Who goes down: see _send_down_choice (not on the real roster, then
    injured, then the weakest healthy player if he is weaker than x). If x is already on that farm team, the two simply swap.
    Otherwise a spare AHL player of the affiliate goes to x's old team, and if x came from an NHL team, that team's best real
    player of the group who is parked in the AHL moves up into the row x left. Any failure restores the roster exactly as it was."""
    from ahl_apply import Ahl
    from .sync_ops import _ahl
    d = m.d; A = _ahl(m); T1 = sync.TRI_TEAM0[tri] + 1; C = d.player_get(x, 'dXSB'); kind = {'F': 'forward', 'D': 'defenceman', 'G': 'goalie'}[g]
    pl = [p for p in lines_state(m, tri)['players'] if p['group'] == g and p['id'] != x]
    if not pl: raise ValueError('%s has no %s on its NHL roster to make room' % (tri, kind))
    y, why = _send_down_choice(m, pl, x, tri, real)
    if y is None:
        raise ValueError('no room on %s: every %s there is a healthy real %s player at least as good as %s, so he stays where he is'
                         % (tri, kind, tri, _label(m, x)))
    t0 = next((t for t, p in A.parent.items() if p == T1), None)
    if t0 is None: raise ValueError('%s has no farm team in the game' % tri)
    on_farm = C == t0 + 1                       # x already plays for this club's farm team: x and y just swap
    z = None
    if not on_farm:
        occ = A.occupants(t0); protected = set(A.nhl) | set(Ahl.realset) | set(real)
        zs = [v for v in occ if v not in protected and G_(m.summary(v)['pos']) == g]
        if not zs: raise ValueError("%s's farm team (%s) has no spare %s to take %s's place - release or move one of its %ss first" % (tri, A.sy.tname.get(t0), kind, _label(m, y), kind))
        z = min(zs, key=lambda v: (d.player_get(v, 'dbBW') != 0, m.summary(v).get('ovr', 0)))
    snap = bytes(d.db); edited = set(m.edited); nlog = len(m.log); up = None
    before = {p: d.player_get(p, 'dXSB') for p in (x, y, z) if p is not None}
    try:
        if on_farm:
            trade(m, x, y)
        elif _has_row(m, x):
            trade(m, x, y); trade(m, y, z)
            if 1 <= C <= 32:
                ctri = sync.TEAM_NAME.get(C - 1)
                ws = [p for p in range(d.P.n) if m.names[p][1] and d.player_get(p, 'dXSB') > 32 and d.player_get(p, 'dbBW') == C and real.get(p) == ctri
                      and G_(m.summary(p)['pos']) == g and _has_row(m, p)]
                if ws:
                    up = max(ws, key=lambda p: m.summary(p).get('ovr', 0)); before[up] = d.player_get(up, 'dXSB'); trade(m, z, up)
        else:
            replace(m, y, x); replace(m, z, y)
        _set_owner(m, A, [p for p in (x, y, z, up) if p is not None])
    except Exception:
        d.db[:] = snap; m.edited.clear(); m.edited.update(edited); del m.log[nlog:]; d._maps = None; d.__dict__.pop('_next_oaz', None); raise
    return _bump_text(m, A, x, y, why, z, up, before, kind)


def _place(m, t, A=None):
    """Team number t (1-based dXSB) for the move log: the NHL tri code, 'Laval (MTL farm team)', 'free agent', or the club name."""
    if t == 0: return 'free agent'
    if 1 <= t <= 32: return sync.TEAM_NAME.get(t - 1, 'team %d' % t)
    name = (A.sy.tname.get(t - 1) if A is not None else None) or m.club_name(t) or 'team %d' % t
    owner = A.parent.get(t - 1) if (A is not None and 37 <= t <= 68) else None
    return '%s (%s farm team)' % (name, sync.TEAM_NAME.get(owner - 1)) if owner else name


def _went(m, A, p, t_from):
    """'TOR → CBJ' for player p, who was on team number t_from."""
    return '%s → %s' % (_place(m, t_from, A), _place(m, m.d.player_get(p, 'dXSB'), A))


def _bump_text(m, A, x, y, why, z, up, before, kind):
    """One move-log line for _bump_in: where x went, who went down to make room and why, and who else moved."""
    s = '%s: %s, taking the roster and line spot of %s. To make room, %s (%s) went down: %s.' % (
        _label(m, x), _went(m, A, x, before[x]), _label(m, y), _label(m, y), why, _went(m, A, y, before[y]))
    if up is not None:
        s += ' %s moved up to fill %s\'s old spot: %s.' % (_label(m, up), _label(m, x), _went(m, A, up, before[up]))
    if z is not None and m.d.player_get(z, 'dXSB') != before[z]:
        s += ' Spare %s %s: %s.' % (kind, _label(m, z), _went(m, A, z, before[z]))
    return s


NHL_SPOTS_MAX = 29     # the most roster rows seen on an NHL team, also after an in-game move. The game's own limit is unknown.
AHL_SPOTS_MAX = 31     # the most roster rows on an AHL club in the original roster. The game's own limit is unknown.
SPOTS_MIN = 20         # 18 skaters + 2 goalies have to be left to dress


def _is_nhl(t): return 1 <= t <= 32
def _is_ahl(t): return 37 <= t <= 68


def plan_carry(m, x, T, rows=None):
    """Can x go to team number T and take his roster spot with him (lineup.move_row), so that nobody else changes team?
    NHL and AHL clubs only: those are the moves checked in the game. `rows` = {team0: number of roster rows}, for a caller
    that plans many. -> {ok, why, heir, src, dst}: heir = the scratch who takes his line spots on the old team, src / dst =
    roster spots of the old and the new team before the move."""
    d = m.d; C = d.player_get(x, 'dXSB'); p = {'ok': False, 'why': '', 'heir': None, 'src': 0, 'dst': 0}
    if not (_is_nhl(C) or _is_ahl(C)) or not (_is_nhl(T) or _is_ahl(T)) or C == T:
        p['why'] = 'only a move between two NHL or AHL clubs can take the roster spot along'; return p
    tm = lineup.Team(m, C - 1); r = tm.row_of(x)
    if r is None:
        p['why'] = 'he has no roster row on his team'; return p
    if any(b != C - 1 and not _intl_block(b) for b in _row_blocks(m, x)):
        p['why'] = 'he also holds a roster row on another team: fix the roster problems first'; return p
    there = tm.rows(T - 1)
    p['src'], p['dst'] = (rows.get(C - 1, 0), rows.get(T - 1, 0)) if rows is not None else (len(tm.rows()), len(there))
    if p['dst'] >= (NHL_SPOTS_MAX if _is_nhl(T) else AHL_SPOTS_MAX):
        p['why'] = 'the %s team already has %d roster spots, the most this tool gives a team' % ('NHL' if _is_nhl(T) else 'farm', p['dst']); return p
    if p['src'] <= SPOTS_MIN:
        p['why'] = '%s has only %d roster spots and needs them all' % ('his farm team' if _is_ahl(C) else 'his team', p['src']); return p
    if len(there) >= 40 or (T - 1) * 40 + len(there) in {tm.g(q, 'toWX') for q in there}:
        p['why'] = 'the roster spots of the new team are not numbered in order'; return p
    if tm.g(r, tm.on):
        s = m.summary(x); g = G_(s['pos'])
        heirs = [q for q, qr in _candidates_on(m, C, g, x) if not tm.g(qr, tm.on)]
        if not heirs:
            p['why'] = '%s has no spare %s to take over his line spot' % ('his farm team' if _is_ahl(C) else 'his team', _GROUP_NOUN[g]); return p
        p['heir'] = min(heirs, key=lambda q: (not _same_kind(s['pos'], m.summary(q)['pos']), -(m.summary(q).get('ovr') or 0), q))
    p['ok'] = True
    return p


def carry(m, x, T, kind='Move'):
    """Do what plan_carry describes. Raises ValueError with the reason when it is not possible; any failure leaves the
    roster as it was. -> a move-log line."""
    d = m.d; p = plan_carry(m, x, T)
    if not p['ok']: raise ValueError(p['why'])
    C = d.player_get(x, 'dXSB'); heir = p['heir']; before = _occupied_rows(d)
    old = _target_name(m, C); new = _target_name(m, T)
    j = getattr(d, 'journal', None); mk = j.mark() if j is not None else None; snap = bytes(d.db) if mk is None else None
    try:
        lineup.move_row(lineup.Team(m, C - 1), x, T - 1, heir)
        d.player_put(x, 'dbBW', _owner_of(m, T))
        _check_move(m, [x] + ([heir] if heir is not None else []), T, C, before)
    except Exception:
        if mk is not None: j.rollback_to(mk)
        else: d.db[:] = snap
        d._maps = None
        raise
    _mark(m, [x] + ([heir] if heir is not None else []), kind, '%s: %s -> %s on a new roster spot' % (_label(m, x), old, new))
    m.sidx_structural()
    return '%s: %s → %s on a new roster spot (%s now has %d, %s has %d). Nobody else changed team. He is a scratch until you put him in the lines.%s' % (
        _label(m, x), old, new, new, p['dst'] + 1, old, p['src'] - 1,
        ' %s took over his line spots on %s.' % (_label(m, heir), old) if heir is not None else '')


def plan_call_up(m, x, T, rows=None):
    """plan_carry for a player on an AHL farm team going up to NHL team number T. -> {ok, why, heir, farm, nhl}."""
    if not _is_ahl(m.d.player_get(x, 'dXSB')):
        return {'ok': False, 'why': 'he is not on an AHL farm team', 'heir': None, 'farm': 0, 'nhl': 0}
    p = plan_carry(m, x, T, rows)
    return {'ok': p['ok'], 'why': p['why'], 'heir': p['heir'], 'farm': p['src'], 'nhl': p['dst']}


def call_up(m, x, T):
    """carry() for a farm-team player going up to NHL team number T."""
    p = plan_call_up(m, x, T)
    if not p['ok']: raise ValueError(p['why'])
    return carry(m, x, T, kind='Call-up')


# ---------------------------------------------------------------------------
# issue #13 (plan item 13): a generalised move between any two teams of any
# league, including free agents (team number 0). The mechanics reuse the
# NHL/AHL building blocks (lineup.swap_rows / remap_in / claim_empty_row);
# what is generalised is who may move where:
#   - the owner club (dbBW) stays consistent with the target team's affiliate
#     system: an NHL team owns itself, a farm team is owned by the NHL club
#     most of its players list (the ahl_apply.Ahl majority rule), a team
#     with no NHL owner (e.g. SHL) has owner 0 (none);
#   - line slots on the old team are freed or re-dealt to whoever takes the
#     row (a swap trades the whole slot bundles);
#   - roster rows are allocated the way release() does: a displaced player
#     goes to the mover's old team, or a spare free agent takes the row the
#     mover left behind (claim_empty_row alone would leave the mover holding
#     two rows).

_GROUP_NOUN = {'F': 'forward', 'D': 'defenceman', 'G': 'goalie'}

def _owner_of(m, number):
    """The NHL owner club (a 1..32 number, or 0 = none) of team `number`
    (1-based dXSB): an NHL team owns itself; any other team is owned by the
    NHL club listed as dbBW by the most of its named players (the majority
    rule of ahl_apply.Ahl.parent), or nobody (0) when none of its players
    has an NHL owner."""
    if 1 <= number <= 32:
        return number
    d = m.d
    c = collections.Counter(d.player_get(i, 'dbBW') for i in range(d.P.n)
                            if d.player_get(i, 'dXSB') == number and m.names[i][1])
    return next((k for k, _ in c.most_common() if 1 <= k <= 32), 0)

def _target_name(m, number):
    """Display name of a move target: the free agents, the NHL club name, or
    the kOtt club name of any other team number."""
    if number == 0:
        return 'the free agents'
    if 1 <= number <= 32:
        return sync.TEAM_NAME.get(number - 1, 'team %d' % number)
    return m.club_name(number) or 'team %d' % number

def _row_blocks(m, i):
    """The team0 blocks of every roster row (toWX > 0) bound to player i. The
    rows and the record can disagree on a broken save; the move guard compares
    them before touching anything."""
    d = m.d
    w2k, k2rows = d.maps()
    out = set()
    for k in w2k.get(d.player_get(i, 'wBIz'), ()):
        for r in k2rows.get(k, ()):
            if d.in_use(r):
                out.add(d.get(d.E, d.ef, r, 'dXSB'))
    return out

def _intl_block(t0):
    """True when team0 is a national / All-Star / tournament team rather than a
    pro-league club: the game's international players (1,905 of them) hold a
    roster row on their national team (NHL 27: teams 318-381), All-Star division
    team (teams 33-36) or tournament / alumni team (600+) at the same time as
    the row on their club team. Those rows are normal, not a roster problem,
    so the move guard ignores them (fix-transfers-multi-team-rows).

    Issue 19: the national start comes from the registry, not a hard-coded
    number. Teams 305-317 (classic legends / All-Time and the two gaps between
    it and the national band) stay covered too: measured on the RC1 copy, a
    player holds a roster row on team 307 whose club is in the Liiga (record
    12769, "Lycksell") - that record sits past ubPc's rec_cnt, one of the
    leftover records with broken names, but the row is in the save, so
    narrowing the guard to the national band alone would flag that
    normal-looking row as a move problem. 305-317 stay covered anyway."""
    national_start = leagues.LEAGUES['national'].team_numbers[0][0]   # 318 in NHL 27
    # issue #122: the classic / legends / all-time teams are the same kind of side row: a retired veteran keeps one while
    # his club row is the real one, so releasing him must not be blocked by it. The band comes from the league registry.
    lg = leagues.league_of(t0 + 1)
    return 32 <= t0 <= 35 or 304 <= t0 <= 316 or t0 + 1 >= national_start or (lg is not None and lg.key == 'classic')

def _candidates_on(m, target, g, mover, keep=()):
    """Same-group players with a roster row on team `target` (1-based number),
    in the order a move would displace them: undressed before dressed, then
    overall closest to the mover (ties by player id). `keep` (issue #19): the
    ids that may never be displaced - the sync source lists them on the
    target team, so a move into that team cannot take their rows."""
    d = m.d; t0 = target - 1
    tm = lineup.Team(m, t0)
    ovr = m.summary(mover).get('ovr', 60)
    out = []
    for i in range(d.P.n):
        if i == mover or i in keep or not m.names[i][1] or d.player_get(i, 'dXSB') != target:
            continue
        if G_(m.summary(i)['pos']) != g:
            continue
        r = tm.row_of(i, t0)
        if r is None:
            continue
        out.append((i, r))
    out.sort(key=lambda ir: (tm.g(ir[1], tm.on), abs(m.summary(ir[0]).get('ovr', 0) - ovr), ir[0]))
    return out

def _first_empty_row(m, target, g):
    """The best empty roster row (its ZBac key bound to nobody) on team
    `target`: one whose row class QgFs matches the position group before one
    whose does not, then one holding no line slots before one that does."""
    d = m.d; t0 = target - 1; L = d.L
    tm = lineup.Team(m, t0)
    z = {d.get(L, d.lf, zi, 'vfEq'): zi for zi in range(L.rec_cnt)}
    best = None
    for r in range(d.E.n):
        if d.get(d.E, d.ef, r, 'dXSB') != t0 or not d.in_use(r):
            continue
        k = d.get(d.E, d.ef, r, 'XSWT')
        if not k or k not in z or d.get(L, d.lf, z[k], 'ykFq') != 0:
            continue
        try:
            q = d.get(d.E, d.ef, r, 'QgFs')
            cls = 0 if (5 <= q <= 10) == (g == 'F') else 1
        except KeyError:
            cls = 0   # no QgFs column in this layout (the synthetic fixture): no class info
        key = (cls, len(tm.flags(r)), r)
        if best is None or key < best:
            best = key
    return best[2] if best else None

def _empty_row_count(m, target):
    """How many empty roster rows (key bound to nobody) team number `target` has - the rows _first_empty_row chooses from."""
    d = m.d; t0 = target - 1; L = d.L; n = 0
    z = {d.get(L, d.lf, zi, 'vfEq'): zi for zi in range(L.rec_cnt)}
    for r in range(d.E.n):
        if d.get(d.E, d.ef, r, 'dXSB') != t0 or not d.in_use(r):     # the same rows _first_empty_row looks at
            continue
        k = d.get(d.E, d.ef, r, 'XSWT')
        if k and k in z and d.get(L, d.lf, z[k], 'ykFq') == 0:
            n += 1
    return n

def _occupied_rows(d):
    """{eGlu row: player wBIz} for every in-use row (toWX > 0) with a bound player."""
    L = d.L
    z = {d.get(L, d.lf, zi, 'vfEq'): zi for zi in range(L.rec_cnt)}
    occ = {}
    for r in range(d.E.n):
        if not d.in_use(r):
            continue
        k = d.get(d.E, d.ef, r, 'XSWT')
        if not k or k not in z:
            continue
        w = d.get(L, d.lf, z[k], 'ykFq')
        if w:
            occ[r] = w
    return occ

def _check_move(m, touched, target, old_t, before):
    """Post-move self-check (issue #13 acceptance): a row that was occupied is
    still occupied (no orphaned row), no player holds roster rows on two
    different teams, and the moved players' records match their rows. Only
    the teams involved in the move are inspected, so pre-existing problems
    elsewhere in a broken save do not fail the move. Raises AssertionError
    on violation - the journal entry stays, so Undo restores the bytes."""
    d = m.d
    after = _occupied_rows(d)
    aff = set()
    if target > 0:
        aff.add(target - 1)
    if old_t > 0:
        aff.add(old_t - 1)
    probs = []
    for r in before:
        if d.get(d.E, d.ef, r, 'dXSB') not in aff:
            continue
        if r not in after:
            probs.append('row %d was left empty' % r)
    p2w = {i: d.player_get(i, 'wBIz') for i in range(d.P.n)}
    w2p = {w: i for i, w in p2w.items() if w}
    blocks = collections.defaultdict(set)
    for r, w in after.items():
        t0 = d.get(d.E, d.ef, r, 'dXSB')
        if t0 not in aff:
            continue
        i = w2p.get(w)
        if i is None:
            probs.append('row %d is bound to a player id that is not in this roster' % r)
            continue
        blocks[i].add(t0)
    for i in touched:
        t = d.player_get(i, 'dXSB')
        bs = blocks.get(i, set())
        if len(bs) > 1:
            probs.append('%s holds roster rows on %d teams' % (_label(m, i), len(bs)))
        if t == 0 and bs:
            probs.append('%s is a free agent but still holds roster rows on %s' % (_label(m, i), ', '.join(str(b + 1) for b in sorted(bs))))
        elif t > 0 and (not bs or t - 1 not in bs):
            probs.append('%s is recorded on team %d but his rows are on %s' % (_label(m, i), t, ', '.join(str(b + 1) for b in sorted(bs)) or 'nowhere'))
    if probs:
        raise AssertionError('the move left the roster inconsistent: ' + '; '.join(probs))

def plan_move(m, pid, target, keep=()):
    """What move_to() would do, without doing it (issue #13 preview): a dict
    with target, target_name, action (none / release / drop / remap / swap /
    claim), victim (the displaced player), fa (the spare free agent who takes
    a left-behind row), ok and a human message. `keep` (issue #19) is passed
    through so the preview and the move agree on who may not be displaced.
    Never raises (a crash is reported as a failed plan)."""
    plan = {'target': target, 'target_name': '', 'action': None, 'victim': None,
            'fa': None, 'ok': False, 'message': ''}
    try:
        _plan_move(m, pid, target, plan, keep)
    except Exception as e:
        plan['message'] = 'could not plan this move: %s' % e
    return plan

def _ok(plan, action, message, **kw):
    plan.update(action=action, ok=True, message=message, **kw)

def _plan_move(m, pid, target, plan, keep=()):
    d = m.d
    if not 0 <= pid < d.P.n:
        plan['message'] = 'player %d is not in this roster' % pid
        return
    plan['target_name'] = _target_name(m, target)
    if target != 0:
        lg = leagues.league_of(target)
        if lg is None or lg.key == 'unknown':
            plan['message'] = 'team number %d belongs to no league in the game' % target
            return
        if not lg.playable:
            plan['message'] = 'team %d (%s) is not playable in the game, so a player cannot be moved there' % (target, lg.name)
            return
    i, t = pid, d.player_get(pid, 'dXSB')
    g = G_(m.summary(i)['pos'])
    ovr = m.summary(i).get('ovr', 60)
    blocks = _row_blocks(m, i)
    # the record and the rows must agree before a move is defined. A player
    # may hold extra rows on national / All-Star / tournament teams at the
    # same time as his club row (the game's 1,905 international players), so
    # only rows on pro-league teams are checked: exactly one, on the recorded
    # team (fix-transfers-multi-team-rows). A free agent holds no pro row at
    # all; his international rows, if any, stay put.
    pro = [b for b in sorted(blocks) if not _intl_block(b)]
    if t == 0:
        if pro:
            plan['message'] = '%s is a free agent but still holds a roster row on %s: fix the roster problems first' % (
                _label(m, i), ', '.join(str(b + 1) for b in pro))
            return
    elif t - 1 not in blocks:
        plan['message'] = '%s is recorded on %s but holds roster rows on %s: fix the roster problems first' % (
            _label(m, i), _target_name(m, t),
            ', '.join(str(b + 1) for b in sorted(blocks)) if blocks else 'nowhere')
        return
    else:
        extra = [b for b in pro if b != t - 1]
        if extra:
            plan['message'] = '%s is recorded on %s but also holds a roster row on %s: fix the roster problems first' % (
                _label(m, i), _target_name(m, t), ', '.join(str(b + 1) for b in extra))
            return
    has_row = t > 0
    if target == 0:                                 # to the free agents
        if t == 0:
            _ok(plan, 'none', '%s is already a free agent.' % _label(m, i)); return
        if not has_row:
            _ok(plan, 'drop', '%s is on %s without a roster row; moving him to the free agents just clears the team.' % (_label(m, i), _target_name(m, t)))
            return
        spares = _spare_fas(m, g, ovr)
        if not spares:
            plan['message'] = "no spare free agent of that position is available to take %s's roster row, so he cannot be released" % _label(m, i)
            return
        x = spares[0]
        _ok(plan, 'release', '%s is released; %s (a spare free agent) takes his roster row.' % (_label(m, i), _label(m, x)), fa=x)
        return
    if target == t:
        _ok(plan, 'none', '%s is already on %s%s.' % (_label(m, i), plan['target_name'],
            '' if has_row else ' but without a roster row, so he cannot be dressed there'))
        return
    candidates = _candidates_on(m, target, g, i, keep)
    if not has_row:                                 # free agent / on a team without a row
        # an empty roster row first: releasing somebody is only for a team that has none
        if _first_empty_row(m, target, g) is not None:
            _ok(plan, 'claim', '%s joins %s on an empty roster row.' % (_label(m, i), plan['target_name']))
        elif candidates:
            v = candidates[0][0]
            _ok(plan, 'remap', '%s joins %s, taking the roster row of %s (who is released).' % (_label(m, i), plan['target_name'], _label(m, v)), victim=v)
        else:
            plan['message'] = 'no room on %s: no %s with a roster row there and no empty roster row' % (plan['target_name'], _GROUP_NOUN[g])
        return
    # first choice: he takes his roster spot with him and nobody else moves. The swap below is for when a limit forbids that.
    c = plan_carry(m, i, target)
    if c['ok']:
        _ok(plan, 'carry', '%s moves to %s and takes his roster spot with him; nobody else changes team. He arrives as a scratch.' % (
            _label(m, i), plan['target_name']))
        return
    # the mover has a row on his team t. swap_rows only exchanges the two
    # rows' occupants (the XSWT keys) - each row keeps its team and its line
    # slots, so a swap can never break a slot column and no pre-check is
    # needed (issue #13). The displaced player is the first candidate:
    # undressed before dressed, then overall closest, then lowest id.
    if candidates:
        v = candidates[0][0]
        msg = '%s moves to %s, taking the roster row of %s, who takes %s\'s old row on %s.' % (
            _label(m, i), plan['target_name'], _label(m, v), _label(m, i), _target_name(m, t))
        if (_is_nhl(t) or _is_ahl(t)) and (_is_nhl(target) or _is_ahl(target)):      # say why his spot cannot come along
            msg += ' They swap because %s.' % c['why']
        _ok(plan, 'swap', msg, victim=v)
        return
    row = _first_empty_row(m, target, g)
    if row is not None:
        spares = _spare_fas(m, g, ovr)
        if spares:
            x = spares[0]
            _ok(plan, 'claim',
                '%s moves to %s on an empty roster row; %s (a spare free agent) takes his old row on %s.' % (
                    _label(m, i), plan['target_name'], _label(m, x), _target_name(m, t)),
                fa=x)
            return
        plan['message'] = 'no room on %s: an empty roster row is there, but no spare %s is available to take %s\'s old row on %s' % (
            plan['target_name'], _GROUP_NOUN[g], _label(m, i), _target_name(m, t))
        return
    plan['message'] = 'no room on %s: no %s with a roster row there and no empty roster row' % (plan['target_name'], _GROUP_NOUN[g])

def move_to(m, pid, target, keep=()):
    """Move `pid` to team `target` (0 = the free agents; any league) - the
    apply half of plan_move(). The caller (the server's jop) opens the
    journal entry; one Undo takes the whole move back. The end self-check
    re-reads the rows and raises if the move left the roster inconsistent
    (issue #13 acceptance: no orphaned rows, no player on two teams).
    `keep` (issue #19): ids on the target team that may not be displaced."""
    d = m.d
    plan = plan_move(m, pid, target, keep)
    if not plan['ok']:
        raise ValueError(plan['message'])
    if plan['action'] == 'none':
        return plan['message']
    i, t = pid, d.player_get(pid, 'dXSB')
    if plan['action'] == 'release':
        from .players import release   # local: players -> sync_ops -> transfers is an import cycle at module level
        return release(m, i)
    if plan['action'] == 'drop':
        d.player_put(i, 'dXSB', 0); d.player_put(i, 'dbBW', 0)
        _mark(m, [i], 'Move', '%s -> the free agents' % _label(m, i))
        m.sidx_structural()   # issue #34: i left his team
        return plan['message']
    if plan['action'] == 'carry':
        return carry(m, i, target)
    before = _occupied_rows(d)
    if plan['action'] == 'swap':
        v = plan['victim']
        lineup.swap_rows(lineup.Team(m, t - 1), i, v)
        d.player_put(i, 'dbBW', _owner_of(m, target))
        d.player_put(v, 'dbBW', _owner_of(m, t))
        _mark(m, [i, v], 'Move', '%s -> %s, %s -> %s' % (_label(m, i), plan['target_name'], _label(m, v), _target_name(m, t)))
        touched = [i, v]
    elif plan['action'] == 'remap':
        v = plan['victim']
        lineup.remap_in(lineup.Team(m, target - 1), i, v, parent=_owner_of(m, target))
        _mark(m, [i, v], 'Move', '%s -> %s, %s released' % (_label(m, i), plan['target_name'], _label(m, v)))
        touched = [i, v]
    else:  # claim: the mover takes an empty row; a spare free agent takes the row the mover leaves behind
        row = _first_empty_row(m, target, G_(m.summary(i)['pos']))
        lineup.claim_empty_row(lineup.Team(m, target - 1), i, row)
        d.player_put(i, 'dbBW', _owner_of(m, target))
        x = plan['fa']
        if x is not None:
            tmA = lineup.Team(m, t - 1)
            rA = tmA.row_of(i, t - 1)   # still bound to i until the spare takes it
            lineup.claim_empty_row(tmA, x, rA)
            d.player_put(x, 'dbBW', _owner_of(m, t))
            _mark(m, [i, x], 'Move', '%s -> %s, %s takes his old row on %s' % (_label(m, i), plan['target_name'], _label(m, x), _target_name(m, t)))
            touched = [i, x]
        else:
            _mark(m, [i], 'Move', '%s -> %s' % (_label(m, i), plan['target_name']))
            touched = [i]
    m.sidx_structural()   # issue #34: every touched player changed team/league/club
    _check_move(m, touched, target, t, before)
    return plan['message']

def move_preview(m, pid, target):
    """Route wrapper: plan_move() (no writes, no journal entry)."""
    return plan_move(m, pid, target)


# ---------------------------------------------------------------------------
# Give a roster spot: a player who is on an NHL team but holds no roster row
# there cannot be dressed (Anaheim's Mikael Granlund in the shipped roster).
# The user picks a player of the same position group on that team who has a
# row; the picked player's row (with its line spots) goes to the player
# without one, and the picked player moves to the club's farm team through
# the issue #13 move engine (which says who, if anyone, has to make room
# there). One undoable change; a failure puts every write back.

def _active_rows(m, i):
    d = m.d
    return [r for r in d.roster_row(i) if d.in_use(r)]

def _spot_setup(m, pid):
    """(team number, Team, farm team number or None) for a player on an NHL team without a roster row; raises otherwise."""
    d = m.d; t = d.player_get(pid, 'dXSB')
    if not 1 <= t <= 32:
        raise ValueError('%s is not on an NHL team' % _label(m, pid))
    if _active_rows(m, pid):
        raise ValueError('%s already has a roster spot' % _label(m, pid))
    from .sync_ops import _ahl
    farm = next((t0 + 1 for t0, p in _ahl(m).parent.items() if p == t), None)
    return t, lineup.Team(m, t - 1), farm

def roster_spot_candidates(m, pid):
    """Who on the player's team could go down to make room for him: same position group, holding a roster row on the
    team; weakest first."""
    t, tm, farm = _spot_setup(m, pid); d = m.d
    g = lineup.group(m.summary(pid)['pos'])
    out = []
    for i in range(d.P.n):
        if i == pid or not m.names[i][1] or d.player_get(i, 'dXSB') != t: continue
        if lineup.group(m.summary(i)['pos']) != g: continue
        r = tm.row_of(i)
        if r is None: continue
        s = m.summary(i)
        out.append({'id': i, 'name': _label(m, i), 'pos': s['pos'], 'ovr': s.get('ovr'), 'dressed': bool(tm.g(r, tm.on)),
                    'line_spots': len([b for b in tm.flags(r) if b in lineup.ALL_TAGS])})
    out.sort(key=lambda c: (c['ovr'] or 0, c['name']))
    s = m.summary(pid)
    return {'id': pid, 'name': _label(m, pid), 'pos': s['pos'], 'ovr': s.get('ovr'), 'team': sync.TEAM_NAME.get(t - 1),
            'farm': farm, 'farm_name': _target_name(m, farm) if farm else None, 'candidates': out}

def _give_spot(m, pid, down, farm, tm):
    """The writes: pid takes down's row (ZBac key, line spots, dressed bit stay with the row); down, now without a row,
    moves to the farm team. -> (had line spots, dressed, the farm move's message)."""
    d = m.d
    r = tm.row_of(down)
    if r is None: raise ValueError('%s has no roster spot on this team' % _label(m, down))
    spots = len([b for b in tm.flags(r) if b in lineup.ALL_TAGS]); dressed = bool(tm.g(r, tm.on))
    lineup.remap_in(tm, pid, down)               # down is a free agent now, pid holds the row
    d._maps = None
    msg = move_to(m, down, farm)
    d.player_put(down, 'dbBW', tm.t + 1)         # sent down by the club: he stays its player (owner = the NHL club)
    return spots, dressed, msg

def roster_spot_preview(m, pid, down):
    """What roster_spot() would do, without leaving any change: the writes are made and put back."""
    t, tm, farm = _spot_setup(m, pid)
    out = {'id': pid, 'down': down, 'ok': False, 'message': ''}
    if farm is None:
        out['message'] = "%s has no farm team in this roster, so nobody can be sent down" % sync.TEAM_NAME.get(t - 1)
        return out
    d = m.d; snap = bytes(d.db); edited = set(m.edited); nlog = len(m.log)
    j = getattr(d, 'journal', None); cur = j._cur if j is not None else None
    if j is not None: j._cur = None              # nothing of the trial run is recorded
    try:
        spots, dressed, msg = _give_spot(m, pid, down, farm, tm)
        out.update(ok=True, message=_spot_text(m, pid, down, tm, spots, dressed, msg))
    except Exception as e:
        out['message'] = "Can't do this: %s" % e
    finally:
        d.db[:] = snap; d._maps = None; d.__dict__.pop('_next_oaz', None)
        m.edited.clear(); m.edited.update(edited); del m.log[nlog:]
        if j is not None: j._cur = cur
        m.sidx_structural()
    return out

def _spot_text(m, pid, down, tm, spots, dressed, farm_msg):
    what = 'roster spot and line spots' if spots else 'roster spot'
    s = '%s takes %s\'s %s on %s' % (_label(m, pid), _label(m, down), what, sync.TEAM_NAME.get(tm.t))
    s += ', so he plays where %s played.' % _label(m, down) if dressed else '.'
    return s + ' ' + farm_msg

def roster_spot(m, pid, down):
    """Give pid (on an NHL team, without a roster row) the roster row of `down` (same team and position group), and
    send `down` to the club's farm team. On any failure every write is put back."""
    t, tm, farm = _spot_setup(m, pid)
    if farm is None:
        raise ValueError("%s has no farm team in this roster, so nobody can be sent down" % sync.TEAM_NAME.get(t - 1))
    if down not in {c['id'] for c in roster_spot_candidates(m, pid)['candidates']}:
        raise ValueError('%s cannot make room for %s: pick a player of the same position group with a roster spot on %s'
                         % (_label(m, down), _label(m, pid), sync.TEAM_NAME.get(t - 1)))
    d = m.d
    j = getattr(d, 'journal', None); mk = j.mark() if j is not None else None
    snap = bytes(d.db) if mk is None else None
    edited = set(m.edited); nlog = len(m.log)
    try:
        spots, dressed, msg = _give_spot(m, pid, down, farm, tm)
        if _active_rows(m, pid) == [] or tm.row_of(pid) is None:
            raise ValueError('%s did not end up with a roster spot' % _label(m, pid))
    except Exception:
        if mk is not None: j.rollback_to(mk)
        else: d.db[:] = snap
        d._maps = None; d.__dict__.pop('_next_oaz', None)
        m.edited.clear(); m.edited.update(edited); del m.log[nlog:]
        raise
    _mark(m, [pid, down], 'Roster spot', '%s in, %s to the farm team' % (_label(m, pid), _label(m, down)))
    m.sidx_structural()
    return _spot_text(m, pid, down, tm, spots, dressed, msg)
