"""Real NHL-roster players (data/api32.txt) who are not on their NHL team in the slot (the NHL teams have a fixed number of roster rows) get parked on their NHL club's
AHL affiliate with the NHL club as parent (dbBW). Players already on an AHL team per statscrew only get the parent fixed.
Usage: python3 roster_review.py <slot> [--dry]"""
import sys, os, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui')); sys.path.insert(0, os.path.join(HERE, '..', 'data'))
import model, sync, lineup, nhlapi
from ahl_apply import Ahl
def run(m, dry, P=print):
    """Park real NHL players that are not on their NHL team on the club's AHL affiliate. Returns (moved, parent_fixes)."""
    d = m.d
    A = Ahl(m); Ahl.realset = {i for pl in A.plan().values() for i, _ in pl if i is not None}
    mt = A.mt; tm = A.tm
    api = nhlapi.load_cache(os.path.join(HERE, '..', 'data', 'api32.txt'))
    aff = {}
    for t0, p in A.parent.items(): aff.setdefault(p, t0)
    P('affiliates', len(aff), {p: A.sy.tname.get(t0) for p, t0 in sorted(aff.items())})
    apiids = {}
    for tri, pl in api.items():
        for rec in pl:
            i = mt.find(rec[1] + ' ' + rec[2], 'G' if rec[4] == 'G' else ('D' if rec[4] == 'D' else 'F'), tri)
            if i is None: P('MISSING from game:', tri, rec[1], rec[2], rec[4]); continue
            apiids[i] = (tri, rec)
    protected = set(A.nhl) | set(Ahl.realset) | set(apiids)
    occ_cache = {}
    def occupants(t0):
        if t0 not in occ_cache: occ_cache[t0] = A.occupants(t0)
        return occ_cache[t0]
    def grp(i): return lineup.group(tm.pos(i))
    moved = parent_fix = 0
    for i, (tri, rec) in sorted(apiids.items(), key=lambda kv: -m.summary(kv[0]).get('ovr', 0)):
        par = sync.TRI_TEAM0[tri] + 1; t = d.player_get(i, 'dXSB')
        if 1 <= t <= 32: continue
        name = m.names[i][0] + ' ' + m.names[i][1]
        if 37 <= t <= 68 and (i in Ahl.realset or A.parent.get(t - 1) == par):
            if d.player_get(i, 'dbBW') != par:
                P(f'parent {name}: {d.player_get(i, "dbBW")} -> {tri}'); parent_fix += 1
                if not dry: d.player_put(i, 'dbBW', par); m.edited.add(i)
            continue
        t0 = aff[par]; tm.t = t0; g = grp(i)
        cands = [v for v in occupants(t0) if v not in protected and grp(v) == g]
        if not cands:    # no filler left: the weakest statscrew AHL player of that group (who is not on an NHL roster) makes room if he is clearly worse
            c2 = [v for v in occupants(t0) if v not in apiids and v not in A.nhl and grp(v) == g]
            v2 = min(c2, key=lambda v: m.summary(v).get('ovr', 0)) if c2 else None
            if v2 is None or m.summary(v2).get('ovr', 0) >= m.summary(i).get('ovr', 0): P(f'NO ROOM for {name} on {A.sy.tname.get(t0)}'); continue
            cands = [v2]
        v = min(cands, key=lambda v: (d.player_get(v, 'dbBW') != 0, m.summary(v).get('ovr', 0)))
        P(f'MOVE {name} ({tri}, {m.summary(i).get("pos")} {m.summary(i).get("ovr")}) from {m.club_name(t) or "FA"} -> {A.sy.tname.get(t0)}; displaces {m.names[v][0]} {m.names[v][1]}'); moved += 1
        if dry: occupants(t0).pop(v); continue
        vr = occupants(t0).pop(v)
        rp = tm.row_of(i, t - 1) if t >= 1 else None
        if rp is not None: lineup.swap_rows(tm, v, i)
        else: lineup.remap_in(tm, i, v, parent=par)
        d.player_put(i, 'dbBW', par); occupants(t0)[i] = vr; protected.add(i); m.edited.add(i)
    P('moved', moved, 'parent fixes', parent_fix)
    return moved, parent_fix

if __name__ == "__main__":
    slot = sys.argv[1]; dry = "--dry" in sys.argv
    m = model.Model(slot)
    run(m, dry)
    if not dry:
        print('consistency', lineup.consistency(m)); print(m.save(slot))
