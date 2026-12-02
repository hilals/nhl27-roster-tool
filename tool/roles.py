"""Role label (the word next to POTENTIAL on the player card) for players the tool creates.
Decoded from test rosters (potential tag: see POTENTIAL below): dSvy/mHuy column QoMA  1=Franchise  2=Elite  3=Top 6F / Top 4D (goalie: Starter)  4=Top 9F / Top 6D (goalie: Fringe Starter)  5=Bottom 6F / 7th D (goalie: Backup); see tool/gui/model.py for all words.
The game's labels are not a pure function of overall (e.g. a 95 can be Elite), so existing players keep theirs;
only created players (which inherit their template's label) and goalies listed here are set."""
import sync, newplayers

OVERRIDES = {'Hutson': 1, 'Demidov': 1, 'Dobes': 2}   # by last name (+ team 16); Hutson and Demidov set to Franchise (1) by user request
# Potential tag (HIGH/MED/LOW) = dSvy column mBef, decoded from test roster: 1=HIGH, 2-4=MED, 5-6=LOW
POTENTIAL = {'Hutson': 1, 'Demidov': 1}
# Franchise by user request, any team (first, last) -> role
FORCE_ROLE = {('Nikita', 'Kucherov'): 1, ('Macklin', 'Celebrini'): 1}

def by_ovr(ovr):
    return 2 if ovr >= 86 else 3 if ovr >= 80 else 4 if ovr >= 77 else 5

def apply(d, sy, log=print):
    sk = newplayers.Skaters(type('S', (), {'d': d})())
    G = d.tabs['mHuy']; gf = {x[0]: x for x in G.fields}
    gby = {d.get(G, gf, i, 'wBIz'): i for i in range(G.rec_cnt)}
    who = set(getattr(sy, 'created', ()))
    for i in range(d.P.n):
        ln = sync.fixm(d.last(i))
        forced = ln in OVERRIDES and d.player_get(i, 'dXSB') == 16
        if i not in who and not forced: continue
        w = d.player_get(i, 'wBIz')
        if w in gby:
            r = gby[w]; ovr = d.get(G, gf, r, 'hFLF'); q = OVERRIDES.get(ln) if forced else (2 if ovr >= 86 else 3 if ovr >= 80 else 4)
            d.put(G, gf, r, 'QoMA', q)
        else:
            r = sk.row(i)
            if r is None: continue
            ovr = d.get(sk.T, sk.f, r, 'hFLF'); q = OVERRIDES.get(ln) if forced else by_ovr(ovr)
            d.put(sk.T, sk.f, r, 'QoMA', q)
            if forced and ln in POTENTIAL: d.put(sk.T, sk.f, r, 'mBef', POTENTIAL[ln])
        log(f'  role {d.first(i)} {ln}: ovr {ovr} -> role {q}')

def force_roles(d, sy, log=print):
    sk = newplayers.Skaters(type('S', (), {'d': d})())
    for i in range(d.P.n):
        key = (sync.fixm(d.first(i)), sync.fixm(d.last(i)))
        if key in FORCE_ROLE and 1 <= d.player_get(i, 'dXSB') <= 32:
            r = sk.row(i)
            if r is not None: d.put(sk.T, sk.f, r, 'QoMA', FORCE_ROLE[key]); log(f'  role forced {key[0]} {key[1]} -> {FORCE_ROLE[key]}')

def potential(d, sy, log=print):
    """Potential tag (dSvy mBef: 1=HIGH, 2-4=MED, 5-6=LOW). Young, highly rated skaters become HIGH; nobody is lowered."""
    sk = newplayers.Skaters(type('S', (), {'d': d})())
    n = 0
    for i in range(d.P.n):
        if not 1 <= d.player_get(i, 'dXSB') <= 32: continue
        r = sk.row(i)
        if r is None: continue
        age = 2026 - (d.player_get(i, 'qFnd') + 1900); ovr = d.get(sk.T, sk.f, r, 'hFLF'); cur = d.get(sk.T, sk.f, r, 'mBef')
        if cur > 1 and ((age <= 22 and ovr >= 84) or (age <= 23 and ovr >= 88) or (age <= 20 and ovr >= 80)):
            d.put(sk.T, sk.f, r, 'mBef', 1); n += 1
            log(f'  potential HIGH {d.first(i)} {sync.fixm(d.last(i))} (age {age}, ovr {ovr})')
    log(f'  potential set to HIGH for {n} young skaters')
