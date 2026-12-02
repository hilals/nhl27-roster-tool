"""Create real NHL-roster players that do not exist in the game, on their NHL club's AHL affiliate (parent = NHL club). Usage: create_missing.py <slot> [--dry]"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui')); sys.path.insert(0, os.path.join(HERE, '..', 'data'))
import model, sync, lineup, newplayers, goalie_create, nhlapi
from ahl_apply import Ahl, DEFQ
# tri, first, last, pos, dob, number, ovr, role, pot, (draft year, overall, round, drafting tri)
NEW = [('MIN', 'Danila', 'Yurov', 'RW', '2003-12-22', 22, 80, 3, 'HIGH', (2022, 24, 1, 'MIN')),
       ('PIT', 'Sergei', 'Murashov', 'G', '2004-04-01', 1, 72, 4, 'MED', (2022, 118, 4, 'PIT'))]
slot = sys.argv[1]; dry = '--dry' in sys.argv
m = model.Model(slot); d = m.d; A = Ahl(m); Ahl.realset = {i for pl in A.plan().values() for i, _ in pl if i is not None}
tm = A.tm; mt = A.mt
api = nhlapi.load_cache(os.path.join(HERE, '..', 'data', 'api32.txt'))
apiids = set()
for tri, pl in api.items():
    for rec in pl:
        i = mt.find(rec[1] + ' ' + rec[2], 'G' if rec[4] == 'G' else ('D' if rec[4] == 'D' else 'F'), tri)
        if i is not None: apiids.add(i)
protected = set(A.nhl) | set(Ahl.realset) | apiids
aff = {}
for t0, p in A.parent.items(): aff.setdefault(p, t0)
def grp(i): return lineup.group(tm.pos(i))
for tri, first, last, pos, dob, num0, ovr, role, pot, dr in NEW:
    if any(m.names[i] == (first, last) for i in range(d.P.n)): print('already exists', first, last); continue
    par = sync.TRI_TEAM0[tri] + 1; t0 = aff[par]; tm.t = t0; g = 'G' if pos == 'G' else ('D' if 'D' in pos else 'F')
    occ = A.occupants(t0)
    cands = [v for v in occ if v not in protected and grp(v) == g] or [v for v in occ if v not in apiids and v not in A.nhl and grp(v) == g]
    v = min(cands, key=lambda v: (d.player_get(v, 'dbBW') != 0, m.summary(v).get('ovr', 0)))
    print(f'create {first} {last} {pos} {ovr} on {A.sy.tname.get(t0)}; displaces {m.names[v][0]} {m.names[v][1]}')
    if dry: continue
    vr = occ[v]; used = {d.player_get(p, 'sVRt') for p in occ}; num = num0 if num0 not in used else next(x for x in range(40, 99) if x not in used)
    drt = (dr[0], dr[1], dr[2], sync.TRI_TEAM0[dr[3]] + 1)
    if not hasattr(d, '_next_oaz'): d._next_oaz = max(d.player_get(p, 'oazN') for p in range(d.P.n)) + 1
    if g == 'G':
        gmk = goalie_create.GoalieMaker(m, exclude=A.nhl)
        newp, num = gmk.create(tm, A.zrow, A.free_ids, v, vr, t0 + 1, first, last, dob, par, ovr, role, pot, used, drt)
    else:
        tmpl = A.pick_template(pos, ovr); d._next_w = next(A.free_ids)
        newp = newplayers.add_skater(d, m.sk, tmpl, (0, first, last, num, 'D' if g == 'D' else 'F', dob), 0, num, log=lambda s: None)
        d.player_put(newp, 'dXSB', t0 + 1)
        y = int(dob[:4]); d.player_put(newp, 'qFnd', y - 1900); d.player_put(newp, 'oENT', y - 1881)
        d.player_put(newp, 'YKzW', dr[0] - 1900); d.player_put(newp, 'tTfW', dr[1]); d.player_put(newp, 'ccjU', dr[2]); d.player_put(newp, 'vgWu', drt[3]); d.player_put(newp, 'dbBW', par)
        w = d.player_get(newp, 'wBIz'); k = tm.g(vr, 'XSWT'); d.put(d.L, d.lf, A.zrow[k], 'ykFq', w)
        d.player_put(v, 'dXSB', 0); d.player_put(v, 'dbBW', 0); tm.p(vr, 'sVRt', num)
        if lineup.group(tm.pos(v)) != g: tm.p(vr, 'QgFs', DEFQ[g])
        m.names[newp] = (first, last); m.edited.add(newp); d._maps = None
        det = m.detail(newp); dl = ovr - m.summary(newp)['ovr']
        m.edit(newp, {'ovr': ovr, 'attrs': {kk: max(1, min(99, vv + dl)) for kk, vv in det['attrs'].items()}, 'role': role, 'pot': pot})
    m.names[newp] = (first, last); m.edited.add(newp); protected.add(newp)
if not dry:
    print('consistency', lineup.consistency(m)); print(m.save(slot))
