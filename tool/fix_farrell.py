"""Sean Farrell is with Anaheim's AHL team (San Diego), not Laval/MTL: he swaps places with Laval's Samuel Poulin (LW 76); Farrell parent -> ANA.
Usage: python3 fix_farrell.py <slot>"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, 'gui'))
import model, lineup, sync
slot = sys.argv[1]; m = model.Model(slot); d = m.d; tm = lineup.Team(m, 'MTL')
F = [i for i in d.find('Farrell', 'Sean') if m.team_tri(i) == 'MTL'][0]; P = d.find('Poulin', 'Samuel')[0]
print(m.names[F], m.summary(F)['ovr'], '<->', m.names[P], m.summary(P)['ovr'], d.player_get(P, 'dXSB'))
lineup.swap_rows(tm, F, P)
d.player_put(F, 'dbBW', sync.TRI_TEAM0['ANA'] + 1)
print(lineup.consistency(m)[:3], lineup.check_team(m, 'MTL'))
m.edited.update([F, P]); print(m.save(slot))
