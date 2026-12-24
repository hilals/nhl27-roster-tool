"""Write EA NHL 27 attributes + overall straight into the game's rating columns.

Column meaning was decoded from in-game player cards (McDavid / Hutson / Dobes):
 skaters (dSvy): hFLF = displayed overall; the 25 attributes below map 1:1 to the card values.
 goalies (mHuy): hFLF = displayed overall; attribute columns below (a few groups of equal-looking columns are assigned best-effort).
"""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
KEYS = ("acceleration agility jumping stamina strength aggression balance bodyChecking defensiveAwareness handeye deking discipline "
        "durability endurance faceoffs offensiveAwareness passing poise puckControl shotBlocking slapshotAccuracy slapshotPower speed "
        "fightingSkill stickChecking wristshotAccuracy wristshotPower shotRecover glovesideHigh glovesideLow sticksideHigh sticksideLow "
        "fiveHole pokeCheck angles reboundControl breakaway puckplayingFrequency aggressiveness vision").split()
SKATER = dict(acceleration='Fxkc', agility='qYyp', strength='rYOP', aggression='Okso', balance='XOqY', bodyChecking='wsio',
              defensiveAwareness='pvTO', handeye='Wcju', deking='NvCi', discipline='XqhS', durability='BUes', endurance='DjIk',
              faceoffs='VwrK', offensiveAwareness='dLlV', passing='dURo', poise='ZaRf', puckControl='zXqY', shotBlocking='SrRz',
              slapshotAccuracy='BBQK', slapshotPower='JvCD', speed='AdEb', fightingSkill='yBUg', stickChecking='ytUT',
              wristshotAccuracy='EebO', wristshotPower='ejvH')
SKATER_HIDDEN = ['VREL', 'rEzf', 'Ttmh', 'hzGi', 'sWRi', 'yqvu']      # not on the card: follow the average change
# Shot bias of a skater, in the same rating row, stored as the number the game shows (confirmed 2026-12-23: McDavid set to 9
# in the editor showed 9 in the game). Low leans to shooting, high to passing. The 0-14 range comes from the saves. Kept out of SKATER on purpose: it is not a rating and never moves overall.
SHOT_BIAS = 'vslh'
SHOT_BIAS_MIN, SHOT_BIAS_MAX = 0, 14      # the range found in the saves
GOALIE = dict(glovesideHigh='qrTD', pokeCheck='PhqU', puckplayingFrequency='xNML', sticksideLow='mhsm', sticksideHigh='dhJI',
              speed='AdEb', agility='qYyp', poise='ZaRf', endurance='DjIk', passing='dURo', aggressiveness='Okso', durability='BUes',
              angles='quhN', vision='Bgdf', breakaway='HXim', shotRecover='jxLo', fiveHole='HKiS', glovesideLow='xuje',
              reboundControl='RNMn')
GOALIE_HIDDEN = ['NSSF', 'vkBe', 'lIcv']

def load_attrs():
    out = {}
    d = os.path.join(HERE, '..', 'data')
    p1 = os.path.join(d, 'ea.txt')
    if os.path.isfile(p1):
        for l in open(p1, encoding='utf8'):
            p = l.rstrip('\n').split('|')
            if len(p) >= 9: out[int(p[0])] = [int(x) for x in p[8].split(',')]
    p2 = os.path.join(d, 'ea_attr_extra.txt')
    if os.path.isfile(p2):
        for l in open(p2, encoding='utf8'):
            p = l.rstrip('\n').split('|')
            if len(p) == 2: out[int(p[0])] = [int(x) for x in p[1].split(',')]
    for k, v in out.items(): out[k] = (v + [0] * 40)[:40]
    return out

def _clamp(v): return max(1, min(99, int(v)))

# --- X-Factors --------------------------------------------------------------------------------------------------
# Decoded from in-game ability screens (Panarin, Fox, Makar, M. Tkachuk, Hischier, Rantanen, Hedman, Sergachev, McDavid).
# Skater table: JGFa = GOLD zone ability, RRDb/ndGk/uSTl/sWCm/tPzs = the five SILVER superstar abilities; one shared code list.
XF_CODES = {1: 'Ankle Breaker', 2: 'Puck On A String', 3: 'Big Rig', 5: 'Elite Edges', 6: 'Wheels', 8: 'Shutdown',
            12: 'Close Quarters', 13: 'Heatseeker', 14: 'One Tee', 15: 'Thunder Clap', 16: 'Make It Snappy', 20: 'Shnipe',
            21: "It's Tricky", 23: 'Seeing Eye', 25: 'Third Eye', 26: 'Send It', 27: 'Tape To Tape', 29: 'Magnetic',
            31: 'Total Eclipse', 33: 'Big Tipper', 34: 'Crease Crasher', 35: 'Truculence', 36: "Stick 'Em Up", 37: 'Yoink',
            38: 'No Contest', 39: 'Quick Draw', 40: 'Bouncer', 41: 'Ice Pack', 45: 'In Reverse', 46: 'Quick Pick',
            22: 'Shock And Awe', 48: 'Skilled Up', 49: 'Relentless',
            4: 'Unstoppable Force', 10: 'Spin-O-Rama', 11: 'Back At Ya', 18: 'Off The Rush', 24: 'Beauty Backhand',
            44: 'Born Leader', 47: 'All Alone'}      # 4/10/11/18/24/44/47 read from the in-game ability screens
# Goalie table (mHuy) uses codes 200-224 with the same slot layout.
GK_CODES = {200: 'Last Stand', 201: 'Dialed In', 206: 'Light Work', 209: 'Tip Jar', 211: 'Whirlwind', 216: 'Handled It',
            217: 'Sponge', 218: 'X-Ray', 220: 'Contortionist', 222: 'Show Stopper', 223: 'Energizer',
            202: 'Post To Post', 219: 'All Or Nothing', 224: 'Instincts',
            208: 'No-Timer', 212: 'Adventurer', 213: 'Butterfly Effect',    # read from in-game cards 2026-11-29 (issue #16): Swayman + Shesterkin (208), Shesterkin gold (213), Brodeur gold (212)
            207: 'Extra Padding'}   # 207 read on Grant Fuhr's card 2026-12-01
def _nk(s): return ''.join(ch for ch in s.lower() if ch.isalnum())
XF_BY_NAME = {_nk(v): k for k, v in XF_CODES.items()}
XF_BY_NAME[_nk('One T')] = 14
XF_BY_NAME[_nk('Backhand Beauty')] = 24           # EA's name for Beauty Backhand
XF_BY_NAME[_nk('Natural Born Leader')] = 44       # EA's name for Born Leader
GK_BY_NAME = {_nk(v): k for k, v in GK_CODES.items()}                                    # EA spells it "One T"
# EA abilities that the older gold/silver X-Factor format does not have -> the closest ability it has, by what it does (first candidate the player does not already have).
#   EA text                                        stand-in
XF_FALLBACK = {_nk('Quick Release'): ['Heatseeker'],              # extra fast release, wrist+snap shots   -> better wrist and snap shots
               _nk('Rocket'): ['Thunder Clap'],                   # extremely heavy slap shots              -> better slap shots
               _nk('Pressure+'): ['Born Leader'],                 # shots build bonus pressure/momentum     -> team energy boost
               _nk('Warrior'): ['Ice Pack'],                      # resilient, pain-resistant performance   -> better shot blocking
               _nk('Spark Plug'): ['Truculence', 'Bouncer'],      # hits that boost pressure and speed      -> harder-hitting
               _nk('Hipster'): ['Truculence', 'Back At Ya']}      # devastating hip checks                  -> harder-hitting
# no stand-in: Second Wind (instant stamina recovery)
XF_SILVER = ['RRDb', 'ndGk', 'uSTl', 'sWCm', 'tPzs']
XF_GOLD_PREF = ['Wheels', 'Elite Edges', 'Third Eye', 'Shnipe', "Stick 'Em Up", "It's Tricky", 'Tape To Tape', 'One Tee', 'Unstoppable Force', 'Backhand Beauty']  # preferred gold when the old gold is not in EA's list

# Hand-picked X-Factors (EA player id -> (gold code, [silver codes])); applied after the EA translation.
XF_OVERRIDES = {20192: (20, [14, 16]),
                29123: (27, [1, 13]),   # Demidov: gold Tape To Tape, silver Ankle Breaker + Heatseeker (stand-in for Quick Release)
                22759: (4, [3, 44])}   # Slafkovsky: gold Unstoppable Force, silver Big Rig + Born Leader (stand-in for Pressure+)      # Caufield: gold Shnipe, silver One Tee + Make It Snappy

def apply_xf(d, T, f, r, e, log=None):
    """EA lists up to 3 abilities (no gold/silver split, some names do not exist in the older gold/silver X-Factor format).
    Abilities that exist -> written; the old gold tier is kept (EA ability if it is in the list, else the best EA one);
    slots for EA abilities the game does not have are filled with the player's old abilities."""
    names = e.get('abilities') or []
    if not names: return False
    if f and 'JGFa' not in f: return False    # NHL 27 saves have no JGFa: their X-Factors are written by the player editor
    old_g = d.get(T, f, r, 'JGFa'); old_s = [d.get(T, f, r, c) for c in XF_SILVER]; old_s = [c for c in old_s if c]
    M = []
    for n in names:
        c = XF_BY_NAME.get(_nk(n))
        if c and c not in M: M.append(c)
    u = len(names) - len(M)
    F = []
    for n in names:
        if XF_BY_NAME.get(_nk(n)): continue
        for cand in XF_FALLBACK.get(_nk(n), []):
            c = XF_BY_NAME[_nk(cand)]
            if c not in M and c not in F: F.append(c); break
    gold = 0
    if old_g:
        if old_g in M: gold = old_g
        elif u > 0: gold = old_g; u -= 1                          # EA names we cannot map may be his gold: keep the game's gold
        elif M:
            pref = [XF_BY_NAME[_nk(n)] for n in XF_GOLD_PREF if XF_BY_NAME[_nk(n)] in M]
            gold = pref[0] if pref else M[0]
        else: gold = old_g
    if not old_g and e.get('ovr', 0) >= 88:                      # stars of EA's list without a game gold tier get one
        pref = [XF_BY_NAME[_nk(n)] for n in XF_GOLD_PREF if XF_BY_NAME[_nk(n)] in M]
        if pref: gold = pref[0]
        elif e.get('ovr', 0) >= 90 and M: gold = M[0]
    silver = [c for c in M if c != gold] + F
    u -= len(F)                                                   # abilities replaced by their closest stand-in
    for c in old_s:                                               # substitutes for unknown EA abilities
        if u <= 0 or len(silver) >= 5: break
        if c not in silver and c != gold: silver.append(c); u -= 1
    if e.get('id') in XF_OVERRIDES: gold, silver = XF_OVERRIDES[e['id']][0], list(XF_OVERRIDES[e['id']][1])
    d.put(T, f, r, 'JGFa', gold)
    for col, c in zip(XF_SILVER, silver + [0] * 5): d.put(T, f, r, col, c)
    return True

def apply_gk_xf(d, G, gf, r, e):
    """Goalies: EA lists one ability. If the game has it and the goalie lacks it, it replaces his last silver slot (or fills a free one)."""
    if gf and 'JGFa' not in gf: return        # NHL 27: X-Factor columns not decoded yet
    for n in e.get('abilities') or []:
        c = GK_BY_NAME.get(_nk(n))
        if not c: continue
        cols = ['JGFa'] + XF_SILVER              # goalie cards show all five silver slots, tPzs included (issue #16)
        have = [d.get(G, gf, r, x) for x in cols]
        if c in have: continue
        free = [x for x, v in zip(cols[1:], have[1:]) if not v]
        d.put(G, gf, r, (free or [XF_SILVER[-1]])[0], c)

def apply_ea(sy, targets, log=print):
    """targets: list of (player index in ubPc, ea entry dict with id/ovr/pos)."""
    from newplayers import Skaters
    d = sy.d; sk = Skaters(sy); T = sk.T; f = sk.f
    G = d.tabs['mHuy']; gf = {x[0]: x for x in G.fields}
    gby = {d.get(G, gf, i, 'wBIz'): i for i in range(G.rec_cnt)}
    attrs = load_attrs(); n = ng = miss = nx = 0
    for p, e in targets:
        a = attrs.get(e['id'])
        if a is None: miss += 1; continue
        if e['pos'] == 'G':
            r = gby.get(d.player_get(p, 'wBIz'))
            if r is None: miss += 1; continue
            deltas = []
            for k, c in GOALIE.items():
                v = _clamp(a[KEYS.index(k)]); deltas.append(v - d.get(G, gf, r, c)); d.put(G, gf, r, c, v)
            dm = sum(deltas) / len(deltas); old = d.get(G, gf, r, 'hFLF')
            d.put(G, gf, r, 'hFLF', e['ovr'])
            for c in GOALIE_HIDDEN:
                if c in gf: d.put(G, gf, r, c, _clamp(d.get(G, gf, r, c) + dm))
            ng += 1
            apply_gk_xf(d, G, gf, r, e)
        else:
            r = sk.row(p)
            if r is None: miss += 1; continue
            deltas = []
            for k, c in SKATER.items():
                v = _clamp(a[KEYS.index(k)]); deltas.append(v - d.get(T, f, r, c)); d.put(T, f, r, c, v)
            dm = sum(deltas) / len(deltas)
            d.put(T, f, r, 'hFLF', e['ovr'])
            for c in SKATER_HIDDEN:
                d.put(T, f, r, c, _clamp(d.get(T, f, r, c) + dm))
            if apply_xf(d, T, f, r, e): nx += 1
            n += 1
    log(f'  EA attributes + overall written for {n} skaters and {ng} goalies ({miss} without data); X-Factors written for {nx} skaters.')
