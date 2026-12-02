"""Anaheim: put the real 2026-27 lines on the team (from the club's depth chart, 2026-10-20).
F: Killorn-Carlsson-Klepov / Vatrano-Granlund-Sennecke / Greer-McQueen-Gauthier / Malott-Washe-Caulfield
D: LaCombe-Warren / Hinds-Luneau / Mintyukov-Jensen     G: Dostal, Husso
Row budget is 23, so Warren, Hinds, Luneau and McQueen take the rows of McGinn (no longer an Anaheim player), Poehling, Colangelo and
Nesterenko, who are released/sent down. Spares kept: Terry (injured), Helleson, Moore.
Usage: python3 fix_ana.py [slot]  (default RosterCustom4; Model.save backs the slot up first)"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui'))
import model, lineup

slot = sys.argv[1] if len(sys.argv) > 1 else 'RosterCustom4'
m = model.Model(slot); d = m.d
def P(last, first):
    r = d.find(last, first); assert len(r) == 1, (last, first, r); return r[0]
tm = lineup.Team(m, 'ANA')
# the missing 6th defenceman slots must be pooled BEFORE rows are re-typed, so do the trades first (flags stay on the rows)
mcginn, poeh, colan, nest = P('McGinn', 'Brock'), P('Poehling', 'Ryan'), P('Colangelo', 'Sam'), P('Nesterenko', 'Nikita')
hinds, warren, luneau, mcqueen = P('Hinds', 'Tyson'), P('Warren', 'Noah'), P('Luneau', 'Tristan'), P('McQueen', 'Roger')
for p in (hinds, warren, luneau, mcqueen): assert d.player_get(p, 'dXSB') != 1
rows = {}
rows[hinds] = lineup.remap_in(tm, hinds, mcginn)
rows[warren] = lineup.swap_rows(tm, poeh, warren)
rows[luneau] = lineup.swap_rows(tm, colan, luneau)
rows[mcqueen] = lineup.swap_rows(tm, nest, mcqueen)
for p in (hinds, warren, luneau): tm.p(rows[p], 'QgFs', 4)           # these rows now hold defencemen
names = lambda L: [P(l, f) for l, f in L]
F = names([('Killorn', 'Alex'), ('Carlsson', 'Leo'), ('Klepov', 'Nikita'), ('Vatrano', 'Frank'), ('Granlund', 'Mikael'), ('Sennecke', 'Beckett'),
           ('Greer', 'A.J.'), ('McQueen', 'Roger'), ('Gauthier', 'Cutter'), ('Malott', 'Jeff'), ('Washe', 'Tim'), ('Caulfield', 'Judd')])
D = names([('LaCombe', 'Jackson'), ('Warren', 'Noah'), ('Hinds', 'Tyson'), ('Luneau', 'Tristan'), ('Mintyukov', 'Pavel'), ('Jensen', 'Nick')])
G = names([('Dostal', 'Lukas'), ('Husso', 'Ville')])
lineup.set_lineup(m, 'ANA', F, D, G)
bad = lineup.check_team(m, 'ANA'); print('ANA check:', bad or 'ok')
assert not bad
for i in (hinds, warren, luneau, mcqueen, mcginn, poeh, colan, nest): m.edited.add(i)
m.log.append((hinds, 'ANA lines', 'real depth chart applied; Hinds/Warren/Luneau/McQueen in; McGinn/Poehling/Colangelo/Nesterenko out'))
print(m.save(slot))
