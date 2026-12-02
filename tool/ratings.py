"""Bring skater ratings in line with the current (EA) overall ratings, keeping each player's attribute shape."""
import bisect
from newplayers import Skaters, RATING_COLS, pct_for_ovr

def pools(sy, sk, info):
    """Sorted pseudo-scores of NHL skaters per class, from the unmodified database."""
    pool = {'F': [], 'D': []}
    for p, x in info.items():
        pos = x['rec'][4]
        if pos == 'G': continue
        s = sk.score(p)
        if s is not None: pool['D' if pos == 'D' else 'F'].append(s)
    for k in pool: pool[k].sort()
    return pool

def update_ratings(sy, plan, ea, log=print, min_delta=1.5):
    """Players listed by EA get EA's exact attributes and overall (both skaters and goalies)."""
    import ea300, newplayers, eaattr
    d = sy.d; info = plan['info']; targets = []
    ef = newplayers.EA_FULL
    byid = {v['id']: v for v in ef.values()}
    for p, x in info.items():
        e = byid.get(d.player_get(p, 'oazN')) or ef.get(ea300.norm(x['rec'][1] + x['rec'][2]))
        if e: targets.append((p, e))
    eaattr.apply_ea(sy, targets, log)
