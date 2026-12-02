"""Backup ratings for players EA's top-300 list does not cover (data/ovr_manual.txt, from nhlratings.net).
Line format:  Last|First|overall|attr=value,attr=value   (attr names as in eaattr.KEYS; others shift by the overall change)."""
import os, sync, eaattr
HERE = os.path.dirname(os.path.abspath(__file__))

def load():
    out = []
    p = os.path.join(HERE, '..', 'data', 'ovr_manual.txt')
    if not os.path.exists(p): return out
    for l in open(p, encoding='utf8'):
        l = l.strip()
        if not l or l.startswith('#'): continue
        last, first, ovr, attrs = (l.split('|') + [''])[:4]
        out.append((last, first, int(ovr), {k: int(v) for k, v in (a.split('=') for a in attrs.split(',') if a)}))
    return out

def apply(d, sy, log=print):
    G = d.tabs['mHuy']; gf = {x[0]: x for x in G.fields}
    gby = {d.get(G, gf, i, 'wBIz'): i for i in range(G.rec_cnt)}
    for last, first, ovr, attrs in load():
        for p in d.find(last, first):
            if not 1 <= d.player_get(p, 'dXSB') <= 32: continue
            r = gby.get(d.player_get(p, 'wBIz'))
            if r is None: log(f'  manual: {first} {last} is not a goalie, skipped'); continue
            old = d.get(G, gf, r, 'hFLF'); delta = ovr - old
            for k, c in eaattr.GOALIE.items():
                cur = d.get(G, gf, r, c)
                d.put(G, gf, r, c, eaattr._clamp(attrs[k] if k in attrs else cur + delta))
            for c in eaattr.GOALIE_HIDDEN:
                if c in gf: d.put(G, gf, r, c, eaattr._clamp(d.get(G, gf, r, c) + delta))
            d.put(G, gf, r, 'hFLF', ovr)
            log(f'  manual rating {first} {last}: {old} -> {ovr}')
