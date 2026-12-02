"""After fix_dups: originals that took a clone's AHL spot get the clone's (age-based AHL) overall if that is higher. Usage: python3 bump_dups.py <slot>"""
import sys, os, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui')); sys.path.insert(0, os.path.join(HERE, '..', 'data'))
import model
from dfo_match import norm
slot = sys.argv[1]; m = model.Model(slot); d = m.d
by = collections.defaultdict(list)
for i in range(d.P.n):
    f, l = m.names[i]
    if l and d.player_get(i, 'qFnd') + 1900 >= 2000 and m.rows(i)[0] == 'S': by[norm(f + l)].append(i)
n = 0
for k, v in by.items():
    if len(v) != 2: continue
    a, b = sorted(v)
    if 37 <= d.player_get(a, 'dXSB') <= 68 and d.player_get(b, 'dXSB') == 0 and d.player_get(b, 'wBIz') > d.player_get(a, 'wBIz') and abs(d.player_get(a, 'qFnd') - d.player_get(b, 'qFnd')) <= 1:
        sa, sb = m.summary(a), m.summary(b)
        if sb['ovr'] > sa['ovr']:
            det = m.detail(a); m.edit(a, {'ovr': sb['ovr'], 'attrs': {kk: max(1, min(99, vv + sb['ovr'] - sa['ovr'])) for kk, vv in det['attrs'].items()}})
            print(m.names[a], sa['ovr'], '->', sb['ovr']); n += 1
print(n, m.save(slot) if n else '')
