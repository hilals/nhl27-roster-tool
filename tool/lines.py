"""Put the best players on the best line slots of every team.

Each roster row carries a bundle of one-bit 'slot' flags (which forward line / D pair / power-play / penalty-kill unit
the player is on). Bundles are re-dealt within a team so stronger skaters get the more important slots.
"""
import collections
from newplayers import Skaters

def autolines(sy, plan, log=print, teams=None):
    d = sy.d; info = plan['info']; occ = plan['occ']; sk = Skaters(sy)
    bits = [b for j, b in enumerate(sy.bits) if j != 66]
    on = sy.bits[66]
    # --- how important is each slot column? mean score of the players holding it league-wide
    score = {}
    pos = {}
    for r, p in occ.items():
        if p is None: continue
        s = sk.score(p)
        if s is not None: score[r] = s
    col_scores = collections.defaultdict(list); col_c = collections.defaultdict(lambda: [0, 0])
    w2p = {}
    for r, p in occ.items():
        if p in info and r in score and sy.eg(r, 'dXSB') < 32:
            ps = info[p]['rec'][4]
            for b in bits:
                if sy.eg(r, b):
                    col_scores[b].append(score[r])
                    if ps in ('C', 'L', 'R'):
                        col_c[b][0 if ps == 'C' else 1] += 1
    imp = {b: sum(v) / len(v) for b, v in col_scores.items() if v}
    cfrac = {b: c[0] / max(1, c[0] + c[1]) for b, c in col_c.items()}
    changed = 0
    for t in (teams if teams is not None else range(32)):
        rows = [r for r in sy.block(t) if occ.get(r) is not None and r in score]
        for cls in ('F', 'D'):
            rs = []
            for r in rows:
                p = occ[r]
                if p in info and info[p]['target'] == t: c = 'D' if info[p]['rec'][4] == 'D' else ('G' if info[p]['rec'][4] == 'G' else 'F')
                else: c = sy.row_class(r)
                if c == cls or (cls == 'D' and c == 'DG'): rs.append(r)
            bundles = []; dres = {}
            for r in rs:
                fl = [b for b in bits if sy.eg(r, b)]
                if fl: bundles.append((r, fl)); dres[tuple(fl)] = sy.eg(r, on)
            if not bundles: continue
            def bimp(fl): return sum(imp.get(b, 0) for b in fl) / len(fl)
            def bc(fl): return sum(cfrac.get(b, 0.33) for b in fl) / len(fl)
            created = plan.get('created', set())
            def listed(r): p = occ[r]; return (p in info and info[p]['target'] == t) or p in created
            players = sorted(rs, key=lambda r: (not listed(r), -score[r]))
            order = sorted(bundles, key=lambda x: -bimp(x[1]))
            left = list(players); assign = {}
            for r0, fl in order:
                if cls == 'F':
                    wantc = bc(fl) >= 0.5
                    # row 0 is a real row index: `next(...) or left[0]` would treat a
                    # match on row 0 as no match and deal the bundle to left[0] (issue #17)
                    pick = next((r for r in left if (info.get(occ[r], {}).get('rec', [0, 0, 0, 0, ''])[4] == 'C') == wantc), None)
                    if pick is None: pick = left[0]
                else: pick = left[0]
                left.remove(pick); assign[pick] = fl
            snap = {r: [sy.eg(r, b) for b in bits] for r in rs}
            for r in rs:
                new = assign.get(r, [])
                dwant = dres.get(tuple(new), 1) if new else 0
                old = [b for b in bits if sy.eg(r, b)]
                if set(new) != set(old):
                    for b in bits: sy.ep(r, b, 1 if b in new else 0)
                    changed += 1
                # dressed flag: exactly the skaters holding a line slot are dressed (keeps 18 skaters + 2 goalies)
                if dwant != sy.eg(r, on): sy.ep(r, on, dwant)
    log(f'  Line slots re-dealt on {changed} roster rows.')
