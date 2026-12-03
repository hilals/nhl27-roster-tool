"""NHL 27 roster sync: pull live NHL rosters and move players to their real teams.

Usage:
  python sync.py --savedata <...\\_SaveData\\PPSA34063> --base RosterCustom3 --out RosterCustom9 [--cache rosters.json] [--dry-run]
The base roster must have been saved by the game itself (Roster > Save Roster in-game).
"""
import argparse, collections, json, os, shutil, sys, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nhlsave, nhlapi, newplayers, lines, ratings
from rostermod import DB

TRI_TEAM0 = {'ANA':0,'WPG':1,'BOS':2,'BUF':3,'CGY':4,'CAR':5,'CHI':6,'COL':7,'CBJ':8,'DAL':9,'DET':10,'EDM':11,
             'FLA':12,'LAK':13,'MIN':14,'MTL':15,'NSH':16,'NJD':17,'NYI':18,'NYR':19,'OTT':20,'PHI':21,'UTA':22,
             'PIT':23,'STL':24,'SJS':25,'TBL':26,'TOR':27,'VAN':28,'WSH':29,'VGK':30,'SEA':31}
TEAM_NAME = {v: k for k, v in TRI_TEAM0.items()}
G_COLUMNS = (17, 23, 27, 43)
CLS = {'C': 'F', 'L': 'F', 'R': 'F', 'D': 'D', 'G': 'G'}

def fixm(s):
    try: return s.encode('latin1').decode('utf8')
    except Exception: return s

def norm(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    return ''.join(ch for ch in s if ch.isalnum())

class Sync:
    def __init__(self, db: DB):
        self.d = db; E = db.E
        self.bits = [f[0] for f in E.fields if f[3] == 1]
        self.byname = collections.defaultdict(list)
        for i in range(db.P.n): self.byname[(norm(fixm(db.last(i))), norm(fixm(db.first(i))))].append(i)
        self.bylast = collections.defaultdict(list)
        for (l, f), lst in self.byname.items(): self.bylast[l].append((f, lst))
        self.tname = {}
        import re
        K = db.tabs['kOtt']
        for t in range(K.n):
            b = bytes(db.db[K.rec0 + t * K.rs:K.rec0 + (t + 1) * K.rs])
            m = re.findall(rb'[ -~]{3,}', b)
            self.tname[t] = (m[0].decode('latin1') + (' ' + m[2].decode('latin1') if False else '')) if m else str(t)

    # ---- eGlu helpers
    def team_label(self, t):
        return TEAM_NAME.get(t) or f"{self.tname.get(t, t)} (minors/other)" if t >= 0 else 'free agent'
    def eg(self, r, tag): return self.d.get(self.d.E, self.d.ef, r, tag)
    def ep(self, r, tag, v): self.d.put(self.d.E, self.d.ef, r, tag, v)
    def block(self, team0):
        return [r for r in range(self.d.E.n) if self.eg(r, 'dXSB') == team0 and self.eg(r, 'toWX') > 0]

    def match(self, api):
        """-> (matches {tri: [(dbidx, apirec)]}, unmatched [(tri, rec)], ambiguous [...])"""
        d = self.d; res = collections.defaultdict(list); un = []; amb = []
        for tri, plist in api.items():
            for rec in plist:
                pid, fn, ln, num, pos, dob = rec
                c = self.byname.get((norm(ln), norm(fn)), [])
                if len(c) > 1:
                    t0 = TRI_TEAM0[tri] + 1
                    same = [i for i in c if d.player_get(i, 'dXSB') == t0]
                    c = same if len(same) == 1 else ([i for i in c if d.player_get(i, 'dXSB') <= 32] if len(c) > 1 else c)
                if not c:   # fallback: same surname, first name starts the same way (J.J. vs JJ, Alex vs Alexander)
                    f = norm(fn)
                    c = [i for i in range(d.P.n) if False]
                    cand = [i for k, lst in self.bylast.get(norm(ln), []) for i in lst if k and (k.startswith(f[:3]) or f.startswith(k[:3]) or k[:1] == f[:1])]
                    if len(cand) == 1: c = cand
                if len(c) == 1: res[tri].append((c[0], rec))
                elif not c: un.append((tri, rec))
                else: amb.append((tri, rec, c))
        return res, un, amb

    def build_classes(self, info):
        """Learn which line-slot columns belong to forwards / defence / goalies from matched players."""
        votes = collections.defaultdict(collections.Counter)
        for i, x in info.items():
            if x['cur'] != x['target'] or x['cur'] > 31 or x['row'] is None: continue
            for j, b in enumerate(self.bits):
                if j != 66 and self.eg(x['row'], b): votes[j][CLS[x['rec'][4]]] += 1
        for j in G_COLUMNS: votes[j]['G'] += 1000       # goalie slots seen in every roster examined
        self.colcls = {j: v.most_common(1)[0][0] for j, v in votes.items()}
    def row_class(self, r):
        """F / D / G for a roster row, or 'DG' (defence or goalie, unknown) / None when it cannot be told."""
        q = self.eg(r, 'QgFs')
        if 5 <= q <= 9: return 'F'
        votes = collections.Counter(self.colcls[j] for j, b in enumerate(self.bits) if j in self.colcls and self.eg(r, b))
        if votes:
            c = votes.most_common(1)[0][0]
            return c if c != 'F' else ('D' if q in (1, 2, 3, 4) else 'F')
        if not q: return None
        if q in (1, 2, 3, 4): return 'DG' if not any(self.eg(r, b) for b in self.bits) and q == 1 else 'D'
        return None

    def plan(self, api):
        """Work out occupant swaps. A mover takes over a roster row (with its lines) in the target team
        by swapping places with a leaver or with a player who is no longer on any NHL roster."""
        d = self.d
        matches, unmatched, ambiguous = self.match(api)
        info = {}
        for tri, lst in matches.items():
            for i, rec in lst:
                cur = d.player_get(i, 'dXSB') - 1
                rows = [r for r in d.roster_row(i, cur) if self.eg(r, 'toWX') > 0] if cur >= 0 else []
                info[i] = dict(rec=rec, tri=tri, target=TRI_TEAM0[tri], cur=cur, row=rows[0] if len(rows) == 1 else None)
        self.build_classes(info)
        w2k, _ = d.maps(); k2w = {k: w for w, ks in w2k.items() for k in ks}
        w2p = {}
        for i in range(d.P.n): w2p.setdefault(d.player_get(i, 'wBIz'), i)
        occ = {}
        for r in range(d.E.n):
            if self.eg(r, 'toWX') > 0: occ[r] = w2p.get(k2w.get(self.eg(r, 'XSWT')))
        row_of = {i: x['row'] for i, x in info.items() if x['row'] is not None}
        swaps = []; unplaced = []
        movers = [i for i, x in info.items() if x['target'] != x['cur']]
        def cls_of_row(r):
            p = occ.get(r)
            return CLS[info[p]['rec'][4]] if p in info else self.row_class(r)
        def flagcount(r): return sum(self.eg(r, b) for j, b in enumerate(self.bits) if j != 66)
        def cost(i, r):
            x = info[i]; want = CLS[x['rec'][4]]; p = occ[r]; have = cls_of_row(r)
            c = 0 if have == want else (1.5 if have in (None, 'DG') and want != 'F' or have is None else 6)
            if have == 'DG' and want == 'F': c = 6
            return c + (0 if p in info else 0.5) - min(flagcount(r), 10) * 0.05
        import ea300
        eaz = ea300.load()
        def prio(i):
            rec = info[i]['rec']; e = eaz.get(ea300.norm(rec[1] + rec[2]))
            return e['ovr'] if e else 60
        remaps = []
        rows_by_team = collections.defaultdict(list)
        for r in occ: rows_by_team[self.eg(r, 'dXSB')].append(r)
        by_target = collections.defaultdict(list)
        for i in movers: by_target[info[i]['target']].append(i)
        for t, plist in by_target.items():
            for i in sorted(plist, key=lambda j: -prio(j)):          # best players get the first pick of the slots
                has_row = i in row_of
                best = None
                for r in rows_by_team[t]:
                    if has_row and r == row_of[i]: continue
                    p = occ[r]
                    if p in info and info[p]['target'] == t: continue          # belongs here already
                    if not has_row and p in info: continue                     # a rowless mover may only replace a true leaver
                    c = cost(i, r)
                    if best is None or c < best[0]: best = (c, r)
                if best is None or best[0] >= 5:   # nothing of the right kind left on that team
                    unplaced.append((i, info[i])); continue
                c, r2 = best; v = occ[r2]
                if has_row:
                    r1 = row_of[i]
                    swaps.append((r1, r2, i, v))
                    occ[r1], occ[r2] = v, i; row_of[i] = r2
                    if v is not None and v in row_of: row_of[v] = r1
                else:
                    remaps.append((r2, i, v)); occ[r2] = i; row_of[i] = r2
        bad = {i for i, _ in unplaced}
        return dict(info=info, swaps=swaps, remaps=remaps, unplaced=unplaced, unmatched=unmatched, ambiguous=ambiguous,
                    moved=[i for i in movers if i not in bad], occ=occ)

    def apply(self, plan, set_numbers=True):
        d = self.d; info = plan['info']
        for r1, r2, i, v in plan['swaps']:
            k1, k2 = self.eg(r1, 'XSWT'), self.eg(r2, 'XSWT')
            t1, t2 = self.eg(r1, 'dXSB'), self.eg(r2, 'dXSB')
            self.ep(r1, 'XSWT', k2); self.ep(r2, 'XSWT', k1)
            for b in ('QgFs',):   # role/slot class belongs to the row, keep
                pass
            if v is not None:
                d.player_put(v, 'dXSB', t1 + 1)
                if t1 < 32: d.player_put(v, 'dbBW', t1 + 1)
                self.ep(r1, 'sVRt', d.player_get(v, 'sVRt'))
            d.player_put(i, 'dXSB', t2 + 1); d.player_put(i, 'dbBW', t2 + 1)
            self.ep(r2, 'sVRt', d.player_get(i, 'sVRt'))
        L = d.L
        zrow = {}
        for zi in range(L.rec_cnt): zrow.setdefault(d.get(L, d.lf, zi, 'vfEq'), zi)
        for r2, i, v in plan.get('remaps', []):
            t = self.eg(r2, 'dXSB'); k = self.eg(r2, 'XSWT')
            d.put(L, d.lf, zrow[k], 'ykFq', d.player_get(i, 'wBIz'))     # this roster record now belongs to the mover
            d.player_put(i, 'dXSB', t + 1); d.player_put(i, 'dbBW', t + 1)
            if v is not None: d.player_put(v, 'dXSB', 0); d.player_put(v, 'dbBW', 0)
            self.ep(r2, 'sVRt', d.player_get(i, 'sVRt'))
        d._maps = None
        if set_numbers:
            for i, x in info.items():
                n = x['rec'][3]
                if not (1 <= n <= 98): continue
                d.player_put(i, 'sVRt', n)
                for r in d.roster_row(i, d.player_get(i, 'dXSB') - 1): self.ep(r, 'sVRt', n)

def report(sy, plan, out=sys.stdout):
    d = sy.d; info = plan['info']
    moved = [(i, info[i]) for i in plan['moved']]
    print(f"Matched {len(info)} NHL players to roster records; {len(moved)} will change teams.", file=out)
    for i, x in sorted(moved, key=lambda m: m[1]['target']):
        print(f"  MOVE  {d.first(i)} {d.last(i)} ({x['rec'][4]})  {sy.team_label(x['cur'])} -> {x['tri']}", file=out)
    if plan['unplaced']:
        print(f"{len(plan['unplaced'])} player(s) moved but could not be placed (no roster slot available):", file=out)
        for i, x in plan['unplaced']: print(f"  SKIP  {d.first(i)} {d.last(i)} -> {x['tri']} (currently {sy.team_label(x['cur'])})", file=out)
    print(f"{len(plan['unmatched'])} NHL players not found in the game database (rookies/new signings), e.g.:", file=out)
    for tri, rec in plan['unmatched'][:15]: print(f"  NEW   {rec[1]} {rec[2]} ({tri})", file=out)
    if plan['ambiguous']: print(f"{len(plan['ambiguous'])} ambiguous name matches skipped.", file=out)

def backup_dir(savedata):
    # .../<game>/user/home/<id>/savedata/<TITLEID>  ->  <game>/RosterBackups   (never inside savedata: the game would see it)
    p = os.path.abspath(savedata)
    parts = p.replace('\\', '/').split('/')
    if 'savedata' in parts:
        k = parts.index('savedata')
        root = '/'.join(parts[:max(0, k - 3)]) if k >= 3 else os.path.dirname(p)
        if os.name == 'nt' and root: root = root
        return os.path.join(root or os.path.dirname(p), 'RosterBackups')
    return os.path.join(os.path.dirname(p), 'RosterBackups')

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--savedata', required=True, help='folder containing the RosterCustomN slot folders')
    ap.add_argument('--base', required=True, help='slot to read, e.g. RosterCustom3 (must be game-saved)')
    ap.add_argument('--out', help='slot to write, e.g. RosterCustom9 (same name length as base)')
    ap.add_argument('--cache', help='roster JSON/text instead of calling the NHL API')
    ap.add_argument('--save-cache', help='write fetched rosters to this JSON file')
    ap.add_argument('--no-numbers', action='store_true', help='do not update jersey numbers')
    ap.add_argument('--no-ratings', action='store_true', help='do not refresh ratings to the current EA overall')
    ap.add_argument('--no-lines', action='store_true', help='keep line slots as they are')
    ap.add_argument('--no-create', action='store_true', help='do not create players missing from the game')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--partial', action='store_true', help='allow fewer than 32 teams (testing)')
    a = ap.parse_args()
    api = nhlapi.load_cache(a.cache) if a.cache else nhlapi.fetch_all(lambda t, n: print(f'  fetched {t}: {n}'))
    if a.save_cache: json.dump(api, open(a.save_cache, 'w'), ensure_ascii=False)
    r = nhlsave.Roster(os.path.join(a.savedata, a.base)); d = DB(r.db); sy = Sync(d)
    if len(api) < 32 and not a.partial:
        sys.exit(f'Only {len(api)}/32 teams in the roster data; pass --partial to run anyway.')
    plan = sy.plan(api); report(sy, plan)
    if a.dry_run or not a.out: print('(dry run - nothing written)'); return
    sy.apply(plan, not a.no_numbers)
    import ea300
    ea_full = ea300.load(); ea300.setup_rank(ea_full, api); ea = ea300.ovr_map(ea_full)
    import newplayers as _np; _np.EA_FULL.update(ea_full)
    if not a.no_ratings:
        print('Updating ratings:')
        ratings.update_ratings(sy, plan, ea)
    if not a.no_create:
        print('Creating players missing from the game database:')
        newplayers.create_players_v2(sy, plan, api, ea)
    if not a.no_lines:
        lines.autolines(sy, plan, teams=sorted({TRI_TEAM0[t] for t in api}))
    out = os.path.join(a.savedata, a.out)
    if os.path.exists(out):
        bk = backup_dir(a.savedata); os.makedirs(bk, exist_ok=True)
        shutil.copytree(out, os.path.join(bk, a.out + '.bak'), dirs_exist_ok=True)
    r.save(out, title=None)
    print('Saved', out)
if __name__ == '__main__': main()
