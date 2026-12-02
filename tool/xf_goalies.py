"""X-Factors for top goalie prospects (age<=23, no abilities yet). Usage: python3 xf_goalies.py <slot> [--dry]"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui')); sys.path.insert(0, os.path.join(HERE, '..', 'data'))
import model, eaattr
from dfo_match import norm
XF = {   # silver goalie abilities from scouting profiles
 'Carter George': ['Show Stopper', 'Whirlwind'], 'Michael Hrabal': ['Sponge', 'X-Ray'], 'Jack Ivankovic': ['Whirlwind', 'Contortionist'],
 'Joshua Ravensbergen': ['X-Ray', 'Post To Post'], 'Trey Augustine': ['Show Stopper', 'Instincts'], 'Love Harenstam': ['Instincts'],
 'Jesper Vikman': ['Whirlwind'], 'Mikhail Yegorov': ['Instincts'], 'Yegor Yegorov': ['Instincts'], 'Dylan Silverstein': ['Show Stopper'],
 'Scott Ratzlaff': ['Sponge'], 'Kaidan Mbereko': ['Instincts'], 'Jakub Fibigr': ['Whirlwind'], 'Evan Gardner': ['Sponge'], 'Brett Brochu': ['Tip Jar'],
 'Hugo Alnefelt': ['Post To Post'], 'Egor Zavragin': ['Whirlwind'], 'Ilya Nabokov': ['Show Stopper'], 'Carson Bjarnason': ['Sponge'],
 'Mathis Rousseau': ['Instincts'], 'Eerik Vainio': ['Whirlwind'], 'Colten Ellis': ['Sponge'], 'Jan Bednar': ['Whirlwind'], 'Alexei Medvedev': ['Show Stopper'],
}
slot = sys.argv[1]; dry = '--dry' in sys.argv; m = model.Model(slot); d = m.d
want = {norm(k): (k, v) for k, v in XF.items()}; best = {}
for i in range(d.P.n):
    f, l = m.names[i]
    if not l: continue
    k = norm(f + l)
    if k in want and m.rows(i)[0] == 'G':
        s = m.summary(i)
        if d.player_get(i, 'dXSB') == 0 or s['age'] > 23: continue
        if k not in best or s['ovr'] > best[k][0]: best[k] = (s['ovr'], i)
n = 0
for k, (name, abil) in want.items():
    if k not in best: print('NOT FOUND', name); continue
    i = best[k][1]; xf = m.detail(i)['xf']
    if xf['gold'] or xf['silver']: print('has abilities already', name); continue
    codes = [eaattr.GK_BY_NAME[eaattr._nk(a)] for a in abil]
    print(f'{name:22} {best[k][0]} team {d.player_get(i, "dXSB")} -> {", ".join(abil)}')
    if not dry: m.edit(i, {'xf': {'gold': 0, 'silver': codes}})
    n += 1
print(n, 'goalies')
if not dry: print(m.save(slot))
