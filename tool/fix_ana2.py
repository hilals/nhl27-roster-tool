"""Anaheim follow-up: keep Ryan Poehling on the team (scratch/injured spare) in place of Ian Moore (also injured), whose roster row he takes.
Usage: python3 fix_ana2.py [slot]"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui'))
import model, lineup
slot = sys.argv[1] if len(sys.argv) > 1 else 'RosterCustom4'
m = model.Model(slot); d = m.d
P = lambda l, f: (lambda r: r[0])(d.find(l, f))
poeh, moore = P('Poehling', 'Ryan'), P('Moore', 'Ian')
tm = lineup.Team(m, 'ANA')
assert d.player_get(moore, 'dXSB') == 1 and d.player_get(poeh, 'dXSB') != 1
r = tm.row_of(moore); assert not tm.flags(r) and not tm.g(r, tm.on)          # spare row
lineup.swap_rows(tm, moore, poeh)
tm.p(r, 'QgFs', 9)                                                           # now a forward row
bad = lineup.check_team(m, 'ANA'); print('ANA check:', bad or 'ok'); assert not bad
m.edited.update([poeh, moore]); m.log.append((poeh, 'ANA spares', 'Poehling back on ANA (spare), Moore released'))
print(m.save(slot))
