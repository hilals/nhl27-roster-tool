"""Cayden Primeau is with the Chicago Wolves (CAR's AHL team), not MTL: he trades places with MTL prospect Joe Vrbetic (Laval); parent team of Primeau -> CAR.
Usage: python3 fix_primeau.py <slot>"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, 'gui'))
import model, lineup, sync
slot = sys.argv[1]; m = model.Model(slot); d = m.d
tm = lineup.Team(m, 'MTL')
P = d.find('Primeau', 'Cayden')[0]; V = d.find('Vrbetic', 'Joe')[0]
print('before', d.player_get(P, 'dXSB'), d.player_get(V, 'dXSB'), tm.row_of(P) is not None)
lineup.swap_rows(tm, P, V)
d.player_put(P, 'dbBW', sync.TRI_TEAM0['CAR'] + 1)
print('after', d.player_get(P, 'dXSB'), d.player_get(P, 'dbBW'), d.player_get(V, 'dXSB'), d.player_get(V, 'dbBW'))
print(lineup.consistency(m)[:3], lineup.check_team(m, 'MTL'))
m.edited.update([P, V]); print(m.save(slot))
