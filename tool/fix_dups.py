"""Remove duplicate copies my AHL/prospect runs created of players who already existed in the game (the AHL list had some forwards as 'D').
The ORIGINAL player takes the copy's AHL roster row (team, parent); the copy is released (free agent); the original's old junior/Euro row key is handed to a
released filler of the same position group so no row is orphaned.  Usage: python3 fix_dups.py <slot> [--dry]"""
import sys, os, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui')); sys.path.insert(0, os.path.join(HERE, '..', 'data'))
import model, sync, lineup
from dfo_match import norm
slot = sys.argv[1]; dry = '--dry' in sys.argv
m = model.Model(slot); d = m.d; sy = sync.Sync(d); tm = lineup.Team(m, 'ANA'); L = d.L
zrow = {}
for zi in range(L.rec_cnt): zrow.setdefault(d.get(L, d.lf, zi, 'vfEq'), zi)
keyed = {d.get(L, d.lf, zi, 'ykFq') for zi in range(L.rec_cnt)}
DEFQ = {'F': 9, 'D': 4}
by = collections.defaultdict(list)
for i in range(d.P.n):
    f, l = m.names[i]
    if l and d.player_get(i, 'qFnd') + 1900 >= 2000 and m.rows(i)[0] == 'S': by[norm(f + l)].append(i)
def pool(g, near):
    out = [i for i in range(d.P.n) if m.names[i][1] and d.player_get(i, 'dXSB') == 0 and m.rows(i)[0] == 'S' and d.player_get(i, 'wBIz') not in keyed
           and lineup.group(m.summary(i)['pos']) == g and d.player_get(i, 'qFnd') + 1900 >= 1996]
    return sorted(out, key=lambda i: abs(m.summary(i)['ovr'] - near))
PAIRS = []; RELEASE = []
for a_ in sys.argv:
    if a_.startswith('--pairs='): PAIRS += [tuple(int(x) for x in p.split(':')) for p in a_[8:].split(',')]
    if a_.startswith('--release='): RELEASE += [int(x) for x in a_[10:].split(',')]
done = 0; skipped = []
work = [(k, v) for k, v in by.items() if len(v) == 2] if not (PAIRS or RELEASE) else [('pair%d' % n_, list(p)) for n_, p in enumerate(PAIRS)]
for c_ in RELEASE:      # just release a wrong clone; a released filler of the same group takes his row
    tc = d.player_get(c_, 'dXSB'); tmc = tc - 1; tm.t = tmc; rc = tm.row_of(c_, tmc); gc = lineup.group(m.summary(c_)['pos']); X = pool(gc, m.summary(c_)['ovr'])
    print('release', m.names[c_], sy.tname.get(tmc), '; filler', m.names[X[0]])
    if not dry:
        x = X[0]; kc = d.get(d.E, d.ef, rc, 'XSWT'); wx = d.player_get(x, 'wBIz')
        d.put(L, d.lf, zrow[kc], 'ykFq', wx); keyed.add(wx)
        d.player_put(x, 'dXSB', tc); d.player_put(x, 'dbBW', d.player_get(c_, 'dbBW')); d.player_put(c_, 'dXSB', 0); d.player_put(c_, 'dbBW', 0)
        tm.p(rc, 'sVRt', d.player_get(x, 'sVRt')); d._maps = None; m.edited.add(x); done += 1
for k, v in work:
    a, b = (v[0], v[1]) if PAIRS else sorted(v)
    if not PAIRS and abs(d.player_get(a, 'qFnd') - d.player_get(b, 'qFnd')) > 1: continue
    ta, tb = d.player_get(a, 'dXSB'), d.player_get(b, 'dXSB')
    orig, clone = a, b
    if not (1 <= tb <= 68 or 97 <= tb <= 256) or tb == 0: skipped.append((k, 'clone not placed')); continue
    if 1 <= ta <= 68: skipped.append((k, 'original already pro')); continue
    if ta == 0: skipped.append((k, 'original is a free agent')); continue
    go = lineup.group(m.summary(orig)['pos']); gc = lineup.group(m.summary(clone)['pos'])
    tmc = tb - 1; tmo = ta - 1
    tm.t = tmc; rc = tm.row_of(clone, tmc)
    tm.t = tmo; ro = tm.row_of(orig, tmo)
    if rc is None or ro is None: skipped.append((k, 'missing row')); continue
    X = pool(go, m.summary(orig)['ovr'])
    if not X: skipped.append((k, 'no filler available')); continue
    x = X[0]
    if not (37 <= tb <= 68):      # clone sits on a junior/Euro team: just release him; a released filler takes his row
        print(f'{m.names[orig][0]} {m.names[orig][1]}: clone on {sy.tname.get(tb - 1)} released, filler {m.names[x][0]} {m.names[x][1]} takes his row')
        if not dry:
            kc = d.get(d.E, d.ef, rc, 'XSWT'); wx = d.player_get(x, 'wwBIz' if False else 'wBIz'); wc = d.player_get(clone, 'wBIz')
            d.put(L, d.lf, zrow[kc], 'ykFq', wx); keyed.add(wx); keyed.discard(wc)
            d.player_put(x, 'dXSB', tb); d.player_put(x, 'dbBW', 0); d.player_put(clone, 'dXSB', 0); d.player_put(clone, 'dbBW', 0)
            tm.t = tmc; tm.p(rc, 'sVRt', d.player_get(x, 'sVRt'))
            if lineup.group(m.summary(x)['pos']) != gc: tm.p(rc, 'QgFs', DEFQ[lineup.group(m.summary(x)['pos'])])
            d._maps = None; m.edited.add(x); done += 1
        continue
    print(f'{m.names[orig][0]} {m.names[orig][1]}: original {sy.tname.get(ta - 1)} ({m.summary(orig)["pos"]}) -> {sy.tname.get(tb - 1)} (was clone {m.summary(clone)["pos"]}); filler {m.names[x][0]} {m.names[x][1]} back to {sy.tname.get(ta - 1)}')
    if dry: continue
    Kc = zrow[tm.g(rc, 'XSWT')] if False else None
    kc = d.get(d.E, d.ef, rc, 'XSWT'); ko = d.get(d.E, d.ef, ro, 'XSWT')
    par = d.player_get(clone, 'dbBW'); num = d.player_get(orig, 'sVRt')
    wo, wc, wx = d.player_get(orig, 'wBIz'), d.player_get(clone, 'wBIz'), d.player_get(x, 'wBIz')
    d.put(L, d.lf, zrow[kc], 'ykFq', wo)           # original takes the clone's roster row
    d.put(L, d.lf, zrow[ko], 'ykFq', wx)           # filler takes the original's old row
    keyed.add(wx); keyed.discard(wc)
    d.player_put(orig, 'dXSB', tb); d.player_put(orig, 'dbBW', par)
    d.player_put(x, 'dXSB', ta); d.player_put(x, 'dbBW', 0)
    d.player_put(clone, 'dXSB', 0); d.player_put(clone, 'dbBW', 0)
    tm.t = tmc; tm.p(rc, 'sVRt', num)
    if gc != go: tm.p(rc, 'QgFs', DEFQ[go])
    tm.t = tmo; tm.p(ro, 'sVRt', d.player_get(x, 'sVRt'))
    if lineup.group(m.summary(x)['pos']) != go: pass
    d._maps = None; m.edited.add(orig); m.edited.add(x); done += 1
print('fixed', done, 'skipped', skipped)
if not dry and done: print(m.save(slot))
