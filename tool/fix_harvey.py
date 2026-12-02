"""Rafael Harvey-Pinard is with Pittsburgh's AHL team: he swaps places with Laval's Sean Farrell (MTL prospect LW); Harvey-Pinard parent -> PIT.
Usage: python3 fix_harvey.py <slot>"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, 'gui'))
import model, lineup, sync
slot = sys.argv[1]; m = model.Model(slot); d = m.d; tm = lineup.Team(m, 'MTL')
P = [i for i in range(d.P.n) if 'Harvey' in m.names[i][1] and m.team_tri(i) == 'MTL'][0]
F = [i for i in d.find('Farrell', 'Sean') if d.player_get(i, 'dbBW') == 16][0]
print(m.names[P], m.summary(P)['ovr'], '<->', m.names[F], m.summary(F)['ovr'], d.player_get(F, 'dXSB'))
lineup.swap_rows(tm, P, F)
d.player_put(P, 'dbBW', sync.TRI_TEAM0['PIT'] + 1)
print(lineup.consistency(m)[:3], lineup.check_team(m, 'MTL'))
m.edited.update([P, F]); print(m.save(slot))
