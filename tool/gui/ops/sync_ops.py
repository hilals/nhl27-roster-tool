"""Real-NHL-roster check, create-missing, DFO sync and the saved API snapshot (issue #3: moved from ops.py)."""
import collections, os, time, shutil
import sync, eaattr, nhlapi
from .common import TOOL, G_, _label, _has_row, _mark, _lowest_rating, _same_kind
from .lines import lines_state, set_lines
from .transfers import trade, replace, _bump_in, _set_owner, _went, move_to, plan_call_up, call_up, plan_carry, carry, _first_empty_row
from . import numbers, myratings

_ctx = {}
def _ahl(m):
    k = id(m)
    if k not in _ctx:
        import ahl_apply
        A = ahl_apply.Ahl(m); ahl_apply.Ahl.realset = {i for pl in A.plan().values() for i, _ in pl if i is not None}
        _ctx.clear(); _ctx[k] = A
    return _ctx[k]


API_TXT = os.path.join(TOOL, '..', 'data', 'api32.txt')
HANDS_JSON = os.path.join(TOOL, '..', 'data', 'api32_hands.json')
BIOS_JSON = os.path.join(TOOL, '..', 'data', 'api32_bios.json')   # draft + birth country per NHL id (nhlapi.bios)

def refresh_real_rosters(timeout=15):
    """Download the current rosters of the 32 NHL teams (api-web.nhle.com), rewrite data/api32.txt and return (rosters, changes since the saved snapshot).
    Raises (and leaves the saved snapshot untouched) if anything is missing."""
    import nhlapi, concurrent.futures as cf
    old = nhlapi.load_cache(API_TXT) if os.path.isfile(API_TXT) else {}
    hands = {}
    with cf.ThreadPoolExecutor(8) as ex: res = dict(ex.map(lambda t: (t, nhlapi.fetch(t, timeout, hands)), nhlapi.TEAMS))
    bad = [t for t, pl in res.items() if len(pl) < 18]
    if bad: raise ValueError('incomplete data for ' + ', '.join(bad))
    clean = lambda x: str(x).replace(',', ' ').replace(';', ' ').replace('|', ' ')
    lines = ['%s|%s' % (t, ';'.join(','.join([str(r[0]), clean(r[1]), clean(r[2]), str(r[3]), r[4], r[5]]) for r in pl)) for t, pl in res.items()]
    where_old = {r[0]: (t, r) for t, pl in old.items() for r in pl}; where_new = {r[0]: (t, r) for t, pl in res.items() for r in pl}
    changes = []
    for pid, (t, r) in where_new.items():
        o = where_old.get(pid)
        if old and (o is None or o[0] != t): changes.append({'name': r[1] + ' ' + r[2], 'from': o[0] if o else '(not on a roster)', 'to': t})
    for pid, (t, r) in where_old.items():
        if pid not in where_new: changes.append({'name': r[1] + ' ' + r[2], 'from': t, 'to': '(not on a roster)'})
    if os.path.isfile(API_TXT): shutil.copyfile(API_TXT, API_TXT + '.prev')
    tmp = API_TXT + '.new'
    with open(tmp, 'w', encoding='utf8') as f: f.write('\n'.join(lines) + '\n')
    os.replace(tmp, API_TXT)
    try:
        import json
        if hands:
            with open(HANDS_JSON, 'w', encoding='utf8') as f: json.dump({str(k): v for k, v in hands.items()}, f)
    except Exception: pass
    return res, changes

def real_rosters(refresh=True):
    """(rosters, info). Tries the live NHL rosters first; falls back to the saved snapshot with a warning."""
    import nhlapi
    info = {'source': 'saved', 'warning': '', 'changes': []}
    if refresh:
        try:
            res, ch = refresh_real_rosters(); info.update(source='live', changes=ch, as_of=time.strftime('%Y-%m-%d %H:%M')); return res, info
        except Exception as e:
            info['warning'] = 'Could not download the current NHL rosters (%s). Using the saved snapshot instead, which may be out of date.' % (str(e) or type(e).__name__)
    if os.path.isfile(API_TXT):
        info['as_of'] = time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(API_TXT)))
        return nhlapi.load_cache(API_TXT), info
    info['as_of'] = 'never'
    if not info.get('warning'):
        info['warning'] = 'No saved NHL roster snapshot found. Run the check with an internet connection to download current rosters.'
    return {}, info

def _swap_cands(m, x, T, tri, cur_tri, real, g, near, taken=()):
    """Players on NHL team T (`tri`) that x (group g, overall `near`) may swap places with: same position group, on an NHL
    roster row, and not on this team's real list. rank 0 = his real team is x's current team (both end up right), rank 1 =
    on no real NHL list at all (a leftover). A player who belongs to another NHL team is never pushed out. Within a rank the
    same kind of player comes first (centre for centre, winger for winger): the mover takes over his partner's line spot, so
    a centre swapped with a winger would end up on a wing slot. -> [(rank, (other kind, overall gap), id)]"""
    d = m.d; out = []; xpos = m.summary(x)['pos']
    for p in range(d.P.n):
        if p == x or p in taken or not m.names[p][1] or d.player_get(p, 'dXSB') != T or real.get(p) == tri: continue
        if G_(m.summary(p)['pos']) != g or not _has_row(m, p): continue
        r = real.get(p); rank = 0 if (r and r == cur_tri) else (1 if r is None else 2)
        if rank == 2: continue
        ps = m.summary(p)
        out.append((rank, (not _same_kind(xpos, ps['pos']), abs(ps.get('ovr', 0) - near)), p))
    return out


def _inherited_spots_note(teams):
    """One move-log line naming the NHL teams (tri codes) whose players took over another player's line spot in a move,
    so the user knows to sync lines from Daily Faceoff. '' when no NHL team was touched."""
    teams = sorted(set(t for t in teams if t))
    if not teams: return ''
    return ('Line spots: %s took over the line spot of whoever left, so a new player may sit on a lower line than he deserves. '
            'Run Sync with Daily Faceoff (Tools tab) to set those teams\' lines.' % ', '.join(teams))

def _mark_stuck(m, rows):
    """Rows of kind 'move' that the last Apply could not place (m._stuck, see apply_moves) become kind 'stuck' with the reason."""
    stuck = getattr(m, '_stuck', {})
    for row in rows:
        s = stuck.get(row.get('id')) if row['kind'] == 'move' else None
        if s and s['to'] == row['team']: row.update(kind='stuck', status='cannot place', why=s['why'])

def _is_parked(d, x, T):
    """x is a real player of NHL team T who sits on its AHL affiliate (owned by T)."""
    return d.player_get(x, 'dXSB') > 32 and d.player_get(x, 'dbBW') == T

def _offer_spots(m, parked):
    """Tell each parked row whether the player could be called up on a new roster spot (transfers.plan_call_up): `spot` =
    True with the NHL team's spots before the move, or False with the reason. The user ticks who goes, never the check."""
    if not parked: return
    d = m.d; rows = collections.Counter(d.get(d.E, d.ef, r, 'dXSB') for r in range(d.E.n) if d.in_use(r))
    for row in parked:
        p = plan_call_up(m, row['id'], sync.TRI_TEAM0[row['team']] + 1, rows)
        row.update(spot=p['ok'], spot_why=p['why'], spots=p['nhl'])

def realcheck(m, refresh=True):
    """Real NHL rosters (downloaded fresh each time, saved snapshot as fallback) vs the open roster: who is not on his real NHL team.
    Also remembers who is out injured (Daily Faceoff, saved copy) so a move sends injured players down before healthy ones."""
    from dfo_match import Matcher, norm
    from sources import dailyfaceoff
    api, info = real_rosters(refresh); mt = Matcher(m); d = m.d; out = []; n = 0
    # pass 1: match every real player. The matcher's nickname rule (same first 3 letters: Matt / Matthew) can give two real
    # players the same game player (Andre Lee and Anders Lee): the exact name keeps him, the other one counts as missing.
    recs = []; claims = {}
    for tri, pl in api.items():
        for rec in pl:
            n += 1; pos = rec[4]; name = rec[1] + ' ' + rec[2]
            i = mt.find(name, 'G' if pos == 'G' else ('D' if pos == 'D' else 'F'), tri, rec[5] if len(rec) > 5 else '')
            exact = i is not None and norm(' '.join(m.names[i])) == norm(name)
            recs.append((tri, rec, name, pos, i))
            if i is not None and (i not in claims or (exact and not claims[i][1])):
                claims[i] = (len(recs) - 1, exact)
    injured, inj_warn = dailyfaceoff.injured_by_team(refresh=False)
    m._real = {}; m._real_num = {}; m._injured = set()
    for k, (tri, rec, name, pos, i) in enumerate(recs):
        if i is not None and claims[i][0] != k:
            i = None                                    # another real player has the better claim on that game player
        if i is None: out.append({'team': tri, 'name': name, 'pos': pos, 'api_id': rec[0], 'where': 'not in the game', 'status': 'missing', 'kind': 'missing'}); continue
        m._real[i] = tri
        if _num(rec): m._real_num[i] = _num(rec)
        if norm(name) in injured.get(tri, ()): m._injured.add(i)
        T1 = sync.TRI_TEAM0[tri] + 1; cur_t = d.player_get(i, 'dXSB')
        if cur_t == T1 and _num(rec) and d.player_get(i, 'sVRt') != _num(rec):
            # on the right team with another number (Larkin wears 89 for MTL; the game still had his old 71)
            out.append({'team': tri, 'id': i, 'name': name, 'pos': pos, 'api_id': rec[0], 'status': 'number', 'kind': 'number',
                        'number': _num(rec), 'game_number': d.player_get(i, 'sVRt'),
                        'where': '%s, wears #%d (real: #%d)' % (tri, d.player_get(i, 'sVRt'), _num(rec))})
        if cur_t != T1:
            s = m.summary(i); cur = (s['team'] or s.get('club') or 'free agent') + ((' (%s farm team)' if 37 <= cur_t <= 68 else ' (property of %s)') % s['parent'] if s.get('parent') else '')
            parked = cur_t > 32 and d.player_get(i, 'dbBW') == T1      # on the affiliate of his real team: the game's NHL team has no free roster row for him
            out.append({'team': tri, 'id': i, 'name': name, 'pos': pos, 'api_id': rec[0], 'where': cur, 'status': 'parked' if parked else 'wrong team',
                        'kind': 'parked' if parked else 'move', 'injured': i in m._injured})
    # a move the last Apply could not place (the club has no roster row for him, or its farm club has no free row to take the
    # leftover) will fail again until the roster changes: show it apart, so "needs a move" can reach 0. It stays tickable to retry.
    _mark_stuck(m, out)
    # pass 2: a real player parked on the farm team can be called up when his NHL team has a leftover on a roster row (a
    # player on no real NHL list) of the same position group to swap with. Without one he stays parked: nobody real goes down.
    claimed = set()
    for row in sorted((r for r in out if r['kind'] == 'parked'), key=lambda r: -(m.summary(r['id']).get('ovr') or 0)):
        x = row['id']; T = sync.TRI_TEAM0[row['team']] + 1; s = m.summary(x)
        c = _swap_cands(m, x, T, row['team'], None, m._real, G_(s['pos']), s.get('ovr') or 60, claimed)
        if not c: continue
        y = min(c)[2]; claimed.add(y); ys = m.summary(y)
        row.update(kind='callup', status='call up', swap_id=y, swap_name=_label(m, y), swap_pos=ys['pos'], swap_ovr=ys.get('ovr'),
                   carry=plan_carry(m, x, T)['ok'])     # carry: he brings his roster spot, so the leftover stays where he is
    _offer_spots(m, [r for r in out if r['kind'] == 'parked'])
    leftovers = sum(1 for p in range(d.P.n) if 1 <= d.player_get(p, 'dXSB') <= 32 and m.names[p][1] and p not in m._real and _has_row(m, p))
    m._release = set()
    rel_note = ''
    if _snapshot_trustworthy(api, info):
        out += _release_rows(m)
    elif api:
        rel_note = 'Release offers are off: they need the NHL rosters downloaded in the last %d hours and all 32 teams complete.' % RELEASE_MAX_AGE_H
    if inj_warn:
        info = {**info, 'warning': ((info.get('warning') or '') + ' ' + inj_warn).strip()}
    return {'checked': n, 'not_on_team': out, 'injured': len(m._injured), 'leftovers': leftovers, 'release_note': rel_note, **info}


RELEASE_MAX_AGE_H = 12     # issue #122: how old the NHL snapshot may be before it can justify releasing anyone
RELEASE_MIN_AGE = 34       # issue #122: only sorts the offers (34+ under Release, younger under Free agents on a team); retiring is the user's call

def _snapshot_trustworthy(api, info):
    """True when `api` is complete (32 teams, none short) and fresh: downloaded just now, or the saved copy is young.
    Issue #122: a stale or partial list would call a newly signed player a leftover, so no release is offered then."""
    if len(api) != 32 or any(len(pl) < 18 for pl in api.values()): return False
    if info.get('source') == 'live': return True
    try: return time.time() - os.path.getmtime(API_TXT) < RELEASE_MAX_AGE_H * 3600
    except OSError: return False

def _ahl_unlisted(m):
    """Ids of NHL-owned players on a farm team the AHL file covers but does not list (the AHL sync leaves them with a note)."""
    try:
        from sources import ahl as ahl_src, ahl_sync
        teams = ahl_src.AhlSource().fetch_teams()
        return {n['id'] for n in ahl_sync.plan(m, teams)['notes'] if n.get('unlisted')} if teams else set()
    except Exception:
        return set()

def _release_rows(m):
    """Issue #122: players the real NHL lists do not carry and who look retired or gone: on a game NHL roster row (a
    "leftover"), or owned by an NHL club on a farm team the AHL file covers but does not list. The game has no retirement
    field, so "retired" means the free agents. Two groups, by age: RELEASE_MIN_AGE+ are 'release' (retired), younger ones are
    'freeagent' (a real free agent such as Laine, still sitting on a team: the sync would otherwise swap him onto whichever
    team its incoming player left). Anyone still on a Daily Faceoff page (healthy or hurt) is left alone, and every
    row is only an offer: the user ticks who goes. Sets m._release to the offered ids."""
    from dfo_match import norm
    from sources import dailyfaceoff
    d = m.d; listed, _ = dailyfaceoff.listed_names(refresh=False); farm = _ahl_unlisted(m); rows = []
    for p in range(d.P.n):
        if not m.names[p][1] or p in m._real: continue
        t = d.player_get(p, 'dXSB')
        on_nhl = 1 <= t <= 32 and _has_row(m, p)
        if not (on_nhl or p in farm): continue
        name = m.names[p][0] + ' ' + m.names[p][1]
        if norm(name) in listed: continue
        s = m.summary(p)
        retired = s['age'] >= RELEASE_MIN_AGE
        if not retired and not on_nhl: continue      # a young NHL-owned player on a farm team is a prospect, not a free agent
        where = s['team'] or s.get('club') or 'free agent'
        if s.get('parent'): where += ' (property of %s)' % s['parent']
        rows.append({'team': 'free agents', 'id': p, 'name': name, 'pos': s['pos'], 'api_id': None, 'where': where, 'age': s['age'],
                     'ovr': s.get('ovr'), 'status': 'release' if retired else 'free agent', 'kind': 'release' if retired else 'freeagent'})
        m._release.add(p)
    return rows

def apply_releases(m, ids, retire=False):
    """Release the ticked players to the free agents (issue #122). Re-checks each against a fresh look at the open roster
    first: an id the check no longer offers is skipped, never released. A spare free agent takes each vacated roster row
    (the issue #13 move engine); one with no spare of that position is reported as failed. With `retire`, each player actually
    released also gets the lowest overall, so the game's free-agent signings do not pick him up again: the user's own choice per
    batch, never decided by age; only the players released here are touched, never a failed one. Nothing is saved."""
    realcheck(m, refresh=False)
    offered = m._release; log = []; failed = []; done = 0
    for x in [int(i) for i in ids]:
        lab = _label(m, x)
        if x not in offered: failed.append(lab + ': not offered for release any more (he is on a real list now, or the NHL data is out of date). Run the check again.'); continue
        try: msg = move_to(m, x, 0)
        except ValueError as e: failed.append('%s: %s' % (lab, e)); continue
        done += 1
        if retire: msg += _lowest_rating(m, x)
        log.append('%s: %s' % (lab, msg))
    m.d._maps = None
    return {'moved': done, 'renumbered': 0, 'lines': log, 'failed': failed}


def _num(rec):
    """The real jersey number of an NHL list record, or None (missing or outside 1-99)."""
    try: n = int(rec[3])
    except (TypeError, ValueError, IndexError): return None
    return n if numbers.FIRST <= n <= numbers.LAST else None


def _settle_real(m, teams, want_ids, newcomers=()):
    """Give the players in `want_ids` their real NHL number on their current NHL team and keep every number on the
    `teams` unique (numbers.settle). -> log lines."""
    d = m.d; real_num = getattr(m, '_real_num', {}) or {}; log = []
    for t in sorted(set(teams)):
        if not t: continue
        want = {p: real_num[p] for p in want_ids if p in real_num and d.player_get(p, 'dXSB') == t and 1 <= t <= 32}
        ch = numbers.settle(m, t, want=want, real=real_num, newcomers=newcomers)
        log += numbers.describe(m, ch, numbers.team_label(m, t))
    return log



def apply_moves(m, ids, spot_ids=()):
    """Move the selected players (from the real-roster check) to their real NHL team. Each one takes his roster spot with him
    (transfers.carry), so nobody else changes team. Only when a roster limit forbids that does he swap places with a player of
    the same position group on that team who does not belong there (preferably the one whose real team is the mover's current
    team, so both end up right), or failing that the weakest one there goes down to the farm team (_bump_in). A farm-team
    player with nobody to swap with (parked) is only moved when his id is in `spot_ids`. Nothing is saved."""
    if getattr(m, '_real', None) is None: realcheck(m, refresh=False)
    real = m._real; d = m.d; sel = [int(x) for x in ids]; log = []; failed = []; done = 0
    spot_ids = {int(x) for x in spot_ids}; scratched = set()     # scratched: came up on a new spot, so took nobody's line spot
    stuck = m.__dict__.setdefault('_stuck', {})                  # {player id: {'to': tri, 'why': text}}: moves that could not be placed
    team0 = [d.player_get(p, 'dXSB') for p in range(d.P.n)]      # who changed team, for the numbers afterwards
    real_num = getattr(m, '_real_num', {}) or {}; renum = 0
    for x in sel:
        lab = _label(m, x); tri = real.get(x)
        if not tri: failed.append(lab + ': not matched to a real NHL team'); continue
        T = sync.TRI_TEAM0[tri] + 1; C = d.player_get(x, 'dXSB'); stuck.pop(x, None)
        if C == T:
            if x in real_num and d.player_get(x, 'sVRt') != real_num[x]: renum += 1     # number only: set below
            else: log.append('%s: already on %s by now, nothing to do.' % (lab, tri))
            continue
        g = G_(m.summary(x)['pos']); cur_tri = sync.TEAM_NAME.get(C - 1) if 1 <= C <= 32 else None; near = m.summary(x).get('ovr', 60)
        cands = _swap_cands(m, x, T, tri, cur_tri, real, g, near)
        parked = not cands and _is_parked(d, x, T)
        if parked and x not in spot_ids:
            # nothing is ticked for the user here: a parked player only comes up when he was chosen on purpose
            failed.append('%s: stays on the farm team: nobody on the NHL roster of %s is missing from the real list to swap with' % (lab, tri)); continue
        c = plan_carry(m, x, T)
        if c['ok']:
            try: log.append(call_up(m, x, T) if 37 <= C <= 68 else carry(m, x, T))
            except (ValueError, AssertionError) as e: failed.append('%s → %s: %s' % (lab, tri, e)); continue
            done += 1; scratched.add(x); continue
        if parked:
            failed.append('%s: stays on the farm team: %s' % (lab, c['why'])); continue
        if C == 0 and _first_empty_row(m, T, g) is not None:                  # a free agent: an empty spot before anyone makes way
            try: log.append('%s: %s' % (lab, move_to(m, x, T)))
            except (ValueError, AssertionError) as e: failed.append('%s → %s: %s' % (lab, tri, e)); continue
            done += 1; scratched.add(x); continue
        if not cands:
            try: note = _bump_in(m, x, tri, g, real)
            except Exception as e: failed.append('%s → %s: %s' % (lab, tri, e)); stuck[x] = {'to': tri, 'why': str(e)}; continue
            done += 1; log.append(note); continue
        y = min(cands)[2]; ty = d.player_get(y, 'dXSB'); swap = _has_row(m, x)
        try:
            trade(m, x, y) if swap else replace(m, y, x)
            A = _ahl(m); _set_owner(m, A, [x, y])          # x is now owned by his NHL team; y by whatever team he landed on
        except ValueError as e:
            failed.append('%s: %s' % (lab, e)); stuck[x] = {'to': tri, 'why': str(e)}; continue
        done += 1
        log.append('%s: %s, swapped with %s: %s.%s' % (lab, _went(m, A, x, C), _label(m, y), _went(m, A, y, ty),
                                                        " Each took the other's line spot." if swap else ''))
    d._maps = None
    # numbers: the selected players wear their real NHL number; anyone who changed team keeps his number unless it is
    # taken there, then he gives way (a player already on the team keeps his)
    moved = [p for p in range(d.P.n) if p >= len(team0) or d.player_get(p, 'dXSB') != team0[p]]
    nlog = _settle_real(m, [d.player_get(p, 'dXSB') for p in moved + sel], sel, newcomers=set(moved))
    if nlog: log.append('Numbers: ' + '; '.join(nlog) + '.')
    note = _inherited_spots_note(sync.TEAM_NAME.get(d.player_get(p, 'dXSB') - 1) for p in moved if p not in scratched and 1 <= d.player_get(p, 'dXSB') <= 32)
    if note: log.append(note)
    return {'moved': done, 'renumbered': renum, 'lines': log, 'failed': failed}


def _ea_table():
    """normalised name -> (overall, position) from EA's top 300 (data/ea300.txt) and nhlratings.net (data/nhlratings.txt)."""
    tab = {}; base = os.path.join(TOOL, '..', 'data')
    try:
        for line in open(os.path.join(base, 'nhlratings.txt'), encoding='utf8'):
            if line.startswith('#') or '|' not in line: continue
            n, o = line.rsplit('|', 1)
            try: tab[eaattr._nk(n.strip())] = (int(o), None)
            except ValueError: pass
    except OSError: pass
    try:
        for line in open(os.path.join(base, 'ea300.txt'), encoding='utf8'):
            f = line.rstrip('\n').split('|')
            if len(f) > 4:
                try: tab[eaattr._nk(f[1] + ' ' + f[2])] = (int(f[3]), {'CEN': 'C'}.get(f[4], f[4]))
                except ValueError: pass
    except OSError: pass
    return tab

def _guess_role(g, pos, ovr):
    if g == 'G': return 2 if ovr >= 88 else 3 if ovr >= 80 else 4 if ovr >= 72 else 5
    if g == 'D': return 3 if ovr >= 78 else 4 if ovr >= 70 else 5
    return 2 if ovr >= 90 else 3 if ovr >= 80 else 4 if ovr >= 72 else 5

def _bio_spec(spec, bio):
    """Put the NHL draft and birth country (nhlapi.bios) into a create() spec. Returns a note for the log line.
    No bio (offline): the player is created undrafted with the country of the player he is built from, as before."""
    from . import national
    if not bio: return ', draft and country not downloaded'
    notes = []
    dr = bio.get('draft')
    if not dr:
        notes.append('undrafted')
    elif nhlapi.draft_team(dr[1]):
        year, tri, rnd, overall = dr
        spec.update(draft_year=year, draft_team=tri, draft_round=rnd, draft_pick=overall)
        notes.append('drafted %d by %s' % (year, nhlapi.draft_team(tri)))
    else:
        notes.append('drafted %d by %s, a team the game does not have, so left undrafted' % (dr[0], dr[1] or '?'))
    cname = nhlapi.BIRTH_COUNTRY.get(bio.get('country') or '')
    if cname:
        spec['country'] = national.COUNTRIES[cname]; notes.append(cname)
    return ', ' + ', '.join(notes)

def create_missing(m, api_ids):
    """Create real NHL players who are not in the game. Each takes the roster row of a spare player (one who is not on any real NHL roster) on his real NHL team;
    if that team has no spare of the position, a spare on its AHL affiliate (he is then parked there, like Park does). Overall comes from EA's top 300 /
    nhlratings.net, otherwise a depth default; role and potential are guessed from overall and age. Nothing is saved."""
    import json
    from ahl_apply import Ahl
    from .players import create
    api = nhlapi.load_cache(API_TXT); recs = {r[0]: (t, r) for t, pl in api.items() for r in pl}
    if not recs: return {'done': 0, 'failed': ['No saved NHL roster snapshot available. Run the check with an internet connection first.'], 'log': []}
    if getattr(m, '_real', None) is None: realcheck(m, refresh=False)
    real = m._real; d = m.d; ea = _ea_table(); log = []; failed = []; done = 0
    try: hands = {int(k): v for k, v in json.load(open(HANDS_JSON, encoding='utf8')).items()}
    except Exception: hands = {}
    A = _ahl(m); aff = {}
    for t0, p in A.parent.items(): aff.setdefault(p, t0)
    protected = set(A.nhl) | set(Ahl.realset)
    api_ids = [int(x) for x in api_ids]
    bios = nhlapi.bios([a for a in api_ids if a in recs], BIOS_JSON)
    for aid in api_ids:
        if aid not in recs: failed.append('#%s: not in the saved NHL roster copy - run the check again' % aid); continue
        tri, r = recs[aid]; name = r[1] + ' ' + r[2]; pc = r[4]; g = 'G' if pc == 'G' else ('D' if pc == 'D' else 'F')
        y = int(r[5][:4]) if len(r) > 5 and (r[5] or '')[:4].isdigit() else None   # a namesake born years apart is another person
        if any(m.names[i] == (r[1], r[2]) and (y is None or abs(d.player_get(i, 'qFnd') + 1900 - y) <= 1) for i in range(d.P.n)):
            failed.append(name + ': a player with that name and birth year is already in the game, so he is not created twice'); continue
        eo = ea.get(eaattr._nk(name)); ovr = eo[0] if eo else {'F': 68, 'D': 66, 'G': 66}[g]
        pos = {'C': 'C', 'L': 'LW', 'R': 'RW', 'G': 'G'}.get(pc) or (eo[1] if eo and eo[1] in ('LD', 'RD') else ('RD' if hands.get(aid) == 'R' else 'LD'))
        dob = r[5]
        if not dob: failed.append(name + ': the NHL list has no birth date'); continue
        age = 2026 - int(dob[:4]); pot = 'HIGH' if age <= 22 else ('MED' if age <= 26 else 'LOW')
        T1 = sync.TRI_TEAM0[tri] + 1
        cands = [p for p in range(d.P.n) if m.names[p][1] and d.player_get(p, 'dXSB') == T1 and p not in real and G_(m.summary(p)['pos']) == g and _has_row(m, p)]
        where = tri
        if not cands:
            t0 = aff.get(T1); occ = A.occupants(t0) if t0 is not None else {}
            cands = [v for v in occ if v not in protected and v not in real and G_(m.summary(v)['pos']) == g]
            where = (A.sy.tname.get(t0) if t0 is not None else '?') + ' (%s farm team)' % tri
        if not cands: failed.append('%s: no spare %s on %s or its farm team to take the place of' % (name, {'F': 'forward', 'D': 'defenceman', 'G': 'goalie'}[g], tri)); continue
        out = min(cands, key=lambda v: (d.player_get(v, 'dbBW') != 0, m.summary(v).get('ovr', 0)))
        spec = {'first': r[1], 'last': r[2], 'pos': pos, 'dob': dob, 'number': r[3], 'ovr': ovr, 'role': _guess_role(g, pos, ovr), 'pot': pot, 'replace_id': out}
        bio_note = _bio_spec(spec, bios.get(aid))
        try: newp, msg = create(m, spec)
        except Exception as e: failed.append('%s: %s' % (name, e)); continue
        msg += myratings.apply_new(m, newp)          # issue 14: his card from the user's ratings list, if he is in it
        real[newp] = tri; protected.add(newp); done += 1
        if _num(r):
            if getattr(m, '_real_num', None) is None: m._real_num = {}
            m._real_num[newp] = _num(r)
        nlog = _settle_real(m, [d.player_get(newp, 'dXSB'), d.player_get(out, 'dXSB')], [newp], newcomers={newp, out})
        log.append('%s created on %s (%s, overall %d%s%s). %s%s' % (name, where, pos, ovr, '' if eo else ', estimated', bio_note, msg,
                                                                   (' Numbers: ' + '; '.join(nlog) + '.') if nlog else ''))
    d._maps = None
    return {'created': done, 'lines': log, 'failed': failed}


def draft_fix(m, apply=False, country=True):
    """Fill in the real draft (and, with country=True, the birth country) of players the save lists as undrafted who
    are on the NHL roster list (data/api32.txt), matched by name and birth year as create_missing does. Mostly players
    Create missing made before it read the draft: they were all stored undrafted with a copied country. Players the
    NHL lists as undrafted, or drafted by a team the game does not have, are left alone. Nothing is saved."""
    from . import national
    from .players import _draft, put_draft
    api = nhlapi.load_cache(API_TXT)
    if not api:
        return {'drafts': 0, 'countries': 0, 'lines': ['No saved NHL roster list. Run Check real rosters with an internet connection first.'], 'applied': False}
    by = {}
    for pl in api.values():
        for r in pl: by.setdefault((r[1], r[2]), []).append(r)
    d = m.d; found = []
    for i in range(d.P.n):
        if not m.names[i][1] or d.player_get(i, 'YKzW') != 255: continue
        y = d.player_get(i, 'qFnd') + 1900
        rs = [r for r in by.get(m.names[i], []) if (r[5] or '')[:4].isdigit() and abs(int(r[5][:4]) - y) <= 1]
        if len(rs) == 1: found.append((i, rs[0][0]))   # two namesakes born a year apart: don't guess
    bios = nhlapi.bios([a for _, a in found], BIOS_JSON)
    names = {v: k for k, v in national.COUNTRIES.items()}
    lines = []; drafts = countries = 0; missing = 0; changed = []
    for i, aid in found:
        bio = bios.get(aid)
        if not bio: missing += 1; continue
        spec = {}; _bio_spec(spec, bio)
        drt = _draft(spec); what = []
        if drt:
            what.append('drafted %d by %s (round %d, pick %d)' % (drt[0], nhlapi.draft_team(spec['draft_team']), drt[2], drt[1]))
            if apply: put_draft(d, i, drt)
            drafts += 1
        c = spec.get('country')
        if country and c is not None and c != d.player_get(i, national.NAT_TAG):
            what.append('country %s -> %s' % (names.get(d.player_get(i, national.NAT_TAG), '?'), names[c]))
            if apply: national.set_country(m, i, c)
            countries += 1
        if what:
            lines.append('%s: %s' % (_label(m, i), ', '.join(what))); changed.append(i)
    if missing:
        lines.append('%d player(s) left as they are: their NHL page could not be downloaded.' % missing)
    if apply and changed:
        _mark(m, changed, 'Fix', 'draft / country filled in for %d player(s)' % len(changed))
    return {'drafts': drafts, 'countries': countries, 'lines': lines, 'applied': bool(apply),
            'message': 'Draft filled in for %d player(s), country for %d' % (drafts, countries)}


# ---------------- Daily Faceoff sync
def dfo_preview(m, refresh=True, teams=None):
    """Download the Daily Faceoff lines (or use the saved copy) and work out what each team would look like. Changes nothing.
    `teams` (tri codes): only those teams are downloaded, planned and listed; None = all 32."""
    from sources import dailyfaceoff as dfosync
    data, info = dfosync.fetch_all(refresh, teams=teams)
    if teams is not None: data = {t: v for t, v in data.items() if t in set(teams)}
    plans = dfosync.plan_all(m, data)
    if teams is not None: plans = {t: p for t, p in plans.items() if t in set(teams)}
    m._dfo_plans = plans
    teams = []
    for tri in sorted(plans):
        p = plans[tri]
        teams.append({k: p.get(k) for k in ('tri', 'name', 'status', 'reason', 'updated', 'changed', 'notes', 'lines')})
    return {'teams': teams, 'info': info}

def dfo_team(m, tri, refresh=True):
    """One NHL team's Daily Faceoff lines as picks for the team lines window (player ids in the window's slot order,
    the same lists dfo_apply hands to set_lines), plus the notes (injured scratched, not found, filled). Changes nothing."""
    from sources import dailyfaceoff as dfosync
    tri = (tri or '').upper()
    if tri not in sync.TRI_TEAM0: raise ValueError('Daily Faceoff only has the 32 NHL teams, not %r' % tri)
    data, info = dfosync.fetch_all(refresh, teams=[tri])
    p = dfosync.plan_all(m, {tri: data[tri]} if tri in data else {})[tri]
    out = {k: p.get(k) for k in ('tri', 'name', 'status', 'reason', 'updated', 'changed', 'notes', 'F', 'D', 'G', 'special')}
    out['info'] = info
    return out

def dfo_apply(m, tris):
    """Apply the planned Daily Faceoff lines for the chosen teams to the open roster (not saved until you save)."""
    plans = getattr(m, '_dfo_plans', None)
    if not plans: raise ValueError('Fetch the Daily Faceoff lines first.')
    done = []; failed = []
    for tri in tris:
        p = plans.get(tri)
        if not p or p['status'] != 'ok': failed.append(f"{tri}: {p['reason'] if p else 'no plan'}"); continue
        try: set_lines(m, tri, p['F'], p['D'], p['G'], p['special']); done.append(tri)
        except Exception as e: failed.append(f'{tri}: {e}')
    return {'applied': len(done), 'teams': done, 'failed': failed}


# ---------------- AHL roster sync (issue #19, plan item 19)
def _creator_pos(pos):
    """The position the player creator wants (C / LW / RW / LD / RD / G) for a source position. A source may give only the
    group: 'D' becomes a left defenceman and a generic 'F' (the feed's fallback, 195 of the 840 players in a fetched file)
    a centre. It used to fall through to 'LD', so every created forward was a defenceman on a defenceman's roster row."""
    from ratings_policy import group_of
    if pos in ('C', 'LW', 'RW', 'LD', 'RD', 'G'): return pos
    g = group_of(pos)
    return 'G' if g == 'G' else ('LD' if g == 'D' else 'C')

def _ensure_real(m):
    """The AHL / league sync leaves a player on the real NHL list on his NHL club (see ahl_sync.plan), which needs the
    real-roster check's result. When no check ran yet in this session, read it from the saved NHL rosters (no download)."""
    if getattr(m, '_real', None) is None:
        try: realcheck(m, refresh=False)
        except Exception: m._real = {}

def ahl_preview(m):
    """What the static AHL rosters file (data/ahl_rosters.txt, sources/ahl.py)
    would change in the open roster: moves between clubs / the free agents,
    players to be created, and notes that need a human look. Changes nothing
    and writes no journal entry. When the file is absent there is no data:
    an empty preview with `ok: false` and the guidance to show, not an error."""
    from sources import ahl as ahl_src
    from sources import ahl_sync
    src = ahl_src.AhlSource()
    teams = src.fetch_teams()
    if not teams:
        return {'ok': False, 'error': 'data/ahl_rosters.txt is not present - put the static AHL rosters file in the data folder (see GUI_README.md) and try again',
                'changes': [], 'unmatched': [], 'as_of': ''}
    _ensure_real(m)
    p = ahl_sync.plan(m, teams)
    m._ahl_plan = p   # the plan the preview showed (apply recomputes its own)
    changes = []
    for mv in p['moves']:
        changes.append({'kind': 'move', 'team': mv['team'], 'player': mv['name'], 'player_id': mv['id'], 'detail': mv['detail']})
    for a in p['adds']:
        changes.append({'kind': 'add', 'team': a['team'], 'player': a['name'], 'player_id': None, 'detail': a['detail']})
    for n in p['notes']:
        changes.append({'kind': 'note', 'team': n['team'], 'player': n.get('player', ''), 'player_id': n.get('id'), 'detail': n['text']})
    return {'ok': True, 'as_of': src._as_of(), 'changes': changes, 'unmatched': p['unmatched']}

def ahl_apply(m):
    """Apply the AHL roster sync to the open roster (not saved until you save).
    Re-reads the file and the current roster, then: a matched player on
    the wrong club is moved by the issue #13 move engine, where the players
    the file lists on the target team are never displaced (`keep`); a player
    nobody in the save matches is created with the issue #21 policy ratings.
    Part A of the policy is enforced for the whole batch: a byte snapshot of
    the existing players' rating rows is taken first and checked at the end,
    so a sync can never have changed an existing player's ratings. The whole
    batch is one journal entry (the server's jop); one Undo takes it all back."""
    from sources import ahl as ahl_src
    from sources import ahl_sync
    import ratings_policy
    from .players import create   # local: players -> sync_ops at module level would cycle
    src = ahl_src.AhlSource()
    teams = src.fetch_teams()
    if not teams:
        return {'applied': 0, 'lines': [], 'failed': ['data/ahl_rosters.txt is not present - put the static AHL rosters file in the data folder and try again']}
    d = m.d
    _ensure_real(m)
    p = ahl_sync.plan(m, teams)
    if not p['moves'] and not p['adds']:
        return {'applied': 0, 'lines': [], 'failed': [], 'message': 'AHL rosters already match the open roster - nothing to do.'}
    snap = ratings_policy.snapshot_ratings(m)
    applied = 0; log = []; failed = []
    for mv in p['moves']:                                     # 1. matched players go to their source team (an unlisted player is displaced, never released on his own)
        try:
            # plan's keep dict is keyed by team0 (the team number minus one)
            msg = move_to(m, mv['id'], mv['to'], keep=p['keep'].get(mv['to'] - 1, ()))
        except Exception as e:
            failed.append('%s -> %s: %s' % (mv['name'], mv['team'], e)); continue
        applied += 1; log.append('%s: %s' % (mv['name'], msg))
    for a in p['adds']:                                       # 2. nobody matches -> create with policy ratings
        name = a['name']; parts = name.split()
        if len(parts) < 2:
            failed.append('%s: the file does not give a full name (first and last)' % name); continue
        first, last = ' '.join(parts[:-1]), parts[-1]
        if len(a['src'].dob) != 10:
            failed.append('%s: the file has no birth date - create him manually' % name); continue
        pos = _creator_pos(a['src'].pos)
        g = ratings_policy.group_of(pos)
        t1 = a['t0'] + 1
        cands = []
        for i in range(d.P.n):
            if not m.names[i][1] or d.player_get(i, 'dXSB') != t1 or i in p['keep'].get(a['t0'], ()):
                continue
            if G_(m.summary(i)['pos']) != g or not _has_row(m, i):
                continue
            cands.append((d.player_get(i, 'dbBW') != 0, m.summary(i).get('ovr', 0), i))
        if not cands:
            failed.append('%s: no room on %s - every player with a row there is listed in the file, so none may be displaced' % (name, a['team'])); continue
        victim = min(cands)[2]
        r = a['rating']
        spec = {'first': first, 'last': last, 'pos': pos, 'dob': a['src'].dob, 'number': 0,
                'ovr': r['ovr'], 'role': r['role'], 'pot': r['pot'], 'replace_id': victim}
        try:
            newp, msg = create(m, spec)
        except Exception as e:
            failed.append('%s: %s' % (name, e)); continue
        msg += myratings.apply_new(m, newp)          # issue 14: his card from the user's ratings list, if he is in it
        # the file lists him there: the next create on this club must not take his row (it used to, a created player
        # ranks first as a victim: no NHL owner and a low formula rating)
        p['keep'].setdefault(a['t0'], set()).add(newp)
        applied += 1; log.append('%s created on %s (overall %d, %s). %s' % (name, a['team'], r['ovr'], r['from'], msg))
    ratings_policy.check_ratings_unchanged(m, snap)
    d._maps = None
    return {'applied': applied, 'lines': log, 'failed': failed}


# ---------------- generic sync: preview / select / apply (issue #20, plan item 20)
# One code path for every source registered in tool/sources: sync_preview
# serialises the source's ChangeSet (stable ids c000, c001, ... in changeset
# order) and sync_apply executes exactly the selected changes, reusing each
# source's apply machinery - DFO line / injury selections go through one
# set_lines (#10) call per team, the AHL selections through the issue #19
# plan (keep-protected moves, then policy-rating creates).
# The changeset is recomputed in the current state before applying: a
# selected id that no longer exists in it is reported failed, never
# silently skipped.

import inspect as _inspect

# the kinds the user can actually select per source; the others a changeset
# may express are informational (DFO 'filled / dropped / kept injured' are
# consequences of the line plan, notes are just to be read)
ACTIONABLE_KINDS = {
    'dailyfaceoff': {'line', 'injury'},
    'ahl': {'move', 'add'},
}
_DEFAULT_ACTIONABLE = set(('add', 'move', 'remove', 'line', 'injury'))

# friendly guidance when a source has no data at all (issue #20)
_SYNC_NO_DATA = {
    'ahl': 'data/ahl_rosters.txt is not present - put the static AHL rosters file in the data folder (see GUI_README.md) and try again',
    'dailyfaceoff': 'no Daily Faceoff data is available (no saved copy, and the download failed) - check the connection and try again',
}


def _actionable(source_key, kind):
    if source_key in ACTIONABLE_KINDS:
        return kind in ACTIONABLE_KINDS[source_key]
    from sources import manual_csv
    if source_key in manual_csv.MANUAL_LEAGUES:
        # the manual league files are rosters only: moves and creates are the
        # actionable kinds, notes stay informational (issue #22)
        return kind in ('move', 'add')
    return kind in _DEFAULT_ACTIONABLE


def _sync_no_data(source_key):
    """Friendly guidance for a source that has no data to sync from (issue #20,
    extended for the manual league files in issue #22: name the exact file,
    the committed template to copy it from, and the per-league reviews)."""
    if source_key in _SYNC_NO_DATA:
        return _SYNC_NO_DATA[source_key]
    from sources import manual_csv
    if source_key in manual_csv.MANUAL_LEAGUES:
        return ('%s has no data: create data/%s from data/manual_rosters_template.txt '
                '(the format is the ahl_rosters.txt one) and try again - '
                'docs/sync-sources.md explains how each league is sourced'
                % (manual_csv.MANUAL_LEAGUES[source_key], manual_csv.FILES[source_key]))
    return 'the source has no data to sync from'


def _change_id(i):
    """Stable id of the i-th change in changeset order - the preview and the
    apply agree on ids as long as the state (and the source data) is unchanged."""
    return 'c%03d' % i


def sync_source_info():
    """[{key, name, league, needs_network, capabilities}] for the Sync page's
    source picker - driven by the source registry, so a new source shows up
    with no UI change (issue #20)."""
    from sources import sources as _sources
    reg = _sources()
    return [{'key': k, 'name': reg[k].name or k, 'league': reg[k].league,
             'needs_network': reg[k].needs_network, 'capabilities': reg[k].capabilities}
            for k in sorted(reg)]


def _fetch_teams(src, refresh):
    """src.fetch_teams(), passing `refresh` only to sources whose signature
    accepts it (Daily Faceoff does; the static AHL file does not)."""
    if 'refresh' in _inspect.signature(src.fetch_teams).parameters:
        return src.fetch_teams(refresh=refresh)
    return src.fetch_teams()


def sync_preview(m, source_key, refresh=False):
    """What syncing `source_key` would change in the open roster, serialised
    for the Sync page: every change gets a stable id (c000, c001, ... in
    changeset order) and an `actionable` flag (selectable or informational),
    plus the source's label / league / as-of / preview info, the teams
    touched and per-kind counts. Writes nothing to the save. ->
    {'ok': True, 'source', 'name', 'league', 'as_of', 'info', 'changes',
     'unmatched', 'teams', 'counts'}; when the source cannot be fetched (or
    has no data) {'ok': False, 'source', 'name', 'league', 'error', ...}.
    """
    from sources import get_source
    src = get_source(source_key)()    # KeyError -> 400 listing the known keys
    try:
        teams = _fetch_teams(src, refresh)
    except ValueError as e:
        return {'ok': False, 'source': source_key, 'name': src.name or source_key,
                'league': src.league, 'error': str(e), 'changes': [], 'unmatched': []}
    if not teams:
        return {'ok': False, 'source': source_key, 'name': src.name or source_key,
                'league': src.league, 'error': _sync_no_data(source_key),
                'changes': [], 'unmatched': []}
    cs = src.changeset(m, teams)
    changes = []
    counts = {}
    for i, ch in enumerate(cs.changes):
        counts[ch.kind] = counts.get(ch.kind, 0) + 1
        changes.append({'id': _change_id(i), 'kind': ch.kind, 'team': ch.team,
                        'player': ch.player, 'player_id': ch.player_id, 'detail': ch.detail,
                        'actionable': _actionable(source_key, ch.kind)})
    # the Sync page renders structured unmatched entries; a source that
    # reports plain names still previews (issue #20)
    unmatched = [u if isinstance(u, dict) else {'name': u, 'team': '', 'pos': '', 'detail': ''} for u in cs.unmatched]
    return {'ok': True, 'source': source_key, 'name': src.name or source_key,
            'league': src.league, 'as_of': cs.as_of, 'info': src.preview_info(),
            'changes': changes, 'unmatched': unmatched,
            'teams': sorted({c.team for c in cs.changes}), 'counts': counts}


def sync_apply(m, source_key, selected):
    """Apply exactly the selected changes (ids from sync_preview) as one
    batch (the server wraps the batch in a single 'sync' journal entry;
    nothing is written to disk until Save). The changeset is recomputed in
    the current state first: a selected id that no longer exists in it - the
    preconditions changed - is reported failed, never silently skipped, and
    a selected change of a non-actionable kind is reported as such. An empty
    selection is a no-op with a message. -> {'applied', 'lines', 'failed'}"""
    from sources import get_source
    selected = [str(s) for s in (selected or [])]
    if not selected:
        return {'applied': 0, 'lines': ['Nothing selected - nothing to do.'], 'failed': []}
    src = get_source(source_key)()
    try:
        teams = _fetch_teams(src, False)
    except ValueError as e:
        return {'applied': 0, 'lines': [], 'failed': ['cannot apply: ' + str(e)]}
    if not teams:
        return {'applied': 0, 'lines': [], 'failed': [_sync_no_data(source_key)]}
    if source_key == 'dailyfaceoff':
        from sources import dailyfaceoff as dfo
        data, _info = dfo.fetch_all(refresh=False)
        plans = dfo.plan_all(m, data)
        return _apply_dfo(m, plans, src.changeset(m, teams), selected)
    from sources import manual_csv as _manual
    if source_key == 'ahl' or source_key in _manual.MANUAL_LEAGUES:
        # the AHL file and the manual league files (issue #22) share one
        # plan / apply core; `league` picks the #21 policy base table
        from sources import ahl_sync
        _ensure_real(m)
        p = ahl_sync.plan(m, teams, source_key=source_key, league=src.league)
        return _apply_ahl(m, p, src.changeset(m, teams), selected)
    # the registry can hold sources the Sync page previews but that have no
    # apply path yet (issue #20): refuse loudly rather than guessing a
    # mechanism and mis-applying the ticked changes
    return {'applied': 0, 'lines': [], 'failed': ['%s: this source previews from the Sync page but has no apply path yet - the ticked changes were not applied' % src.name]}


def _dfo_slot(label):
    """'Forwards 1 LW' / 'Defence 2 RD' / 'Goalie 1' / 'Power play 1 C' /
    'Penalty kill 2 LD' - the labels dailyfaceoff._team_changes writes into
    a line change's detail - -> (which, unit, slot index), or None."""
    from sources import dailyfaceoff as dfo
    parts = label.split()
    try:
        if parts[0] == 'Forwards':
            return ('F', None, (int(parts[1]) - 1) * 3 + {'LW': 0, 'C': 1, 'RW': 2}[parts[2]])
        if parts[0] == 'Defence':
            return ('D', None, (int(parts[1]) - 1) * 2 + {'LD': 0, 'RD': 1}[parts[2]])
        if parts[0] == 'Goalie':
            return ('G', None, int(parts[1]) - 1)
        if parts[0] == 'Power':
            return (None, 'PP' + parts[2], dfo.PP_SLOTS.index(parts[3]))
        if parts[0] == 'Penalty':
            return (None, 'PK' + parts[2], dfo.PK_SLOTS.index(parts[3]))
    except (IndexError, ValueError, KeyError):
        pass
    return None


def _apply_dfo(m, plans, cs, selected):
    """The selected Daily Faceoff line / injury changes: per team, start from
    the current lineup, move every selected even-strength slot to the
    occupant the plan wants for it, scratch the selected injured players
    (the plan's fill takes the slot) and write the team back with ONE
    set_lines (#10). A team whose plan is not ok, whose lines are unreadable
    or whose mixed lineup fails set_lines's validation fails as a team; a
    special unit that would reference players outside the final 20 is left
    out and reported failed instead of taking the even-strength changes down
    with it."""
    import lineup as lu
    from .lines import set_lines
    by_id = {_change_id(i): ch for i, ch in enumerate(cs.changes)}
    by_team = {}
    failed = []
    for s in selected:
        ch = by_id.get(s)
        if ch is None:
            failed.append('selected change %s is no longer in the changeset (the state changed - run the preview again)' % s)
            continue
        if ch.kind not in ACTIONABLE_KINDS['dailyfaceoff']:
            failed.append('%s: %r changes are informational and cannot be selected' % (ch.player or ch.team, ch.kind))
            continue
        by_team.setdefault(ch.team, []).append(ch)
    applied = 0; log = []
    for tri in sorted(by_team):
        chs = by_team[tri]
        p = plans.get(tri)
        if not p or p['status'] != 'ok':
            r = (p or {}).get('reason', 'no Daily Faceoff data for this team')
            for ch in chs:
                failed.append('%s: %s' % (tri, r))
            continue
        cur = lu.read_all(m, tri)
        if cur is None:
            r = lu.explain_unreadable(m, tri)
            for ch in chs:
                failed.append('%s: %s' % (tri, r))
            continue
        F, D, G = list(cur['EVF']), list(cur['EVD']), list(cur['G'])
        plan_get = {
            'F': lambda i: p['F'][i] if i < len(p['F']) else None,
            'D': lambda i: p['D'][i] if i < len(p['D']) else None,
            'G': lambda i: p['G'][i] if i < len(p['G']) else None,
        }
        lst_of = {'F': F, 'D': D, 'G': G}
        unit_sel = {}       # unit key -> {slot index} the user selected
        unit_changes = {}   # unit key -> [change] that touched the unit
        unit_fail = []
        bad_ch = set()      # changes already reported failed for this team
        nm = lambda i: None if i is None else '%s %s' % m.names[i]
        for ch in chs:
            if ch.kind == 'line':
                lab = ch.detail.split(':', 1)[0]
                tgt = _dfo_slot(lab)
                if tgt is None:
                    unit_fail.append('%s: cannot parse slot %r (run the preview again)' % (ch.player, lab))
                    bad_ch.add(ch)
                    continue
                which, unit, idx = tgt
                if unit is None:
                    occ = plan_get[which](idx)
                    if occ is None:
                        unit_fail.append('%s: the plan has no occupant for %s' % (ch.player, lab))
                        bad_ch.add(ch)
                        continue
                    lst_of[which][idx] = occ
                else:
                    u = p.get('special', {}).get(unit)
                    if not u or idx >= len(u) or u[idx] is None:
                        unit_fail.append('%s: the plan has no %s unit (run the preview again)' % (ch.player, unit))
                        bad_ch.add(ch)
                        continue
                    unit_sel.setdefault(unit, set()).add(idx)
                    unit_changes.setdefault(unit, []).append(ch)
            else:    # 'injury': scratch the named player, the plan's fill takes his slot
                hit = None
                for which in ('F', 'D', 'G'):
                    for idx, x in enumerate(lst_of[which]):
                        if x is not None and nm(x) == ch.player:
                            hit = (which, idx)
                            break
                    if hit:
                        break
                if hit is None:
                    unit_fail.append("%s: not in the team's lineup anymore (run the preview again)" % ch.player)
                    bad_ch.add(ch)
                    continue
                which, idx = hit
                occ = plan_get[which](idx)
                if occ is None:
                    unit_fail.append('%s: the plan has no replacement for his slot' % ch.player)
                    bad_ch.add(ch)
                    continue
                lst_of[which][idx] = occ
        # final special units: selected slots from the plan, the rest as they are now;
        # a unit the final 20 cannot hold is dropped (and reported) instead of failing the team
        special = {}
        for unit, idxs in sorted(unit_sel.items()):
            cur_u = list(cur.get(unit, []) or [])
            fin = list(cur_u)
            for i in idxs:
                if i < len(p['special'][unit]):
                    fin[i] = p['special'][unit][i]
            dressed = set(F) | set(D) | set(G)
            if any(x is not None and x not in dressed for x in fin):
                for ch in unit_changes.get(unit, []):
                    if ch in bad_ch:
                        continue
                    unit_fail.append('%s: %s includes players outside the selected 20-man lineup' % (ch.player, unit))
                    bad_ch.add(ch)
                continue
            special[unit] = fin
        if unit_fail:
            failed.extend(unit_fail)
        try:
            set_lines(m, tri, F, D, G, special or None)
        except Exception as e:
            for ch in chs:
                failed.append('%s %s: %s' % (tri, ch.player, e))
            continue
        for ch in chs:
            if ch in bad_ch:
                continue    # already reported (a dropped unit / unparseable slot)
            applied += 1
            log.append('%s: %s' % (tri, ch.detail if ch.kind == 'line' else ch.player + ' scratched - the plan fills the slot'))
    return {'applied': applied, 'lines': log, 'failed': failed}


def _apply_ahl(m, p, cs, selected):
    """The selected entries of the issue #19 plan, in the same order and with
    the same machinery as ahl_apply: moves first (the players
    the source lists on the target team are never displaced), then creates
    with the signed-off #21 policy ratings. `p` is the plan recomputed in the
    current state, so the keep set and the victim search see the file in
    full, not just the selection."""
    import ratings_policy
    from .players import create
    d = m.d
    by_id = {_change_id(i): ch for i, ch in enumerate(cs.changes)}
    sel_moves, sel_adds = set(), set()
    failed = []
    for s in selected:
        ch = by_id.get(s)
        if ch is None:
            failed.append('selected change %s is no longer in the changeset (the state changed - run the preview again)' % s)
            continue
        if ch.kind == 'move':
            sel_moves.add(ch.player_id)
        elif ch.kind == 'add':
            sel_adds.add(ch.player)
        else:
            failed.append('%s: %r changes are informational and cannot be selected' % (ch.player or ch.team, ch.kind))
    pmoves = [mv for mv in p['moves'] if mv['id'] in sel_moves]
    pads = [a for a in p['adds'] if a['name'] in sel_adds]
    if not pmoves and not pads and not failed:
        return {'applied': 0, 'lines': ['Nothing to apply - the selection matches no change.'], 'failed': failed}
    snap = ratings_policy.snapshot_ratings(m)
    applied = 0; log = []
    for mv in pmoves:                                              # 1. matched players go to their source team (an unlisted player is displaced, never released on his own)
        try:
            msg = move_to(m, mv['id'], mv['to'], keep=p['keep'].get(mv['to'] - 1, ()))
        except Exception as e:
            failed.append('%s -> %s: %s' % (mv['name'], mv['team'], e)); continue
        applied += 1; log.append('%s: %s' % (mv['name'], msg))
    for a in pads:                                                 # 2. nobody matches -> create with policy ratings
        name = a['name']; parts = name.split()
        if len(parts) < 2:
            failed.append('%s: the source does not give a full name (first and last)' % name); continue
        first, last = ' '.join(parts[:-1]), parts[-1]
        if len(a['src'].dob) != 10:
            failed.append('%s: the source has no birth date - create him manually' % name); continue
        pos = _creator_pos(a['src'].pos)
        g = ratings_policy.group_of(pos)
        t1 = a['t0'] + 1
        cands = []
        for i in range(d.P.n):
            if not m.names[i][1] or d.player_get(i, 'dXSB') != t1 or i in p['keep'].get(a['t0'], ()):
                continue
            if G_(m.summary(i)['pos']) != g or not _has_row(m, i):
                continue
            cands.append((d.player_get(i, 'dbBW') != 0, m.summary(i).get('ovr', 0), i))
        if not cands:
            failed.append('%s: no room on %s - every player with a row there is listed in the source, so none may be displaced' % (name, a['team'])); continue
        victim = min(cands)[2]
        r = a['rating']
        spec = {'first': first, 'last': last, 'pos': pos, 'dob': a['src'].dob, 'number': 0,
                'ovr': r['ovr'], 'role': r['role'], 'pot': r['pot'], 'replace_id': victim}
        try:
            newp, msg = create(m, spec)
        except Exception as e:
            failed.append('%s: %s' % (name, e)); continue
        msg += myratings.apply_new(m, newp)          # issue 14: his card from the user's ratings list, if he is in it
        # the file lists him there: the next create on this club must not take his row (it used to, a created player
        # ranks first as a victim: no NHL owner and a low formula rating)
        p['keep'].setdefault(a['t0'], set()).add(newp)
        applied += 1; log.append('%s created on %s (overall %d, %s). %s' % (name, a['team'], r['ovr'], r['from'], msg))
    ratings_policy.check_ratings_unchanged(m, snap)
    d._maps = None
    return {'applied': applied, 'lines': log, 'failed': failed}


def sync_link_search(m, source_key, q):
    """The search box of the Sync page's unmatched list: normalised (the
    shared dfo_match norm - accents / punctuation ignored) substring search
    over every named player of the open save. A plain scan, not
    model.search: the latter is index-based and the in-memory test model
    carries no index. -> up to 30 {id, name, team, pos, ovr}."""
    from dfo_match import norm
    nq = norm(q or '')
    if not nq:
        return []
    d = m.d
    out = []
    for i in range(d.P.n):
        f, l = m.names[i]
        if not l or nq not in norm(f) + norm(l):
            continue
        t = d.player_get(i, 'dXSB')
        s = m.summary(i)
        out.append({'id': i, 'name': '%s %s' % (f, l),
                    'team': 'the free agents' if t == 0 else (m.club_name(t) or 'team %d' % t),
                    'pos': s['pos'], 'ovr': s.get('ovr', 0)})
        if len(out) >= 30:
            break
    return out
