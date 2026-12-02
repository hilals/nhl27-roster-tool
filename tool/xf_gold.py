"""Top prospects (xf_prospects list, age<=22, ovr>=MIN) get one gold X-Factor: their first (signature) ability moves from silver to gold.
Usage: python3 xf_gold.py <slot> [--dry] [--min=78]"""
import sys, os, re
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui')); sys.path.insert(0, os.path.join(HERE, '..', 'data'))
import model, eaattr
from dfo_match import norm
XF = eval(re.search(r'XF = (\{.*?\n\})', open(os.path.join(HERE, 'xf_prospects.py'), encoding='utf8').read(), re.S).group(1))
slot = sys.argv[1]; dry = '--dry' in sys.argv; MIN = next((int(a[6:]) for a in sys.argv if a.startswith('--min=')), 78)
m = model.Model(slot); d = m.d; want = {norm(k): k for k in XF}; n = 0
for i in range(d.P.n):
    f, l = m.names[i]
    if not l or norm(f + l) not in want or m.rows(i)[0] != 'S' or d.player_get(i, 'dXSB') <= 0: continue
    s = m.summary(i)
    if s['age'] > 22 or (s['ovr'] < MIN and f + ' ' + l not in ('Alexander Zharovsky',)): continue
    xf = m.detail(i)['xf']
    if xf['gold']: continue
    sil = list(xf['silver'])
    if not sil: continue
    g = sil.pop(0); n += 1
    print(f"{f} {l:20} {s['ovr']} gold {eaattr.XF_CODES[g]}; silver {[eaattr.XF_CODES[c] for c in sil]}")
    if not dry: m.edit(i, {'xf': {'gold': g, 'silver': sil}})
print(n, 'players')
if not dry and n: print(m.save(slot))
