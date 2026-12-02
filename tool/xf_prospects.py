"""Give young stars / top prospects (who are not in EA's top 300, so have none) X-Factors that match their scouting reports.
Only players with NO abilities are touched. Usage: python3 xf_prospects.py <slot> [--dry]"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui')); sys.path.insert(0, os.path.join(HERE, '..', 'data'))
import model, eaattr
from dfo_match import norm
XF = {   # silver abilities (no gold: gold is for EA's 88+ stars)
 'Gavin McKenna': ['Tape To Tape', 'Elite Edges', 'Ankle Breaker'],      # elite passer/vision, elite four-way mobility, creative hands
 'Ivar Stenberg': ['Seeing Eye', 'Elite Edges', 'Yoink'],                 # shooter+playmaker IQ, edgework, active stick/turnovers
 'Michael Hage': ['Puck On A String', 'Elite Edges'],                     # top-tier puckhandler, exceptional mobility
 'Alexander Zharovsky': ['Ankle Breaker', 'Seeing Eye'],                  # slick hands in tight space, elite processing/no-look passes
 'Caleb Malhotra': ['Third Eye', 'Yoink'],                                # hockey IQ, two-way (Beniers-type) reads
 'Zeev Buium': ['Elite Edges', 'Tape To Tape'], 'Ryan Leonard': ['Heatseeker', 'Big Rig'], 'Artyom Levshunov': ['Thunder Clap', 'Elite Edges'],
 'Tom Willander': ['Shutdown', 'Elite Edges'], 'Matthew Wood': ['Heatseeker', 'Crease Crasher'], 'Calum Ritchie': ['Tape To Tape', 'No Contest'],
 'Oliver Moore': ['Wheels', 'Off The Rush'], 'Gabe Perreault': ['Seeing Eye', 'Shnipe'], 'Dalibor Dvorsky': ['Shnipe', 'Tape To Tape'],
 'Anton Frondell': ['Heatseeker', 'Make It Snappy'], 'Sam Dickinson': ['Send It', 'Shutdown'], 'Michael Misa': ['Heatseeker', 'Seeing Eye'],
 'Dmitri Simashev': ['Shutdown', "Stick 'Em Up"], 'Denver Barkey': ['One Tee', 'Seeing Eye'], 'Daniil But': ['Big Rig', 'Close Quarters'],
 'Cole Hutson': ['Elite Edges', 'Ankle Breaker'], 'Zayne Parekh': ['Seeing Eye', 'Heatseeker'], 'Konsta Helenius': ['Third Eye', 'Shnipe'],
 'Berkly Catton': ['Shnipe', 'Make It Snappy'], 'Victor Eklund': ['Relentless', 'Wheels'], 'Matvei Gridin': ['Seeing Eye', 'Shnipe'],
 'Jonathan Castagna': ['Shnipe'], 'James Hagens': ['Puck On A String', 'Seeing Eye'], 'Oliver Bonk': ['Shutdown'], 'Ilya Protas': ['Big Rig'],
 'Igor Chernyshov': ['Off The Rush'], 'Cayden Lindstrom': ['Heatseeker', 'Big Rig'], 'Carter Yakemchuk': ['Thunder Clap'], 'Trevor Connelly': ['Ankle Breaker'],
 'Axel Sandin Pellikka': ['Elite Edges', 'Tape To Tape'], 'Viggo Bjorck': ['Heatseeker', 'Elite Edges'], 'Otto Stenberg': ['Seeing Eye'],
 'Chase Reid': ['Elite Edges'], 'Brayden Yager': ['Seeing Eye'], 'Aron Kiviharju': ['Elite Edges', 'Send It'], 'Wyatt Cullen': ['Heatseeker'],
 'Nikita Klepov': ['Shnipe'], 'Keaton Verhoeff': ['Shutdown'], 'Daxon Rudolph': ['Tape To Tape'], 'Carson Carels': ['Elite Edges'],
 'Alberts Smits': ['Thunder Clap', 'Wheels'], 'Adam Jiricek': ['Shutdown'],
}
slot = sys.argv[1]; dry = '--dry' in sys.argv; m = model.Model(slot); d = m.d
want = {norm(k): (k, v) for k, v in XF.items()}; best = {}
for i in range(d.P.n):
    f, l = m.names[i]
    if not l: continue
    k = norm(f + l)
    if k in want and m.rows(i)[0] == 'S':
        s = m.summary(i)
        if d.player_get(i, 'dXSB') == 0 or s['age'] > 22: continue
        if k not in best or s['ovr'] > best[k][0]: best[k] = (s['ovr'], i)
n = 0
for k, (name, abil) in want.items():
    if k not in best: print('NOT FOUND', name); continue
    i = best[k][1]; xf = m.detail(i)['xf']
    if xf['gold'] or xf['silver']: print('has abilities already', name); continue
    codes = [eaattr.XF_BY_NAME[eaattr._nk(a)] for a in abil]
    print(f'{name:24} {m.summary(i)["pos"]:3} {best[k][0]} -> {", ".join(abil)}')
    if not dry: m.edit(i, {'xf': {'gold': 0, 'silver': codes}})
    n += 1
print(n, 'players')
if not dry: print(m.save(slot))
