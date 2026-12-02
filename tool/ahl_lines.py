"""Lines for the 32 AHL teams: best 12 F (4 C / 4 LW / 4 RW), 6 D (3 LD / 3 RD), 2 G of each AHL roster dressed, the rest spares.
Usage: python3 ahl_lines.py <slot> [--dry]"""
import sys, os, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui'))
import model, lineup, ahl_apply

def pick(m, A, t0):
    occ = A.occupants(t0); ov = lambda p: m.summary(p).get('ovr', 0)
    bypos = collections.defaultdict(list)
    for p in occ: bypos[m.summary(p)['pos']].append(p)
    for k in bypos: bypos[k].sort(key=lambda p: -ov(p))
    used = set()
    def take(pos, n, fallback):
        out = []
        for p in bypos[pos]:
            if len(out) < n and p not in used: out.append(p); used.add(p)
        for fb in fallback:
            for p in bypos[fb]:
                if len(out) < n and p not in used: out.append(p); used.add(p)
        return out
    G = take('G', 2, [])
    LD = take('LD', 3, ['RD']); RD = take('RD', 3, ['LD'])
    C = take('C', 4, ['LW', 'RW']); LW = take('LW', 4, ['RW', 'C']); RW = take('RW', 4, ['LW', 'C'])
    if len(G) < 2 or len(LD) + len(RD) < 6 or len(C) + len(LW) + len(RW) < 12: return None
    F = []
    for k in range(4): F += [LW[k], C[k], RW[k]]
    D = []
    for k in range(3): D += [LD[k], RD[k]]
    return F, D, G

if __name__ == '__main__':
    slot = sys.argv[1]; dry = '--dry' in sys.argv; m = model.Model(slot); A = ahl_apply.Ahl(m); bad = []; n = 0
    for t0 in range(36, 68):
        sel = pick(m, A, t0)
        if sel is None: bad.append(A.team_name(t0)); continue
        if dry: continue
        try: lineup.set_lineup(m, t0, sel[0], sel[1], sel[2], log=lambda s: None); n += 1
        except Exception as e: bad.append(f'{A.team_name(t0)}: {e}')
        p = lineup.check_team(m, t0)
        if p: bad.append(f'{A.team_name(t0)} check: {p[:2]}')
    print('lines set for', n, 'AHL teams; problems:', bad)
    if not dry: print(m.save(slot))
