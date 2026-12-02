"""List game NHL-team players who are not on that team's real roster (data/api32.txt) and real players missing from rows. Usage: audit_real.py <slot>"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui'))
import model, nhlapi, lineup
from dfo_match import Matcher, norm
m = model.Model(sys.argv[1]); mt = Matcher(m); d = m.d
api = nhlapi.load_cache(os.path.join(HERE, '..', 'data', 'api32.txt'))
if not api:
    print('No NHL roster data found in data/api32.txt. Run the GUI Tools check or nhlapi.py first.')
    sys.exit(0)
where = {}
for tri, pl in api.items():
    for rec in pl: where[norm(rec[1] + rec[2])] = tri
tot = 0
for tri in api:
    tm = lineup.Team(m, tri); blocks, occ, norow, on, slots = m._roster_index()
    rows = blocks[tm.t]; occs = [(occ.get(r) or [None])[0] for r in rows]
    real = set()
    for rec in api[tri]:
        i = mt.find(rec[1] + ' ' + rec[2], 'G' if rec[4] == 'G' else ('D' if rec[4] == 'D' else 'F'), tri)
        if i is not None: real.add(i)
    extra = [p for p in occs if p is not None and p not in real]
    empty = sum(1 for p in occs if p is None)
    out = ['%s %s %s now:%s' % (tm.name(p), m.summary(p)['pos'], m.summary(p).get('ovr'), where.get(norm(''.join(m.names[p])), '?')) for p in extra]
    tot += len(extra)
    print(tri, len(rows), 'rows,', empty, 'empty;', 'not on real roster:', out)
print('total non-real holders', tot)
