"""Put the real 2026-27 AHL rosters (data/ahl_rosters.txt) into the 32 AHL teams of a roster slot.
Players already in the game move onto the AHL team they really play for (they trade places with a player who is not on that real roster);
real players the game lacks are created (ratings estimated by age); goalies the game lacks are not created.
NHL players (data/api32.txt + Daily Faceoff lines) are never moved. Parent NHL club (dbBW) = the AHL team's affiliate.
Usage: python3 ahl_apply.py <slot> [--dry] [--teams=Laval,Chicago]"""
import sys, os, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui')); sys.path.insert(0, os.path.join(HERE, '..', 'data'))
import model, sync, lineup, newplayers, goalie_create
from dfo_match import Matcher, norm
from ahl_match import AhlMatcher, load_ahl, nhl_players, grp, GAME_NAME

DEFQ = {'F': 9, 'D': 4}
AGE_OVR = [(19, 62), (20, 65), (22, 68), (24, 70), (26, 71), (29, 72), (99, 73)]    # mean overall of AHL-team skaters in the game, by age
def est_ovr(age):
    for a, o in AGE_OVR:
        if age <= a: return o

def split_name(full):
    parts = full.split(); return parts[0], ' '.join(parts[1:])

class Ahl:
    def __init__(self, m):
        self.m = m; self.d = m.d; self.sy = sync.Sync(self.d)
        self.mt = Matcher(m); self.am = AhlMatcher(m); self.nhl = nhl_players(m, self.mt)
        self.ahl = load_ahl()
        self.tm = lineup.Team(m, 'ANA')
        d = self.d; L = d.L
        self.zrow = {}
        for zi in range(L.rec_cnt): self.zrow.setdefault(d.get(L, d.lf, zi, 'vfEq'), zi)
        self.parent = {}
        for t0 in range(36, 68):
            c = collections.Counter(d.player_get(i, 'dbBW') for i in range(d.P.n) if d.player_get(i, 'dXSB') == t0 + 1 and m.names[i][1])
            self.parent[t0] = next((k for k, _ in c.most_common() if 1 <= k <= 32), 0)
        self.templates = None; self.tcount = collections.Counter(); self.gm = None
        used = set()                                    # player ids (wBIz) are 16-bit keys shared by many tables; hand out unused ones below 57000 (>= 57000 is used by other tables)
        for tag, T in d.tabs.items():
            fm = {f[0]: f for f in T.fields}
            if 'wBIz' in fm:
                for i in range(getattr(T, 'rec_cnt', T.n)): used.add(d.get(T, fm, i, 'wBIz'))
        self.free_ids = iter([x for x in range(56999, 40000, -1) if x not in used])
    def team_name(self, t0):
        n = self.sy.tname.get(t0, '?'); return GAME_NAME.get(n, n)
    def occupants(self, t0):
        tm = self.tm; out = {}
        for r in tm.rows(t0):
            for i in range(0):  pass
        for i in range(self.d.P.n):
            if self.d.player_get(i, 'dXSB') != t0 + 1 or not self.m.names[i][1]: continue
            r = tm.row_of(i, t0)
            if r is not None: out[i] = r
        return out
    def plan(self):
        """-> {section: [ (player id or None, (name,pos,dob)) ]} with duplicates and NHL players removed"""
        seen = set(); out = collections.OrderedDict()
        for sec, plist in self.ahl.items():
            lst = []
            for n, pos, dob in plist:
                i = self.am.find(n, pos, dob)
                if i is not None and i in self.nhl: continue
                if i is not None:
                    if i in seen: continue
                    seen.add(i)
                lst.append((i, (n, pos, dob)))
            out[sec] = lst
        return out
    def pick_template(self, pos, target):
        m = self.m; d = self.d
        if self.templates is None:
            self.templates = collections.defaultdict(list)
            for i in range(d.P.n):
                t = d.player_get(i, 'dXSB')
                if 37 <= t <= 68 and m.names[i][1] and i not in self.nhl:
                    s = m.summary(i)
                    if s['kind'] == 'S' and self.tm.row_of(i, t - 1) is not None: self.templates[s['pos']].append((s['ovr'], i))
            for k in self.templates: self.templates[k].sort()
        poss = {'C': ['C'], 'LW': ['LW'], 'RW': ['RW'], 'W': ['LW', 'RW'], 'F': ['C', 'LW', 'RW'], 'LD': ['LD'], 'RD': ['RD'], 'D': ['LD', 'RD']}[pos.split('/')[0] if pos.split('/')[0] in ('C', 'LW', 'RW', 'W', 'F', 'LD', 'RD', 'D') else 'F']
        if '/' in pos and pos.split('/')[0] in ('LW/C',): poss = ['C', 'LW']
        self.tcount[pos] += 1; want = poss[self.tcount[pos] % len(poss)]
        pool = self.templates[want]
        best = sorted(pool, key=lambda x: (abs(x[0] - target), self.tcount[x[1]] if False else 0))
        near = [x for x in best if abs(x[0] - target) <= 1] or best[:5]
        pick = near[self.tcount[pos] % len(near)]; return pick[1]

def run(m, only=None, dry=False, log=print):
    A = Ahl(m); d = m.d; tm = A.tm; plan = A.plan(); stats = collections.Counter(); created = []; notes = []
    for t0 in range(36, 68):
        name = A.team_name(t0)
        if name not in plan or (only and name not in only): continue
        tm.t = t0; par = A.parent[t0]; real = plan[name]
        keep = {i for i, _ in real if i is not None}
        occ = A.occupants(t0)
        def victim(g, exclude=()):
            cands = [v for v in occ if v not in keep and v not in A.nhl and v not in exclude and (lineup.group(tm.pos(v)) == 'G') == (g == 'G')]
            if not cands: return None
            anyreal = A.realset
            return min(cands, key=lambda v: (v in anyreal, lineup.group(tm.pos(v)) != g, m.summary(v).get('ovr', 0)))
        for i, (n, pos, dob) in real:
            g = grp(pos)
            if i is not None and i in occ: d.player_put(i, 'dbBW', par); stats['already'] += 1; continue
            v = victim(g)
            if i is None and g == 'G':
                if v is None: notes.append(f'{name}: no goalie row free for {n}'); stats['norow'] += 1; continue
                first, last = split_name(n); age = 2026 - int(dob[:4]); ov = goalie_create.goalie_ovr_ahl(age); stats['new_goalie'] += 1; created.append((name, n, pos, age))
                vr = occ.pop(v)
                if dry: occ[-len(created)] = vr; continue
                if A.gm is None: A.gm = goalie_create.GoalieMaker(m, exclude=A.nhl)
                if not hasattr(d, '_next_oaz'): d._next_oaz = max(d.player_get(p, 'oazN') for p in range(d.P.n)) + 1
                np_, num = A.gm.create(tm, A.zrow, A.free_ids, v, vr, t0 + 1, first, last, dob, par, ov, 4 if ov >= 70 else 5, 'HIGH' if age <= 21 else None, {d.player_get(p, 'sVRt') for p in occ})
                occ[np_] = vr; keep.add(np_); stats['moved'] += 0; continue
            if v is None: notes.append(f'{name}: no free row for {n}'); stats['norow'] += 1; continue
            vr = occ.pop(v)
            if i is not None:
                tp = d.player_get(i, 'dXSB'); rp = tm.row_of(i, tp - 1) if tp >= 1 else None
                if dry: stats['move_swap' if rp is not None else 'move_remap'] += 1; occ[i] = vr; continue
                if rp is not None: lineup.swap_rows(tm, v, i)
                else: lineup.remap_in(tm, i, v, parent=par)
                if lineup.group(tm.pos(v)) != g and g != 'G': tm.p(vr, 'QgFs', DEFQ[g])
                d.player_put(i, 'dbBW', par); occ[i] = vr; stats['moved'] += 1
            else:
                stats['new'] += 1; first, last = split_name(n); age = 2026 - int(dob[:4]); created.append((name, n, pos, age))
                if dry: occ[-len(created)] = vr; continue
                tmpl = A.pick_template(pos, est_ovr(age)); d._next_w = next(A.free_ids)
                if not hasattr(d, '_next_oaz'): d._next_oaz = max(d.player_get(p, 'oazN') for p in range(d.P.n)) + 1
                used = {d.player_get(p, 'sVRt') for p in occ}; num = next(x for x in range(11, 99) if x not in used)
                newp = newplayers.add_skater(d, m.sk, tmpl, (0, first[:24], last[:24], num, 'D' if g == 'D' else 'F', dob), 0, num, log=lambda s: None)
                d.player_put(newp, 'dXSB', t0 + 1)
                y = int(dob[:4]); d.player_put(newp, 'qFnd', y - 1900); d.player_put(newp, 'oENT', y - 1881)
                d.player_put(newp, 'YKzW', 255); d.player_put(newp, 'tTfW', 0); d.player_put(newp, 'ccjU', 0); d.player_put(newp, 'vgWu', 0)
                d.player_put(newp, 'dbBW', par)
                w = d.player_get(newp, 'wBIz'); k = tm.g(vr, 'XSWT'); d.put(d.L, d.lf, A.zrow[k], 'ykFq', w)
                d.player_put(v, 'dXSB', 0); d.player_put(v, 'dbBW', 0); tm.p(vr, 'sVRt', num)
                if lineup.group(tm.pos(v)) != g: tm.p(vr, 'QgFs', DEFQ[g])
                m.names[newp] = (first, last); m.edited.add(newp); occ[newp] = vr; keep.add(newp); d._maps = None
    return stats, created, notes

if __name__ == '__main__':
    slot = sys.argv[1]; dry = '--dry' in sys.argv; only = None
    for a in sys.argv:
        if a.startswith('--teams='): only = a.split('=')[1].split(',')
    m = model.Model(slot)
    # all players that belong on some AHL roster (so that they are not used as "fillers" elsewhere)
    A0 = Ahl(m); Ahl.realset = {i for pl in A0.plan().values() for i, _ in pl if i is not None}
    stats, created, notes = run(m, only, dry)
    print(dict(stats)); print('new players:', len(created))
    for x in notes[:60]: print('  note', x)
    if not dry:
        import verify_crc
        print(m.save(slot))
