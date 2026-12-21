"""Sync team lines from Daily Faceoff (dailyfaceoff.com line combinations) into the open roster.

Synced: even-strength forward lines, defence pairs, goalies, power play 1 and 2, penalty kill 1 and 2. The other lineups (4-man
power play, penalty kill 3, 3-man penalty kill, 4 on 4, 3 on 3, extra attacker, shootout) keep their current players.
Players Daily Faceoff lists as injured (injured reserve / out) are NOT dressed: the game has no injuries, so they are scratched
and the slot goes to the best healthy player. Day-to-day players stay in the lines.

fetch_all() downloads the 32 team pages (public pages, robots.txt allows them; fetched once per click, cached for a while);
plan_all(m, data) works out, per team, who goes where in the open roster without changing anything.
Issue #17: the module moved to tool/sources/dailyfaceoff.py (the Daily Faceoff Source plugin; the class is at the bottom of this file).
"""
import itertools, json, os, re, time, unicodedata, urllib.request
import concurrent.futures as cf
import lineup, sync

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, '..', '..', 'data', 'dfo_cache.json')   # issue #17: this file moved one level deeper
URL = 'https://www.dailyfaceoff.com/teams/%s/line-combinations'
UA = 'Mozilla/5.0 (NHL 27 roster editor; personal use)'
ALIAS = {'MON': 'MTL', 'NAS': 'NSH', 'NJ': 'NJD', 'LA': 'LAK', 'SJ': 'SJS', 'TB': 'TBL', 'VEG': 'VGK', 'WAS': 'WSH', 'CLB': 'CBJ', 'WIN': 'WPG', 'UTAH': 'UTA', 'ARI': 'UTA'}
OUT = ('ir', 'out', 'ltir', 'suspended')               # injury statuses that get a player scratched
PP_SLOTS = ('C', 'LD', 'LW', 'RW', 'RD')               # slot positions in the game's order (see lineup.MODE)
PK_SLOTS = ('C', 'LW', 'LD', 'RD')


def norm(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]', '', s)


# ---------------------------------------------------------------- download
def _page(slug, timeout=20):
    req = urllib.request.Request(URL % slug, headers={'User-Agent': UA})
    h = urllib.request.urlopen(req, timeout=timeout).read().decode('utf8', 'replace')
    mt = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
    if not mt: raise ValueError('Daily Faceoff page layout changed (no data block) for ' + slug)
    return json.loads(mt.group(1))['props']['pageProps']


# Daily Faceoff team page slug -> tri code. Since late 2026 the page lists the teams as 'nhlTeams'
# ({slug, name}, no abbreviation) instead of 'sortedTeams' ({shortName, slug}).
SLUG_TRI = {
    'anaheim-ducks': 'ANA', 'boston-bruins': 'BOS', 'buffalo-sabres': 'BUF', 'calgary-flames': 'CGY',
    'carolina-hurricanes': 'CAR', 'chicago-blackhawks': 'CHI', 'colorado-avalanche': 'COL',
    'columbus-blue-jackets': 'CBJ', 'dallas-stars': 'DAL', 'detroit-red-wings': 'DET', 'edmonton-oilers': 'EDM',
    'florida-panthers': 'FLA', 'los-angeles-kings': 'LAK', 'minnesota-wild': 'MIN', 'montreal-canadiens': 'MTL',
    'nashville-predators': 'NSH', 'new-jersey-devils': 'NJD', 'new-york-islanders': 'NYI', 'new-york-rangers': 'NYR',
    'ottawa-senators': 'OTT', 'philadelphia-flyers': 'PHI', 'pittsburgh-penguins': 'PIT', 'san-jose-sharks': 'SJS',
    'seattle-kraken': 'SEA', 'st-louis-blues': 'STL', 'tampa-bay-lightning': 'TBL', 'toronto-maple-leafs': 'TOR',
    'utah-mammoth': 'UTA', 'utah-hockey-club': 'UTA', 'arizona-coyotes': 'UTA', 'vancouver-canucks': 'VAN',
    'vegas-golden-knights': 'VGK', 'washington-capitals': 'WSH', 'winnipeg-jets': 'WPG',
}


def _slugs(pp):
    """{tri: page slug} from a team page's team list (old 'sortedTeams' or current 'nhlTeams' layout)."""
    if pp.get('sortedTeams'):
        return {ALIAS.get(t['shortName'], t['shortName']): t['slug'] for t in pp['sortedTeams']}
    teams = pp.get('nhlTeams')
    if not teams: raise ValueError('Daily Faceoff page layout changed (no team list)')
    out = {SLUG_TRI[t['slug']]: t['slug'] for t in teams if t.get('slug') in SLUG_TRI}
    unknown = [t.get('slug') for t in teams if t.get('slug') not in SLUG_TRI]
    if unknown and len(out) < len(sync.TRI_TEAM0):
        raise ValueError('unknown Daily Faceoff team page(s): ' + ', '.join(map(str, unknown)))
    return out


def _team(pp):
    c = pp['combinations']
    pl = [{'name': p['name'], 'pos': p.get('positionIdentifier', ''), 'group': p.get('groupIdentifier', ''), 'inj': (p.get('injuryStatus') or '').lower()} for p in c.get('players', [])]
    return {'abbr': c.get('teamAbbreviation', ''), 'name': c.get('teamName', ''), 'updated': c.get('updatedAt', ''), 'players': pl}


def out_names(players):
    """Names of a team's players Daily Faceoff lists as out (injured reserve / out / LTIR / suspended;
    day-to-day players still play). The same rule scratches them in the lines sync."""
    return {p['name'] for p in players if (p['group'] == 'ir' and p['inj'] != 'dtd') or p['inj'] in OUT}


def injured_by_team(refresh=False):
    """{tri: {normalised name}} of the players who are out, from the saved Daily Faceoff copy
    (downloaded when refresh=True or when there is no copy yet). ({}, warning) when unavailable."""
    try:
        data, info = fetch_all(refresh)
    except Exception as e:
        return {}, 'Injuries unknown (no Daily Faceoff data: %s).' % e
    return {tri: {norm(n) for n in out_names(t.get('players', []))} for tri, t in data.items()}, info.get('warning')


def listed_names(refresh=False):
    """Normalised names of every player on any Daily Faceoff team page (healthy or out), from the saved copy.
    Issue #122: a player still on a team's page is not a retirement candidate. (set(), warning) when unavailable."""
    try:
        data, info = fetch_all(refresh)
    except Exception as e:
        return set(), 'Daily Faceoff data unavailable (%s).' % e
    return {norm(p['name']) for t in data.values() for p in t.get('players', [])}, info.get('warning')


def _stamp(t):
    return time.strftime('%Y-%m-%d %H:%M', time.localtime(t))


def _load_cache():
    """The saved copy, or None. Copies written before per-team downloads have no 'team_fetched'
    (every team then dates from 'fetched') and no 'slugs'."""
    try: c = json.load(open(CACHE, encoding='utf8'))
    except Exception: return None
    c.setdefault('team_fetched', {tri: c['fetched'] for tri in c.get('teams', {})})
    c.setdefault('slugs', {})
    return c


def fetch_all(refresh=True, max_age=6 * 3600, teams=None):
    """-> (data {tri: team}, info {source, as_of, warning?}). Falls back to the saved copy when the download fails.
    `teams` (tri codes) downloads only those teams: the saved copy keeps every other team as it was, so the
    injuries of the real-roster check still cover all 32. `data` always holds every team the saved copy has."""
    want = None if teams is None else [t for t in dict.fromkeys(teams) if t in sync.TRI_TEAM0]
    if want is not None and not want: raise ValueError('Pick at least one team.')
    cached = _load_cache(); now = time.time()
    def saved(**extra):
        ts = [cached['team_fetched'].get(t, cached['fetched']) for t in (want or cached['teams'])]
        return cached['teams'], {'source': 'saved', 'as_of': _stamp(min(ts) if ts else cached['fetched']), **extra}
    if not refresh and cached: return saved()
    if cached and refresh and all(now - cached['team_fetched'].get(t, 0) < 300 for t in (want or sync.TRI_TEAM0)):
        return saved(note='downloaded less than 5 minutes ago')
    try:
        slugs = dict(cached['slugs']) if cached else {}
        first = None
        if want is None or any(t not in slugs for t in want):
            first = _page('montreal-canadiens')
            slugs = _slugs(first)
        get = sorted(slugs) if want is None else want
        miss = [t for t in get if t not in slugs]
        if miss: raise ValueError('no Daily Faceoff page for ' + ', '.join(miss))
        def one(tri):
            return tri, _team(first if (first is not None and slugs[tri] == 'montreal-canadiens') else _page(slugs[tri]))
        got = {}
        with cf.ThreadPoolExecutor(4) as ex:
            for tri, t in ex.map(one, get): got[tri] = t
        if want is None:
            bad = [t for t in sync.TRI_TEAM0 if t not in got]
            if bad: raise ValueError('no data for ' + ', '.join(bad))
        data = dict(cached['teams']) if cached else {}
        data.update(got)
        tf = dict(cached['team_fetched']) if cached else {}
        tf.update({t: now for t in got})
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        json.dump({'fetched': min(tf.values()), 'teams': data, 'team_fetched': tf, 'slugs': slugs}, open(CACHE, 'w', encoding='utf8'))
        return data, {'source': 'live', 'as_of': _stamp(now)}
    except Exception as e:
        if cached: return saved(warning='Could not download from Daily Faceoff (%s).' % e)
        raise ValueError('Could not download from Daily Faceoff and there is no saved copy: %s' % e)


# ---------------------------------------------------------------- planning
def _cost(natpos, slot):
    if natpos == slot: return 0
    if slot in ('LW', 'RW') and natpos in ('LW', 'RW', 'C'): return 1
    if slot == 'C' and natpos in ('LW', 'RW'): return 1
    if slot in ('LD', 'RD') and natpos in ('LD', 'RD'): return 1
    return 3


def _arrange(ids, slots, info):
    """Order `ids` over the unit's slots so natural positions fit best (e.g. the centre on the 'C' slot, defencemen on D slots)."""
    best = None
    for perm in itertools.permutations(range(len(ids))):
        c = sum(_cost(info[ids[p]]['pos'], s) for p, s in zip(perm, slots))
        if best is None or c < best[0]: best = (c, perm)
    return [ids[p] for p in best[1]]


class Planner:
    def __init__(self, m):
        self.m = m; self.cache = {}

    def pool(self, tri):
        m = self.m; tm = lineup.Team(m, tri); out = {}
        for i in range(m.d.P.n):
            if m.d.player_get(i, 'dXSB') == tm.t + 1 and tm.row_of(i) is not None:
                s = m.summary(i); f, l = m.names[i]
                out[i] = {'id': i, 'first': f, 'last': l, 'pos': s['pos'], 'ovr': s.get('ovr', 0), 'grp': lineup.group(s['pos']), 'full': norm(f + l), 'ln': norm(l)}
        return out

    def on_farm(self, name, tri):
        """True when a player of this exact name sits on `tri`'s AHL affiliate, owned by `tri` (a real player of the team who is
        not on its NHL roster in the game: he can be called up under Check real rosters)."""
        m = self.m; T = sync.TRI_TEAM0[tri] + 1; n = norm(name)
        return any(norm(f + l) == n and m.d.player_get(i, 'dXSB') > 32 and m.d.player_get(i, 'dbBW') == T for i, (f, l) in enumerate(m.names) if l)

    def match(self, name, pool):
        li = links.linked_player_id(self.m, 'dailyfaceoff', name)   # user's search-and-link choice wins (issue #20)
        if li is not None and li in pool:
            return li
        n = norm(name)
        hit = [p for p in pool.values() if p['full'] == n]
        if len(hit) == 1: return hit[0]['id']
        parts = name.split()
        for k in range(1, len(parts)):                                  # every split of first / last name
            last = norm(' '.join(parts[k:])); first = norm(' '.join(parts[:k]))
            c = [p for p in pool.values() if p['ln'] == last]
            c2 = [p for p in c if norm(p['first'])[:3] == first[:3] or (norm(p['first']) and first and norm(p['first'])[0] == first[0] and (len(norm(p['first'])) <= 2 or len(first) <= 2))]
            if len(c2) == 1: return c2[0]['id']
            if not c2 and len(c) == 1 and k == len(parts) - 1: return c[0]['id']      # Tommy / Thomas style nickname, the only player of that last name
        return None

    def plan(self, tri, t):
        m = self.m; nm = lambda i: '%s %s' % m.names[i]
        tm = lineup.Team(m, tri)
        if lineup.read_all(m, tri) is None:
            return {'tri': tri, 'name': t['name'], 'status': 'skip', 'reason': "this roster's slot columns for the team are not readable"}
        pool = self.pool(tri); info = pool
        pl = t['players']
        injured_names = out_names(pl)
        injured_ids = set(); missing = []; notes = {'injured': [], 'missing': [], 'filled': [], 'kept_injured': [], 'dropped': []}
        for n in sorted(injured_names):
            i = self.match(n, pool)
            if i is not None: injured_ids.add(i); notes['injured'].append(nm(i))
        used = set()

        def pick(name, grp):
            if not name: return None
            i = self.match(name, pool)
            if i is None: notes['missing'].append(name + (' (on the farm team: call him up under Check real rosters)' if self.on_farm(name, tri) else ' (not on this team in your roster)')); return None
            if i in injured_ids: return None                           # injured: scratched, slot gets filled
            if pool[i]['grp'] != grp: notes['missing'].append(name + ' (position group differs in your game)'); return None
            if i in used: return None
            used.add(i); return i

        def fill(grp, slotpos, label):
            c = [p for p in pool.values() if p['grp'] == grp and p['id'] not in used and p['id'] not in injured_ids]
            kept = False
            if not c:                                                    # nobody healthy left on this team in your roster: keep an injured player
                c = [p for p in pool.values() if p['grp'] == grp and p['id'] not in used]; kept = True
            if not c: return None
            c.sort(key=lambda p: (_cost(p['pos'], slotpos), -p['ovr']))
            i = c[0]['id']; used.add(i)
            if kept: notes['kept_injured'].append('%s: %s (injured, but your roster has nobody else for this slot)' % (label, nm(i)))
            else: notes['filled'].append('%s: %s' % (label, nm(i)))
            return i

        def slot(g, pos):
            for p in pl:
                if p['group'] == g and p['pos'] == pos: return p['name']
            return None

        F = []
        for ln in range(1, 5):
            for pos in ('lw', 'c', 'rw'):
                F.append(pick(slot('f%d' % ln, pos), 'F'))
        D = []
        for ln in range(1, 4):
            for pos in ('ld', 'rd'):
                D.append(pick(slot('d%d' % ln, pos), 'D'))
        G = [pick(slot('g', 'g1'), 'G'), pick(slot('g', 'g2'), 'G')]
        for k in range(12):
            if F[k] is None: F[k] = fill('F', ('LW', 'C', 'RW')[k % 3], 'forward line %d %s' % (k // 3 + 1, ('LW', 'C', 'RW')[k % 3]))
        for k in range(6):
            if D[k] is None: D[k] = fill('D', ('LD', 'RD')[k % 2], 'defence pair %d %s' % (k // 2 + 1, ('LD', 'RD')[k % 2]))
        for k in range(2):
            if G[k] is None: G[k] = fill('G', 'G', 'goalie %d' % (k + 1))
        if None in F + D + G or len(set(F + D + G)) != 20:
            return {'tri': tri, 'name': t['name'], 'status': 'skip', 'reason': 'not enough players on the team in your roster to fill 12 forwards, 6 defencemen and 2 goalies'}
        dressed = set(F + D + G)

        def unit(group, slots, label, avoid=()):
            names = [p['name'] for p in sorted((p for p in pl if p['group'] == group), key=lambda p: p['pos'])]
            ids = []
            for n in names:
                i = self.match(n, pool)
                if i is not None and i in dressed and i not in ids: ids.append(i)
            want = len(slots)
            cand = sorted([i for i in dressed if i not in ids and pool[i]['grp'] != 'G'], key=lambda i: (i in avoid, -pool[i]['ovr']))   # top up, best first, avoiding the first unit's players
            while len(ids) < want and cand:
                i = cand.pop(0); ids.append(i); notes['filled'].append('%s: %s' % (label, nm(i)))
            return _arrange(ids[:want], slots, info) if len(ids) >= want else None

        special = {}
        for key, group, slots, label in (('PP1', 'pp1', PP_SLOTS, 'power play 1'), ('PP2', 'pp2', PP_SLOTS, 'power play 2'),
                                         ('PK1', 'pk1', PK_SLOTS, 'penalty kill 1'), ('PK2', 'pk2', PK_SLOTS, 'penalty kill 2')):
            avoid = set(special.get({'PP2': 'PP1', 'PK2': 'PK1'}.get(key, ''), []))
            u = unit(group, slots, label, avoid)
            if u: special[key] = u
        cur = lineup.read_all(m, tri)
        # players who dress in your roster now but are not in the new lineup and are not injured: the site simply does not list them
        was = set(cur['EVF'] + cur['EVD'] + cur['G'])
        notes['dropped'] = sorted('%s (%s %d)' % (nm(i), pool[i]['pos'], pool[i]['ovr']) for i in was - dressed if i not in injured_ids and i in pool)
        changed = sum(a != b for a, b in zip(F, cur['EVF'])) + sum(a != b for a, b in zip(D, cur['EVD'])) + sum(a != b for a, b in zip(G, cur['G'])) + \
                  sum(a != b for k, v in special.items() for a, b in zip(v, cur[k]))
        show = lambda ids: [('%s (%s %d)' % (nm(i), pool[i]['pos'], pool[i]['ovr'])) for i in ids]
        lines = {'Forwards': [show(F[3 * k:3 * k + 3]) for k in range(4)], 'Defence': [show(D[2 * k:2 * k + 2]) for k in range(3)], 'Goalies': [show(G)]}
        for key, label in (('PP1', 'Power play 1'), ('PP2', 'Power play 2'), ('PK1', 'Penalty kill 1'), ('PK2', 'Penalty kill 2')):
            if key in special: lines[label] = [show(special[key])]
        return {'tri': tri, 'name': t['name'], 'status': 'ok', 'updated': t['updated'], 'changed': changed, 'notes': notes, 'lines': lines,
                'F': F, 'D': D, 'G': G, 'special': special}


def plan_all(m, data):
    pl = Planner(m); out = {}
    for tri in sync.TRI_TEAM0:
        if tri in data:
            try: out[tri] = pl.plan(tri, data[tri])
            except Exception as e: out[tri] = {'tri': tri, 'name': data[tri].get('name', tri), 'status': 'skip', 'reason': 'error: %s' % e}
        else: out[tri] = {'tri': tri, 'name': tri, 'status': 'skip', 'reason': 'no Daily Faceoff data'}
    return out


# ----------------------------------------------------------------- source plugin
# issue #17: this file moved from tool/dfosync.py. The fetch/plan machinery above
# is unchanged, and the GUI (ops.dfo_preview / dfo_apply) keeps calling
# fetch_all / plan_all directly. The class below wraps the same machinery in the
# common Source interface so the Sync page (#20) can serve every league alike.
from . import base, links


class DailyFaceoffSource(base.Source):
    """Daily Faceoff line combinations, all 32 NHL teams: rosters, lines, injuries.

    needs_network: the pages are downloaded once per refresh (public pages,
    robots.txt allows them); until then the recorded copy in data/dfo_cache.json
    is used. The pages publish no stats or ratings, so this source syncs no stats.
    """
    key = 'dailyfaceoff'
    league = 'nhl'
    name = 'Daily Faceoff'
    needs_network = True
    capabilities = {'rosters': True, 'lines': True, 'injuries': True, 'stats': False}

    def fetch_teams(self, refresh=True):
        """-> [SrcTeam] for the 32 NHL teams, keyed by tri code."""
        data, info = fetch_all(refresh)
        self._last_info = info     # the fetch's info (a warning when the download fell back to the saved copy)
        out = []
        for tri in sorted(data, key=lambda t: sync.TRI_TEAM0.get(t, 99)):
            t = data[tri]
            roster = [base.SrcPlayer(name=p['name'], pos=p['pos'], extra={'group': p['group'], 'injury': p['inj']}) for p in t['players']]
            out.append(base.SrcTeam(name=t['name'], tri=tri, slug=tri, roster=roster, lines=t['players'],
                                    injuries=[p.name for p in roster if (p.extra['group'] == 'ir' and p.extra['injury'] != 'dtd') or p.extra['injury'] in OUT]))
        return out

    def preview_info(self):
        """Info of the last fetch (source label, as-of, a fallback warning);
        the recorded copy's stamp when no fetch ran in this process."""
        info = getattr(self, '_last_info', None)
        if info is None:
            info = fetch_all(refresh=False)[1]
        return info

    def fetch_player(self, ref):
        """ref = the full name as Daily Faceoff lists it. -> SrcPlayer or None (uses the recorded copy)."""
        for t in self.fetch_teams(refresh=False):
            for p in t.roster:
                if p.name == ref:
                    return p
        return None

    def changeset(self, m, teams=None):
        """The change set a sync of `teams` (default: all 32) would produce against the open model `m`.
        Read-only: computes the plan, writes nothing (the Sync page, #20, applies it).
        `teams` may be [SrcTeam] (the Sync page passes what fetch_teams returned)
        or [tri codes]; selection is by the source slug, which for this source
        is the tri code (issue #20)."""
        want = {t.slug for t in teams} if teams is not None else None
        data, info = fetch_all(refresh=False)
        plans = plan_all(m, data)
        cs = base.ChangeSet(source=self.key, league=self.league, as_of=info.get('as_of', ''))
        for tri, p in plans.items():
            if want is not None and tri not in want:
                continue
            if p['status'] != 'ok':
                continue
            _team_changes(m, tri, p, cs)
        return cs


def _team_changes(m, tri, p, cs):
    """One team's plan -> Change objects: slot changes carry player ids, the plan's notes become name-only entries."""
    nm = lambda i: '%s %s' % m.names[i]
    cur = lineup.read_all(m, tri) or {}
    labels = []
    for k in range(4):
        labels += ['Forwards %d %s' % (k + 1, s) for s in ('LW', 'C', 'RW')]
    for k in range(3):
        labels += ['Defence %d %s' % (k + 1, s) for s in ('LD', 'RD')]
    labels += ['Goalie 1', 'Goalie 2']

    def diff(ids, curids, lab):
        for k, i in enumerate(ids):
            if i is None:
                continue
            old = curids[k] if k < len(curids) else None
            if old != i:
                cs.changes.append(base.Change('line', tri, nm(i), i, '%s: %s -> %s' % (lab[k], nm(old) if old is not None else '-', nm(i))))

    diff(p['F'], cur.get('EVF', []), labels)
    diff(p['D'], cur.get('EVD', []), labels[12:])
    diff(p['G'], cur.get('G', []), labels[18:])
    for key, lab in (('PP1', 'Power play 1'), ('PP2', 'Power play 2'), ('PK1', 'Penalty kill 1'), ('PK2', 'Penalty kill 2')):
        u = p.get('special', {}).get(key)
        if u:
            slots = PP_SLOTS if key.startswith('PP') else PK_SLOTS
            diff(u, cur.get(key, []), ['%s %s' % (lab, s) for s in slots])
    note_kind = {'injured': 'injury', 'filled': 'add', 'dropped': 'remove', 'kept_injured': 'note'}
    for k, kind in note_kind.items():
        for s in p.get('notes', {}).get(k, []):
            cs.changes.append(base.Change(kind, tri, s, None, s))
    # issue #20: the Sync page wants structured unmatched entries (its
    # search-and-link works off the name). notes['missing'] strings are
    # 'NAME (reason)' (both known reason suffixes); the legacy DFO view
    # keeps reading the plain strings from the plan's notes.
    for s in p.get('notes', {}).get('missing', []):
        name, sep, reason = s.rpartition(' (')
        cs.unmatched.append({'team': tri, 'name': name or s, 'pos': '', 'detail': reason.rstrip(')') if sep else ''})
