"""EA SPORTS NHL 27 ratings (top ~300 players from ea.com/games/nhl/ratings) -> overall ratings, X-Factors, calibration."""
import os, unicodedata, collections

HERE = os.path.dirname(os.path.abspath(__file__))

def norm(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    return ''.join(ch for ch in s if ch.isalnum())

def load(path=None):
    """-> {norm('First Last'): dict(ovr, pos, team, nat, abilities, id, first, last, jersey)}"""
    path = path or os.path.join(HERE, '..', 'data', 'ea300.txt')
    out = {}
    if not os.path.isfile(path):
        return out
    for line in open(path, encoding='utf8'):
        p = line.rstrip('\n').split('|')
        if len(p) < 9: continue
        out[norm(p[1] + p[2])] = dict(id=int(p[0]), first=p[1], last=p[2], ovr=int(p[3]), pos=p[4], team=int(p[5]),
                                      jersey=int(p[6]), nat=int(p[7]), abilities=[a for a in p[8].split('/') if a])
    return out

def ovr_map(ea):
    return {k: v['ovr'] for k, v in ea.items()}

def setup_rank(ea, api):
    """Percentile tables per class (F / D): EA lists every NHL player rated >= ~84, so the rank among all
    rostered skaters of that class gives the percentile of a given overall."""
    import newplayers
    n = collections.Counter(); 
    for tri, plist in api.items():
        for rec in plist:
            if rec[4] != 'G': n['D' if rec[4] == 'D' else 'F'] += 1
    lists = {'F': [], 'D': []}
    for v in ea.values():
        if v['pos'] == 'G': continue
        lists['D' if v['pos'] in ('LD', 'RD') else 'F'].append(v['ovr'])
    newplayers.EA_RANK = {c: dict(ovrs=sorted(lists[c], reverse=True), N=n[c] or 1, floor=min(lists[c])) for c in lists}
