"""Jacob Fowler (MTL G): rated 85, Elite, HIGH potential, a few X-Factors (gold Post To Post; silver Show Stopper, Sponge).
Attributes shifted so they match an 85 overall (poise extra). Usage: python3 fix_fowler.py <slot>"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, 'gui'))
import model
slot = sys.argv[1]; m = model.Model(slot); d = m.d
i = [x for x in d.find('Fowler', 'Jacob') if m.summary(x)['pos'] == 'G'][0]
det = m.detail(i); attrs = {k: min(99, v + 8 + (4 if k == 'poise' else 0)) for k, v in det['attrs'].items()}
ch = m.edit(i, {'ovr': 85, 'attrs': attrs, 'role': 2, 'pot': 'HIGH', 'xf': {'gold': 202, 'silver': [222, 217]}})
print(ch); print(m.save(slot))
s = m.summary(i); print(s['ovr'], s['role_name'], s['pot'], m.detail(i)['xf'])
