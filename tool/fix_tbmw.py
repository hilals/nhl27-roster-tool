"""Players created by the tool have TBmW = 0; the base roster never has 0 there (1 = no recorded name / no photo). With 0 the player screen draws no portrait at all
(not even the silhouette). Sets TBmW = 1 on every named player that has 0.  Usage: python3 fix_tbmw.py <slot> [--dry]"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui')); sys.path.insert(0, os.path.join(HERE, '..', 'data'))
import model
slot = sys.argv[1]; dry = '--dry' in sys.argv
m = model.Model(slot); d = m.d; n = 0
for i in range(d.P.n):
    if m.names[i][1] and d.player_get(i, 'TBmW') == 0:
        n += 1
        if not dry: d.player_put(i, 'TBmW', 1); m.edited.add(i)
print(slot, 'players with TBmW 0:', n)
if not dry and n: print(m.save(slot))
