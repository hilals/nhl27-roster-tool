"""Create players that are in the NHL but missing from the game database.

A new player is made by recycling the record of a player who is no longer on any NHL roster
(so the roster slot, lines and joins stay valid), copying the ratings/profile of a template player
of the same position whose rating sits at the wanted level, then setting name and number.
"""
import collections

# rating columns of the skater table (dSvy) that behave like 0-99 attributes
RATING_COLS = "JvCD hFLF ejvH BBQK VREL pvTO EebO rYOP XqhS ytUT dLlV XOqY zXqY AdEb Fxkc ZaRf rEzf Ttmh NvCi hzGi sWRi DjIk dURo wsio Okso qYyp BUes Wcju yqvu SrRz".split()
# player-table fields that identify the record and must survive recycling
KEEP_PLAYER = ['pPaD', 'CbNl', 'oazN', 'lOnr', 'wBIz', 'fwFd', 'dXSB', 'dbBW', 'sVRt']

# approximate "NHL 27 overall" -> percentile within the league (skaters)
OVR_PCT = [(99, 99.9), (95, 99), (92, 97), (90, 95), (88, 92), (86, 87), (84, 80), (82, 72), (80, 64), (78, 56), (75, 46),
           (72, 36), (70, 29), (68, 22), (65, 13), (62, 7), (58, 3), (50, 0.5)]

EA_RANK = None      # set by ea300.setup_rank(): {'F': {ovrs, N, floor}, 'D': {...}}

def _old_pct(ovr):
    pts = sorted(OVR_PCT)
    if ovr <= pts[0][0]: return pts[0][1]
    for (a, pa), (b, pb) in zip(pts, pts[1:]):
        if ovr <= b: return pa + (pb - pa) * (ovr - a) / (b - a)
    return pts[-1][1]

def pct_for_ovr(ovr, cls=None):
    """Percentile (0-100) of a skater overall among NHL skaters of his class."""
    if EA_RANK and cls in EA_RANK:
        t = EA_RANK[cls]; fl = t['floor']
        if ovr >= fl:
            above = sum(1 for x in t['ovrs'] if x > ovr); ties = sum(1 for x in t['ovrs'] if x == ovr)
            return max(0.0, min(99.9, 100 * (1 - (above + ties / 2.0) / t['N'])))
        p_fl = 100 * (1 - (len(t['ovrs']) - 0.5 * sum(1 for x in t['ovrs'] if x == fl)) / t['N'])   # percentile at the list floor
        return max(0.0, p_fl * _old_pct(ovr) / max(1e-6, _old_pct(fl)))
    return _old_pct(ovr)

class Skaters:
    def __init__(self, sy):
        self.sy = sy; d = sy.d
        self.T = d.tabs['dSvy']; self.f = {x[0]: x for x in self.T.fields}
        self.byw = {}
        for r in range(self.T.n): self.byw.setdefault(d.get(self.T, self.f, r, 'wBIz'), r)
    def row(self, p): return self.byw.get(self.sy.d.player_get(p, 'wBIz'))
    def score(self, p):
        r = self.row(p)
        if r is None: return None
        return sum(self.sy.d.get(self.T, self.f, r, c) for c in RATING_COLS) / len(RATING_COLS)

def estimate_ovr(rec, ea=None):
    """Wanted overall (NHL 27 scale) for a player the game does not know."""
    if ea:
        import ea300
        k = ea300.norm(rec[1] + rec[2])
        if k in ea: return ea[k]
    dob = rec[5]
    try: age = 2026 - int(dob[:4])
    except Exception: age = 24
    return 66 if age <= 20 else (68 if age <= 22 else 70)

def create_players(sy, plan, api, ea_ovr=None, log=print):
    """Recycle records of players who left the NHL to hold the players the game lacks. Returns list of (rec, player index)."""
    d = sy.d; info = plan['info']; sk = Skaters(sy)
    sc = {}
    for p, x in info.items():
        s = sk.score(p)
        if s is not None: sc[p] = (s, x['rec'][4])
    used = set(); made = []
    occ = plan['occ']
    for tri, rec in plan['unmatched']:
        pos = rec[4]
        if pos == 'G': log(f"  SKIP  {rec[1]} {rec[2]} ({tri}): goalie creation not supported yet"); continue
        t = {'ANA':0,'WPG':1,'BOS':2,'BUF':3,'CGY':4,'CAR':5,'CHI':6,'COL':7,'CBJ':8,'DAL':9,'DET':10,'EDM':11,'FLA':12,'LAK':13,
             'MIN':14,'MTL':15,'NSH':16,'NJD':17,'NYI':18,'NYR':19,'OTT':20,'PHI':21,'UTA':22,'PIT':23,'STL':24,'SJS':25,'TBL':26,
             'TOR':27,'VAN':28,'WSH':29,'VGK':30,'SEA':31}[tri]
        cls = 'D' if pos == 'D' else 'F'
        # victim: a player on that team's block who is not in the NHL any more, on lines if possible
        cands = []
        for r, p in occ.items():
            if sy.eg(r, 'dXSB') != t or p is None or p in info or p in used: continue
            if sk.row(p) is None: continue
            if d.player_get(p, 'dXSB') != t + 1 or not d.last(p): continue   # must really be a named player of that team
            rc = sy.row_class(r)
            if rc not in (cls, 'DG' if cls == 'D' else None): continue
            fl = sum(sy.eg(r, b) for b in sy.bits)
            cands.append((0 if rc == cls else 1, -fl, r, p))
        if not cands: log(f"  SKIP  {rec[1]} {rec[2]} ({tri}): no free roster record to reuse"); continue
        _, _, r, victim = min(cands)
        # template: same position, rating at the wanted percentile
        pool = sorted((s, p) for p, (s, ps) in sc.items() if ps == pos) or sorted((s, p) for p, (s, ps) in sc.items() if (ps == 'D') == (cls == 'D'))
        want = pct_for_ovr(estimate_ovr(rec, ea_ovr), cls) / 100.0
        idx = min(len(pool) - 1, max(0, int(want * len(pool))))
        tmpl = pool[idx][1]
        recycle(sy, sk, victim, tmpl, rec)
        used.add(victim); made.append((rec, victim, tmpl)); plan.setdefault('created', set()).add(victim)
        log(f"  NEW   {rec[1]} {rec[2]} ({pos}, {tri}) -> record of {''}template {d.first(tmpl)} {d.last(tmpl)}")
    return made

def recycle(sy, sk, victim, tmpl, rec):
    d = sy.d
    P = d.P; rs = P.rs
    vo = P.rec0 + victim * rs; to = P.rec0 + tmpl * rs
    keep = {t: d.player_get(victim, t) for t in KEEP_PLAYER}
    d.db[vo:vo + rs] = d.db[to:to + rs]
    for t, v in keep.items(): d.player_put(victim, t, v)
    d.set_names(victim, rec[1], rec[2])
    # ratings row
    T = sk.T; rv, rt = sk.row(victim), sk.row(tmpl)
    if rv is not None and rt is not None:
        vo = T.rec0 + rv * T.rs; to = T.rec0 + rt * T.rs
        w = d.get(T, sk.f, rv, 'wBIz')
        d.db[vo:vo + T.rs] = d.db[to:to + T.rs]
        d.put(T, sk.f, rv, 'wBIz', w)
    n = rec[3]
    if 1 <= n <= 98:
        d.player_put(victim, 'sVRt', n)
        for r in d.roster_row(victim, d.player_get(victim, 'dXSB') - 1):
            sy.ep(r, 'sVRt', n)



# ======================================================================================================
# Real player creation: append NEW rows (ubPc / dSvy / xmja), nobody is renamed.
# ======================================================================================================
ABILITY_COLS = ['JGFa', 'RRDb', 'ndGk', 'uSTl', 'sWCm', 'tPzs']   # superstar-ability slots + zone ability (0 = none)

def _clear_xf27(put, fields):
    """A created player is a copy of a template row: drop the template's NHL 27 X-Factors (tool/xfactors27.py)."""
    import xfactors27
    if xfactors27.supported(fields):
        xfactors27.write(put, [])

def _bump_count(d, T, n=1):
    import struct
    cap, cnt = struct.unpack_from('<HH', d.db, T.t + 20)
    assert cnt + n <= cap, (T.tag if hasattr(T, 'tag') else T.t, cnt, cap)
    struct.pack_into('<H', d.db, T.t + 22, cnt + n)
    T.rec_cnt = cnt + n
    if getattr(T, 'n', None) == cnt:
        T.n = cnt + n   # a table whose n follows its record count (ubPc, issue 21) grows with it
    return cnt          # index of the first new row

def _append_copy(d, T, src_row):
    idx = _bump_count(d, T)
    so = T.rec0 + src_row * T.rs; do = T.rec0 + idx * T.rs
    d.db[do:do + T.rs] = d.db[so:so + T.rs]
    return idx

def _col(d, T, tag):
    f = {x[0]: x for x in T.fields}[tag]
    return [d.get(T, {tag: f}, i, tag) for i in range(T.rec_cnt)]

BIO_NAT = {'CAN':0,'USA':14,'RUS':76,'SWE':69,'FIN':67,'DNK':66,'NOR':68,'CZE':82,'SVK':95,'DEU':85,'CHE':97,'AUT':78,'BLR':70,'LVA':74,
           'FRA':72,'SVN':96,'KAZ':77,'UKR':91,'LTU':84,'GBR':86,'ITA':87}
BIO_TEAM = {'ARI':'UTA','PHX':'UTA'}

def load_bios(path=None):
    """data/bio.txt: id|first|last|heightIn|weightLb|shoots|country|dob|draftYear|draftTeam|round|pickInRound|overall"""
    import os
    path = path or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'bio.txt')
    out = {}
    if not os.path.exists(path): return out
    for line in open(path, encoding='utf8'):
        p = line.rstrip('\n').split('|')
        if len(p) < 13: continue
        out[int(p[0])] = dict(h=int(p[3]), w=int(p[4]), shoots=p[5], country=p[6], dob=p[7], dy=int(p[8] or 0), dteam=p[9],
                              rnd=int(p[10] or 0), overall=int(p[12] or 0))
    return out

def apply_bio(d, p, b, team_idx):
    """Write real-world bio (height, weight, shot, birth year, nationality, draft) to ubPc row p."""
    if not b: return
    d.player_put(p, 'ypBQ', max(0, b['h'] - 54)); d.player_put(p, 'sNZW', max(0, b['w'] - 120))
    d.player_put(p, 'GRkp', 1 if b['shoots'] == 'R' else 0)
    y = int(b['dob'][:4]); d.player_put(p, 'qFnd', y - 1900); d.player_put(p, 'oENT', y - 1881)
    if b['country'] in BIO_NAT: d.player_put(p, 'Lelh', BIO_NAT[b['country']])
    if b['dy']:
        d.player_put(p, 'YKzW', b['dy'] - 1900); d.player_put(p, 'tTfW', b['overall']); d.player_put(p, 'ccjU', b['rnd'])
        t = BIO_TEAM.get(b['dteam'], b['dteam']); d.player_put(p, 'vgWu', team_idx[t] + 1 if t in team_idx else 0)
    else:
        d.player_put(p, 'YKzW', 255); d.player_put(p, 'tTfW', 0); d.player_put(p, 'ccjU', 0); d.player_put(p, 'vgWu', 0)

# Head ids (pPaD = CbNl), measured on NHL 27 saves (Custom Roster 2, 2026-12-08): scanned players have their own id
# below GENERIC_HEAD (McDavid 9857), everyone else one of the generic heads from GENERIC_HEAD up that many players
# share (100003, 100040, ...), mascots 0. Earlier versions gave created players 60019 / 60111 to force a silhouette
# portrait for the emulator's portrait override; NHL 27 has no head under those ids (the player shows no face in
# game) and Faceoff has no portrait override, so created players get a generic head instead.
GENERIC_HEAD = 100000
# Heads from WOMEN_HEAD up are the women's generic heads: in the shipped roster only the women's national teams and
# the PWHL use them, and no men's team does. Created players (men) never get one.
WOMEN_HEAD = 110000
HEAD_TAGS = ('pPaD', 'CbNl')


def generic_head(d, p, nat=None):
    """Give player p one of the men's generic heads real players use (GENERIC_HEAD up to WOMEN_HEAD), preferring
    heads of players with nationality `nat` (Lelh). The pick is fixed by his game id, so created players don't all share one face. Returns the head id, or
    None when the save has no head field or no generic heads (p is left as he is)."""
    if any(t not in d.pf for t in HEAD_TAGS):
        return None
    has_nat = nat is not None and 'Lelh' in d.pf
    heads, same = set(), set()
    for i in range(d.P.n):
        h = d.player_get(i, 'pPaD')
        if i == p or not GENERIC_HEAD <= h < WOMEN_HEAD:
            continue
        heads.add(h)
        if has_nat and d.player_get(i, 'Lelh') == nat:
            same.add(h)
    pool = sorted(same or heads)
    if not pool:
        return None
    h = pool[d.player_get(p, 'wBIz') % len(pool)]
    for t in HEAD_TAGS:
        d.player_put(p, t, h)
    return h


OLD_HEADS = (60019, 60111)   # earlier versions' silhouette heads for created skaters / goalies; no head in NHL 27


def old_heads(d):
    """The players who still have one of the OLD_HEADS (no face in game)."""
    if any(t not in d.pf for t in HEAD_TAGS):
        return []
    return [i for i in range(d.P.n) if d.player_get(i, 'pPaD') in OLD_HEADS or d.player_get(i, 'CbNl') in OLD_HEADS]


def fix_old_heads(d):
    """Give every player who still has one of the OLD_HEADS (created by an earlier version) a generic head of his
    country. Model.save runs it, so rosters made before the fix get faces on their next save. Returns how many."""
    old = old_heads(d)
    for i in old:
        generic_head(d, i, d.player_get(i, 'Lelh') if 'Lelh' in d.pf else None)
    return len(old)


def add_skater(d, sk, tmpl, rec, team0, number=None, abilities=None, log=print, bio=None, ea_id=None):
    """Append a brand-new skater built from template player `tmpl`; returns new ubPc index (or None)."""
    P = d.P; D = sk.T; X = d.tabs['xmja']; xf = {x[0]: x for x in X.fields}
    if not hasattr(d, '_next_w'):
        d._next_w = max(_col(d, P, 'wBIz')) + 1
        ob = _col(d, P, 'oazN'); d._next_oaz = max(ob) + 1
    w = d._next_w
    if w >= 57000: raise RuntimeError('out of free player ids')
    d._next_w += 1; oz = d._next_oaz; d._next_oaz += 1
    rt = sk.row(tmpl)
    if rt is None: return None
    # find template's appearance row
    wt = d.player_get(tmpl, 'wBIz'); rx = None
    for i in range(X.rec_cnt):
        if d.get(X, xf, i, 'wBIz') == wt: rx = i; break
    # ubPc
    p = _append_copy(d, P, tmpl)
    d.player_put(p, 'wBIz', w)
    if ea_id: oz = ea_id
    for t in ('oazN', 'lOnr'): d.player_put(p, t, oz)
    d.player_put(p, 'fwFd', 0)
    d.player_put(p, 'ywRO', 1); d.player_put(p, 'dCnv', 1)
    d.player_put(p, 'WlYF', 0); d.player_put(p, 'mHoV', 0)
    d.player_put(p, 'TBmW', 1)
    generic_head(d, p, d.player_get(p, 'Lelh') if 'Lelh' in d.pf else None)   # a real NHL 27 head (see GENERIC_HEAD)
    for tag in ('kKhd', 'zutv', 'CCKM', 'ROYS', 'ytAj', 'zQrx', 'SvcL', 'VpIM', 'FwSS', 'BXgY', 'DECd', 'IhDG', 'AQdN', 'tmHg', 'oUIh', 'qgwv', 'NDxv', 'Upwy'):
        d.player_put(p, tag, 0)
    d.player_put(p, 'dXSB', team0 + 1); d.player_put(p, 'dbBW', team0 + 1)
    d.set_names(p, rec[1], rec[2])
    if number and 1 <= number <= 98: d.player_put(p, 'sVRt', number)
    apply_bio(d, p, bio, sync_team0())
    # dSvy
    r = _append_copy(d, D, rt); d.put(D, sk.f, r, 'wBIz', w)
    for c in ABILITY_COLS:
        if c in sk.f: d.put(D, sk.f, r, c, (abilities or {}).get(c, 0))   # older-format columns; NHL 27 has none of them
    _clear_xf27(lambda t, v: d.put(D, sk.f, r, t, v), sk.f)
    sk.byw[w] = r
    # xmja (appearance)
    if rx is not None:
        x = _append_copy(d, X, rx); d.put(X, xf, x, 'wBIz', w)
        d.put(X, xf, x, 'vwKT', 0); d.put(X, xf, x, 'DUUx', 0)
    return p


def add_goalie(d, m, tmpl, rec, number=None):
    """Append a brand-new goalie built from template goalie `tmpl` (a ubPc index): rows in ubPc + mHuy (ratings) + fMVl (appearance).
    rec = (id, first, last, num, pos, dob). The new player has dXSB = 0; the caller places him (and gives him a ZBac key). Returns the new ubPc index."""
    import eaattr
    P = d.P; G = m.G; gf = m.gf; A = d.tabs['fMVl']; af = {x[0]: x for x in A.fields}
    if not hasattr(d, '_next_w'): d._next_w = max(_col(d, P, 'wBIz')) + 1
    if not hasattr(d, '_next_oaz'): d._next_oaz = max(_col(d, P, 'oazN')) + 1
    w = d._next_w
    if w >= 57000: raise RuntimeError('out of free player ids')
    d._next_w += 1; oz = d._next_oaz; d._next_oaz += 1
    wt = d.player_get(tmpl, 'wBIz'); rt = m.gby.get(wt)
    if rt is None: return None
    rx = None
    for i in range(A.rec_cnt):
        if d.get(A, af, i, 'wBIz') == wt: rx = i; break
    p = _append_copy(d, P, tmpl)
    d.player_put(p, 'wBIz', w)
    for t in ('oazN', 'lOnr'): d.player_put(p, t, oz)
    d.player_put(p, 'fwFd', 0)
    d.player_put(p, 'ywRO', 1); d.player_put(p, 'dCnv', 1)
    d.player_put(p, 'WlYF', 0); d.player_put(p, 'mHoV', 0)
    d.player_put(p, 'TBmW', 1)
    generic_head(d, p, d.player_get(p, 'Lelh') if 'Lelh' in d.pf else None)   # a real NHL 27 head (see GENERIC_HEAD)
    for tag in ('kKhd', 'zutv', 'CCKM', 'ROYS', 'ytAj', 'zQrx', 'SvcL', 'VpIM', 'FwSS', 'BXgY', 'DECd', 'IhDG', 'AQdN', 'tmHg', 'oUIh', 'qgwv', 'NDxv', 'Upwy'):
        d.player_put(p, tag, 0)
    d.player_put(p, 'dXSB', 0); d.player_put(p, 'dbBW', 0)
    d.set_names(p, rec[1], rec[2])
    if number and 1 <= number <= 98: d.player_put(p, 'sVRt', number)
    r = _append_copy(d, G, rt); d.put(G, gf, r, 'wBIz', w)
    for c in ['JGFa'] + list(eaattr.XF_SILVER):      # all five silver slots: a cloned goalie must not keep the template's tPzs (issue #16)
        if c in gf: d.put(G, gf, r, c, 0)
    _clear_xf27(lambda t, v: d.put(G, gf, r, t, v), gf)
    m.gby[w] = r
    if rx is not None:
        x = _append_copy(d, A, rx); d.put(A, af, x, 'wBIz', w)
    return p

BIOS = load_bios()
EA_FULL = {}
def ea300_norm(s):
    import ea300; return ea300.norm(s)

def create_players_v2(sy, plan, api, ea_ovr=None, log=print, mode='remap'):
    """Create players the game lacks. The new player takes over the roster slot (ZBac key) of a player who is no longer
    on the NHL roster; that player is released (to his AHL team if he has one, else free agent), not renamed."""
    import struct
    d = sy.d; info = plan['info']; sk = Skaters(sy)
    sc = {}
    for p, x in info.items():
        s = sk.score(p)
        if s is not None: sc[p] = (s, x['rec'][4])
    used = set(); made = []
    occ = plan['occ']
    L = d.L
    zrow = {}
    for i in range(L.rec_cnt): zrow.setdefault(d.get(L, d.lf, i, 'vfEq'), i)
    TEAM0 = sync_team0()
    for tri, rec in plan['unmatched']:
        pos = rec[4]
        if pos == 'G': log(f"  SKIP  {rec[1]} {rec[2]} ({tri}): goalie creation not supported yet"); continue
        t = TEAM0[tri]; cls = 'D' if pos == 'D' else 'F'
        cands = []
        for r, p in occ.items():
            if sy.eg(r, 'dXSB') != t or p is None or p in info or p in used: continue
            if sk.row(p) is None: continue
            if d.player_get(p, 'dXSB') != t + 1 or not d.last(p): continue
            rc = sy.row_class(r)
            if rc not in (cls, 'DG' if cls == 'D' else None): continue
            if sy.eg(r, 'XSWT') not in zrow: continue
            fl = sum(sy.eg(r, b) for b in sy.bits)
            cands.append((0 if rc == cls else 1, -fl, r, p))
        pool = sorted((s, p) for p, (s, ps) in sc.items() if ps == pos) or sorted((s, p) for p, (s, ps) in sc.items() if (ps == 'D') == (cls == 'D'))
        want = pct_for_ovr(estimate_ovr(rec, ea_ovr), cls) / 100.0
        tmpl = pool[min(len(pool) - 1, max(0, int(want * len(pool))))][1]
        bumped = False
        if not cands:
            # team block is full of real NHL players: the weakest player of the same kind (not dressed if possible) makes room
            tscore = sk.score(tmpl) or 0
            for r, p in occ.items():
                if sy.eg(r, 'dXSB') != t or p is None or p not in info or p in used or p in plan.get('created', ()): continue
                if info[p]['target'] != t or sk.row(p) is None or sy.eg(r, 'XSWT') not in zrow: continue
                if d.player_get(p, 'dXSB') != t + 1: continue
                rc = sy.row_class(r) if info[p]['rec'][4] != 'G' else 'G'
                pc = 'D' if info[p]['rec'][4] == 'D' else ('G' if info[p]['rec'][4] == 'G' else 'F')
                if pc != cls: continue
                ps_ = sk.score(p)
                if ps_ is None or ps_ >= tscore: continue
                cands.append((ps_, sum(sy.eg(r, b) for b in sy.bits if b != sy.bits[66]), r, p))
            if cands: bumped = True; cands = [(0, 0, c[2], c[3]) for c in sorted(cands, key=lambda c: (c[1] > 0, c[0]))[:1]]
        if not cands: log(f"  SKIP  {rec[1]} {rec[2]} ({tri}): no free roster record to reuse"); continue
        _, _, r, victim = min(cands)
        bio = BIOS.get(int(rec[0])); eaz = EA_FULL.get(ea300_norm(rec[1] + rec[2]))
        if not bio: log(f"  (no bio data for {rec[1]} {rec[2]}; template bio kept)")
        newp = add_skater(d, sk, tmpl, rec, t, rec[3], log=log, bio=bio, ea_id=eaz['id'] if eaz else None)
        if newp is None: continue
        w = d.player_get(newp, 'wBIz'); k = sy.eg(r, 'XSWT')
        d.put(L, d.lf, zrow[k], 'ykFq', w)                      # the roster record now belongs to the new player
        # release the previous holder
        newteam = 0
        d.player_put(victim, 'dXSB', 0); d.player_put(victim, 'dbBW', 0)
        sy.ep(r, 'sVRt', d.player_get(newp, 'sVRt'))
        occ[r] = newp; used.add(victim); used.add(newp); made.append((rec, newp, tmpl)); plan.setdefault('created', set()).add(newp)
        log(f"  NEW   {rec[1]} {rec[2]} ({pos}, {tri}) built from template {d.first(tmpl)} {d.last(tmpl)}; {d.first(victim)} {d.last(victim)} released" + ("  [bumped: weakest {} on a full roster]".format(cls) if bumped else ""))
    try:
        import eaattr
        tg = []
        for rec, newp, tmpl in made:
            e = EA_FULL.get(ea300_norm(rec[1] + rec[2]))
            if e: tg.append((newp, e))
        eaattr.apply_ea(sy, tg, log)
    except Exception as ex: log(f'  (EA attributes for created players not applied: {ex})')
    d._maps = None
    return made

def sync_team0():
    return {'ANA':0,'WPG':1,'BOS':2,'BUF':3,'CGY':4,'CAR':5,'CHI':6,'COL':7,'CBJ':8,'DAL':9,'DET':10,'EDM':11,'FLA':12,'LAK':13,
            'MIN':14,'MTL':15,'NSH':16,'NJD':17,'NYI':18,'NYR':19,'OTT':20,'PHI':21,'UTA':22,'PIT':23,'STL':24,'SJS':25,'TBL':26,
            'TOR':27,'VAN':28,'WSH':29,'VGK':30,'SEA':31}
