"""Set exact overalls (attributes shift with it). Usage: python3 set_ovr.py <slot> "Name=ovr" ..."""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui'))
import model
slot = sys.argv[1]; want = dict(a.rsplit('=', 1) for a in sys.argv[2:]); m = model.Model(slot); d = m.d
for i in range(d.P.n):
    f, l = m.names[i]; n = f'{f} {l}'
    if n in want:
        s = m.summary(i); tgt = int(want[n]); det = m.detail(i)
        m.edit(i, {'ovr': tgt, 'attrs': {k: max(1, min(99, v + tgt - s['ovr'])) for k, v in det['attrs'].items()}})
        print(n, s['ovr'], '->', tgt)
print(m.save(slot))
