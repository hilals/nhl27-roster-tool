"""Put every drafted NHL prospect (data/draft_picks.txt 2024-26 + data/prospects.txt NHL prospect pools) into a slot.
 - prospect already in the game: parent club (dbBW) = his NHL club; if he sits on a junk team he moves to a junior/Euro stand-in team
 - prospect missing (skaters only): created on the junior/Euro team of his real club (or a stand-in), parent = NHL club,
   rating estimated from draft slot and age, role/potential from draft slot
NHL roster players (api32 + Daily Faceoff) and real AHL players are never touched.
Usage: python3 prospects_apply.py <slot> [--dry]"""
import sys, os, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui')); sys.path.insert(0, os.path.join(HERE, '..', 'data'))
import model, sync, lineup, newplayers, goalie_create, leagues
from dfo_match import norm
from ahl_match import grp
import ahl_apply
from ahl_apply import Ahl, DEFQ

DATA = os.path.join(HERE, '..', 'data')
TODAY_YEAR = 2026
OVERRIDE = {   # name -> (overall, role)  user / scouting judgement
    'Michael Hage': (78, 2), 'Alexander Zharovsky': (76, 2), 'Gavin McKenna': (81, 2), 'Ivar Stenberg': (79, 2),
}
POOL_POS = {'C': 'C', 'L': 'LW', 'R': 'RW', 'D': 'D', 'G': 'G'}

def load_drafts():
    out = []
    p = os.path.join(DATA, 'draft_picks.txt')
    if not os.path.isfile(p): return out
    for line in open(p, encoding='utf8'):
        if line.startswith('#') or line.count('|') < 8: continue
        y, ov, rd, tri, fi, la, pos, club, lg = line.rstrip('\n').split('|')[:9]
        out.append(dict(year=int(y), pick=int(ov), rnd=int(rd), tri=tri, first=fi, last=la, pos=pos, club=club, league=lg))
    return out

COUNTRY = {}
try:
    for _l in open(os.path.join(DATA, 'prospect_countries.txt'), encoding='utf8'):
        if '|' in _l and not _l.startswith('#'): _a, _b = _l.strip().split('|'); COUNTRY[_a] = _b
except OSError: pass

def load_pool():
    out = []
    p = os.path.join(DATA, 'prospects.txt')
    if not os.path.isfile(p): return out
    for line in open(p, encoding='utf8'):
        p = line.rstrip('\n').split('|')
        if len(p) < 5: continue
        out.append(dict(tri=p[0], first=p[1], last=p[2], pos=POOL_POS.get(p[3], 'C'), dob=p[4]))
    return out

def build():
    P = collections.OrderedDict()
    for r in sorted(load_drafts(), key=lambda r: (-r['year'], r['pick'])):
        k = (norm(r['last']), norm(r['first'])[:3]); r = dict(r); r['dob'] = None; r['ptri'] = None; P[k] = r
    for r in load_pool():
        k = (norm(r['last']), norm(r['first'])[:3])
        if k in P and grp(P[k]['pos']) == grp(r['pos']): P[k]['dob'] = r['dob']; P[k]['ptri'] = r['tri']
        else: P[k] = dict(first=r['first'], last=r['last'], pos=r['pos'], dob=r['dob'], year=None, pick=None, rnd=None, tri=r['tri'], ptri=r['tri'], club=None, league=None)
    return list(P.values())

def _band(key):
    """(lo, hi) of a league's team-number band, from the registry (issue 19:
    the pools and search ranges below come from leagues.py, never fixed
    numbers - the old fixed ranges named different clubs in NHL 27)."""
    return leagues.LEAGUES[key].team_numbers[0]

def _name_match(g, b):
    """The club-name matching rule by_club has always used: equal, or one is a
    >=4-char prefix of the other (the kOtt names are short forms - 'Köln'
    matches the normalised 'kolner', 'Färjestads' matches 'farjestad' - so
    prefix matching is what finds them)."""
    return bool(g) and (g == b or (len(g) >= 4 and len(b) >= 4 and (b.startswith(g) or g.startswith(b))))

CHL = {k.upper(): _band(k) for k in ('ohl', 'qmjhl', 'whl')}
#: junior + European search range for club-name lookups (OHL start .. Mixed European end)
JUNIOR_EURO = (_band('ohl')[0], _band('mixed_europe')[1])
LEAGUE_POOL = {c: list(range(_band(k)[0], _band(k)[1] + 1))
               for c, k in (('SWEDEN', 'shl'), ('FINLAND', 'liiga'), ('CZECHIA', 'czech'),
                            ('SWISS', 'swiss_nl'), ('GERMANY', 'del'))}
#: European club aliases by normalised club name, resolved through the
#: buDa-based name map at runtime (issue 19: the old fixed numbers named
#: different clubs in NHL 27 - 127 is Halifax now, not Quebec). 'dusseldorf'
#: was dropped: measured on the RC1 copy, NHL 27's DEL band (207-220) has no
#: Düsseldorf club at all, so the alias could never resolve.
ALIAS = ('quebec', 'frolunda', 'farjestad', 'linkoping', 'timra', 'vaxjo', 'assat',
         'koln', 'munchen', 'sodertalje', 'brynas', 'lulea', 'djurgarden')
#: US-based CHL clubs by name (issue 19), resolved through the name map at
#: runtime. In the old game these were the fixed numbers 138/144/150/151/153/
#: 156 (WHL) and 98/99/112 (OHL); measured on the NHL 27 copy only 153
#: (Spokane) still means the same club - the rest are Canadian WHL clubs or
#: OHL/ECHL clubs that are not on the US list.
US_CHL = ('everett', 'portland', 'seattle', 'spokane', 'tricity', 'wenatchee',
          'erie', 'flint', 'saginaw')

#: The leagues a prospect may sit on: the club leagues (issue 19 follow-up).
#: National, classic and PWHL are playable in the game but are not club
#: rosters - the old t >= 257 rule kept prospects off the national and mode
#: teams, and "not playable" alone would let them stay parked on a national
#: team (e.g. the USA juniors on team 351).
CLUB_LEAGUES = ('nhl', 'ahl', 'echl', 'ohl', 'qmjhl', 'whl', 'swedish_2nd', 'shl',
                'liiga', 'del', 'czech', 'swiss_nl', 'mixed_europe')

def junk(t):
    """True when a prospect sitting on team number t is on a junk team: he is a
    free agent, or his team's league is not one of the club leagues (issue 19
    follow-up: national / classic / PWHL / CHEL / circuit / top-prospect /
    unknown teams are all junk - as the old t >= 257 rule treated them)."""
    lg = leagues.league_of(t)
    return t == 0 or lg is None or lg.key not in CLUB_LEAGUES


class Placer:
    def __init__(self, sy, valid):
        self.valid = valid
        self.names = {t: norm(sy.tname.get(t - 1, '') or '') for t in range(JUNIOR_EURO[0], JUNIOR_EURO[1] + 1) if t in valid}
        self.load = collections.Counter()
    def _find(self, b):
        """the team number whose name matches the normalised club name b, or None."""
        for t in sorted(self.names):
            if _name_match(self.names[t], b): return t
        return None
    def _numbered(self, wanted):
        """numbers whose club name matches any of the normalised names in
        `wanted` (issue 19: clubs chosen by name, not by fixed number)."""
        return [t for t in sorted(self.names) if any(_name_match(self.names[t], w) for w in wanted)]
    def by_club(self, club, league):
        if not club: return None
        base = club.upper().replace(' JR.', '').replace(' II', '').strip(); b = norm(base)
        if b in ALIAS:
            t = self._find(b)
            if t is not None: return t
        lg = (league or '').upper().split(' - ')[-1]
        rng = CHL[lg] if lg in CHL else JUNIOR_EURO
        for t in range(rng[0], rng[1] + 1):
            if _name_match(self.names.get(t, ''), b): return t
        return None
    def standin(self, league):
        lg = (league or '').upper()
        if lg == 'ECHL': return self.balance(list(range(_band('echl')[0], _band('echl')[1] + 1)))
        for key, pool in LEAGUE_POOL.items():
            if lg.startswith(key): return self.balance(pool)
        if lg.startswith('OHL') or lg == 'HIGH-ON': return self.balance(list(range(CHL['OHL'][0], CHL['OHL'][1] + 1)))
        if lg.startswith('QMJHL'): return self.balance(list(range(CHL['QMJHL'][0], CHL['QMJHL'][1] + 1)))
        if lg.startswith('WHL'): return self.balance(list(range(CHL['WHL'][0], CHL['WHL'][1] + 1)))
        if lg and lg.split('-')[0] in ('SLOVAKIA', 'LATVIA', 'DENMARK', 'RUSSIA', 'BELARUS', 'KAZAKHSTAN', 'NORWAY', 'FRANCE', 'ITALY', 'AUSTRIA', 'POLAND', 'SLOVENIA'): return self.balance(list(range(CHL['QMJHL'][0], CHL['QMJHL'][1] + 1)))
        return self.balance(self._numbered(US_CHL))
    def balance(self, pool):
        pool = [t for t in pool if t in self.valid] or sorted(self.valid)
        return min(pool, key=lambda t: (self.load[t], pool.index(t)))
    def place(self, pr):
        t = self.by_club(pr.get('club'), pr.get('league'))
        if t is None: t = self.standin(pr.get('league'))
        self.load[t] += 1; return t

def est_ovr(pick, age):
    if pick is None: base = 60
    else: base = 74 if pick <= 3 else 71 if pick <= 10 else 69 if pick <= 20 else 67 if pick <= 32 else 65 if pick <= 64 else 63 if pick <= 96 else 61 if pick <= 128 else 59
    adj = 3 if age >= 21 else 2 if age == 20 else 1 if age == 19 else -1 if age <= 17 else 0
    return base + adj
def est_role(pick, rnd, g):
    if rnd is None: return 6
    return 3 if (rnd == 1 and pick <= 16) else 4 if rnd == 1 else 5 if rnd <= 3 else 6
def est_pot(rnd): return 'HIGH' if rnd == 1 else 'MED' if rnd in (2, 3) else 'LOW'

def main(slot, dry):
    m = model.Model(slot); d = m.d
    A = Ahl(m); Ahl.realset = {i for pl in A.plan().values() for i, _ in pl if i is not None}
    am = A.am; tm = A.tm; sy = A.sy
    allp = build(); print('prospects in data:', len(allp))
    by_team = collections.defaultdict(list)
    for i in range(d.P.n):
        if m.names[i][1]: by_team[d.player_get(i, 'dXSB')].append(i)
    def byear(i): return d.player_get(i, 'qFnd') + 1900
    notes = []; boost = []; gm = [None]
    def find(pr):
        full = pr['first'] + ' ' + pr['last']; y = int(pr['dob'][:4]) if pr['dob'] else (pr['year'] - 18)
        i = am.find(full, pr['pos'], f'{y}-07-01')
        if i is not None: return i
        g = grp(pr['pos'])
        c = [i for i in am.by.get(norm(pr['last']), []) if norm(m.names[i][0]) == norm(pr['first']) and lineup.group(m.summary(i)['pos']) == g and abs(byear(i) - y) <= (4 if not pr['dob'] else 1)]
        if len(c) == 1: return c[0]
        c2 = [i for i in am.by.get(norm(pr['last']), []) if norm(m.names[i][0]) == norm(pr['first']) and abs(byear(i) - y) <= (1 if pr['dob'] else 2)]
        if len(c2) == 1: return c2[0]
        import difflib
        nf = norm(pr['first']); nl = norm(pr['last']); best = None
        for j in range(d.P.n):
            if not m.names[j][1]: continue
            if abs(byear(j) - y) > (1 if pr['dob'] else 2): continue
            if norm(m.names[j][0])[:3] != nf[:3]: continue
            r = difflib.SequenceMatcher(None, norm(m.names[j][1]), nl).ratio()
            if r >= 0.84 and lineup.group(m.summary(j)['pos']) == g and (best is None or r > best[0]): best = (r, j)
        if best: notes.append(f'FUZZY {pr["first"]} {pr["last"]} ~ {m.names[best[1]][0]} {m.names[best[1]][1]}')
        return best[1] if best else None
    placer = Placer(sy, {t for t in range(_band('echl')[0], JUNIOR_EURO[1] + 1) if len(by_team[t]) >= 15}); stats = collections.Counter(); created = []; matched = {}
    for pr in allp:
        i = find(pr)
        if i is not None and (i in A.nhl or i in Ahl.realset): stats['nhl_or_ahl_skip'] += 1; boost.append((i, pr)); continue
        pr['id'] = i
        if i is not None: matched[i] = pr
    protected = set(matched) | set(A.nhl) | set(Ahl.realset)
    occ_cache = {}
    def occupants(t0):
        if t0 not in occ_cache:
            o = {}
            for i in by_team[t0 + 1]:
                r = tm.row_of(i, t0)
                if r is not None: o[i] = r
            occ_cache[t0] = o
        return occ_cache[t0]
    def victim(t0, g):
        occ = occupants(t0)
        if g == 'G':
            cands = [v for v in occ if v not in protected and d.player_get(v, 'dbBW') == 0 and lineup.group(tm.pos(v)) == 'G'] or [v for v in occ if v not in protected and lineup.group(tm.pos(v)) == 'G']
            return min(cands, key=lambda v: m.summary(v).get('ovr', 0)) if cands else None
        cands = [v for v in occ if v not in protected and d.player_get(v, 'dbBW') == 0 and lineup.group(tm.pos(v)) != 'G']
        if not cands: cands = [v for v in occ if v not in protected and lineup.group(tm.pos(v)) != 'G']
        if not cands: return None
        return min(cands, key=lambda v: (lineup.group(tm.pos(v)) != g, m.summary(v).get('ovr', 0)))
    for pr in sorted(allp, key=lambda p: (p['pick'] is None, p['pick'] or 0)):
        if 'id' not in pr: continue
        full = pr['first'] + ' ' + pr['last']; g = grp(pr['pos']); i = pr['id']
        tri = pr['ptri'] or pr['tri']; par = sync.TRI_TEAM0[tri] + 1
        if i is not None:
            t = d.player_get(i, 'dXSB'); cur = d.player_get(i, 'dbBW')
            if 1 <= t <= 68: stats['already_pro'] += 1; boost.append((i, pr)); continue
            if (pr['ptri'] or cur == 0) and cur != par:
                stats['parent_set'] += 1
                if not dry: d.player_put(i, 'dbBW', par)
            else: stats['parent_kept'] += 1
            if junk(t):
                v = None
                for _try in range(40):
                    if _try == 0: t1 = placer.place(pr)
                    elif _try >= 3:
                        cand = sorted((t for t in placer.valid if JUNIOR_EURO[0] <= t <= JUNIOR_EURO[1]), key=lambda t: (placer.load[t], t)); t1 = cand[(_try - 3) % len(cand)]; placer.load[t1] += 1
                    else: t1 = placer.standin(pr.get('league')); placer.load[t1] += 1
                    t0 = t1 - 1; tm.t = t0
                    v = victim(t0, g)
                    if v is not None: break
                if v is None: notes.append(f'no victim for {full} on {t1}'); continue
                stats['relocated'] += 1; notes.append(f'MOVE {full} -> {sy.tname.get(t1 - 1)}')
                if dry: continue
                rp = tm.row_of(i, t - 1) if t >= 1 else None
                vr = occupants(t0).pop(v)
                if rp is not None: lineup.swap_rows(tm, v, i)
                else: lineup.remap_in(tm, i, v, parent=par)
                d.player_put(i, 'dbBW', par); occupants(t0)[i] = vr; protected.add(i)
            continue
        age = TODAY_YEAR - (int(pr['dob'][:4]) if pr['dob'] else pr['year'] - 18)
        if pr['year'] is None and age > 21:
            c = COUNTRY.get(full, 'NA'); pr['league'] = {'RUS': 'RUSSIA', 'SWE': 'SWEDEN', 'FIN': 'FINLAND', 'CZE': 'CZECHIA'}.get(c, 'ECHL'); pr['club'] = None
        for _try in range(40):
            if _try == 0: t1 = placer.place(pr)
            elif _try >= 3:
                cand = sorted((t for t in placer.valid if JUNIOR_EURO[0] <= t <= JUNIOR_EURO[1]), key=lambda t: (placer.load[t], t)); t1 = cand[(_try - 3) % len(cand)]; placer.load[t1] += 1
            else: t1 = placer.standin(pr.get('league')); placer.load[t1] += 1
            t0 = t1 - 1; tm.t = t0
            v = victim(t0, g)
            if v is not None: break
        if v is None: notes.append(f'no victim for {full} on {t1}'); continue
        if g == 'G':
            pk = pr['pick']; base = 59 if pk is None else 66 if pk <= 32 else 63 if pk <= 64 else 60 if pk <= 128 else 58
            ovr = min(72, base + (0 if pr['year'] else (1 if age >= 24 else 0) + (1 if age >= 26 else 0)) + (3 if age >= 21 else 2 if age == 20 else 1 if age == 19 else -1 if age <= 17 else 0))
            role = 4 if pr['rnd'] == 1 else 5; pot = est_pot(pr['rnd']) if pr['rnd'] else None
            stats['created_goalie'] += 1; created.append((full, 'G', tri, sy.tname.get(t1 - 1), ovr, age, pk))
            if dry: continue
            vr = occupants(t0).pop(v)
            if gm[0] is None: gm[0] = goalie_create.GoalieMaker(m, exclude=A.nhl)
            if not hasattr(d, '_next_oaz'): d._next_oaz = max(d.player_get(p, 'oazN') for p in range(d.P.n)) + 1
            dob = pr['dob'] or f'{pr["year"] - 18}-07-01'
            dr = (pr['year'], pr['pick'], pr['rnd'], sync.TRI_TEAM0[pr['tri']] + 1) if pr['year'] else None
            np_, num = gm[0].create(tm, A.zrow, A.free_ids, v, vr, t1, pr['first'], pr['last'], dob, par, ovr, role, pot, {d.player_get(p, 'sVRt') for p in occupants(t0)}, dr)
            occupants(t0)[np_] = vr; protected.add(np_)
            continue
        ovr, role = OVERRIDE.get(full, (est_ovr(pr['pick'], age) + (0 if pr['year'] else (1 if age >= 24 else 0) + (1 if age >= 26 else 0)), est_role(pr['pick'], pr['rnd'], g)))
        pot = 'HIGH' if full in OVERRIDE else est_pot(pr['rnd'])
        stats['created'] += 1; created.append((full, pr['pos'], tri, sy.tname.get(t1 - 1), ovr, age, pr['pick']))
        sim = ['%s %s(%s,%d)' % (m.names[j][0], m.names[j][1], sy.tname.get(d.player_get(j, 'dXSB') - 1, '-'), byear(j)) for j in am.by.get(norm(pr['last']), [])]
        if sim: notes.append('SIMILAR to new %s: %s' % (full, '; '.join(sim[:4])))
        if dry: continue
        vr = occupants(t0).pop(v)
        tmpl = A.pick_template(pr['pos'], ovr); d._next_w = next(A.free_ids)
        if not hasattr(d, '_next_oaz'): d._next_oaz = max(d.player_get(p, 'oazN') for p in range(d.P.n)) + 1
        used = {d.player_get(p, 'sVRt') for p in occupants(t0)}; num = next(x for x in list(range(40, 99)) + list(range(10, 40)) if x not in used)
        dob = pr['dob'] or f'{pr["year"] - 18}-07-01'
        newp = newplayers.add_skater(d, m.sk, tmpl, (0, pr['first'][:24], pr['last'][:24], num, 'D' if g == 'D' else 'F', dob), 0, num, log=lambda s: None)
        d.player_put(newp, 'dXSB', t1)
        y = int(dob[:4]); d.player_put(newp, 'qFnd', y - 1900); d.player_put(newp, 'oENT', y - 1881)
        if pr['year']:
            d.player_put(newp, 'YKzW', pr['year'] - 1900); d.player_put(newp, 'tTfW', pr['pick']); d.player_put(newp, 'ccjU', pr['rnd']); d.player_put(newp, 'vgWu', sync.TRI_TEAM0[pr['tri']] + 1)
        else:
            d.player_put(newp, 'YKzW', 255); d.player_put(newp, 'tTfW', 0); d.player_put(newp, 'ccjU', 0); d.player_put(newp, 'vgWu', 0)
        d.player_put(newp, 'dbBW', par)
        w = d.player_get(newp, 'wBIz'); k = tm.g(vr, 'XSWT'); d.put(d.L, d.lf, A.zrow[k], 'ykFq', w)
        d.player_put(v, 'dXSB', 0); d.player_put(v, 'dbBW', 0); tm.p(vr, 'sVRt', num)
        if lineup.group(tm.pos(v)) != g: tm.p(vr, 'QgFs', DEFQ[g])
        m.names[newp] = (pr['first'], pr['last']); m.edited.add(newp); d._maps = None
        occupants(t0)[newp] = vr; protected.add(newp)
        det = m.detail(newp); cur_o = m.summary(newp)['ovr']; dl = ovr - cur_o
        attrs = {kk: max(1, min(99, vv + dl)) for kk, vv in det['attrs'].items()}
        m.edit(newp, {'ovr': ovr, 'attrs': attrs, 'role': role, 'pot': pot})
    if not dry:
        for i, pr in boost:
            full = pr['first'] + ' ' + pr['last']; sm = m.summary(i)
            if sm['kind'] != 'S': continue
            ch = {}
            if full in OVERRIDE:
                ovr, role = OVERRIDE[full]
                if ovr > sm['ovr']:
                    det = m.detail(i); ch['ovr'] = ovr; ch['attrs'] = {kk: max(1, min(99, vv + ovr - sm['ovr'])) for kk, vv in det['attrs'].items()}
                if sm['role'] in (0, None) or role < sm['role']: ch['role'] = role
                if sm['pot'] != 'HIGH': ch['pot'] = 'HIGH'
            elif pr['rnd'] == 1 and pr['year'] and pr['year'] >= 2025 and pr['pick'] <= 15 and sm['pot'] != 'HIGH': ch['pot'] = 'HIGH'
            if ch and m.edit(i, ch): stats['boosted'] += 1; notes.append(f'BOOST {full}: {ch.get("ovr", "")} {ch.get("role", "")} {ch.get("pot", "")}')
    print(dict(stats)); print('created', len(created))
    rep = os.path.join(DATA, 'prospects_report.txt')
    if not dry:
        with open(rep, 'w', encoding='utf8') as f:
            for c in created: f.write('CREATED %s %s %s -> %s ovr %d age %d pick %s\n' % c)
            for n in notes: f.write(n + '\n')
        import verify_crc
        print(m.save(slot))
    else:
        with open('/tmp/pa_created.txt', 'w', encoding='utf8') as f:
            for c in created: f.write('NEW %s %s %s -> %s ovr %d age %d pick %s\n' % c)
            for n in notes: f.write(n + '\n')
    for n in notes[:30]: print('  note', n)

if __name__ == '__main__':
    main(sys.argv[1], '--dry' in sys.argv)
