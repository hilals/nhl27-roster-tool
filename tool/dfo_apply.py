"""Apply Daily Faceoff lines (data/dfo_lines.py) to all 32 teams of a roster slot.
Per team: players of the real lines who are not on the team's roster rows take over the rows of the least valuable non-lineup players
(evictees go to the incoming player's old place, or become free agents when he had none); then the real lines are dealt over the slot bundles.
Usage: python3 dfo_apply.py <slot> [--dry] [--teams ANA,BOS]   (without --dry the slot is saved with an automatic backup)"""
import sys, os, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui')); sys.path.insert(0, os.path.join(HERE, '..', 'data'))
import model, sync, lineup, nhlapi
try:
    from dfo_lines import LINES
except ImportError:
    LINES = {}
from dfo_match import Matcher, norm

DEFQ = {'F': 9, 'D': 4}

def real_names():
    try: return nhlapi.load_cache(os.path.join(HERE, '..', 'data', 'api32.txt'))
    except Exception: return {}

def process(m, mt, tri, api, dry, log):
    L = LINES[tri]; d = m.d; tm = lineup.Team(m, tri)
    blocks, occ, norow, on, slots = m._roster_index()
    rows = blocks[tm.t]; occupant = {r: (occ.get(r) or [None])[0] for r in rows}
    inrows = {p: r for r, p in occupant.items() if p is not None}
    inj = set(i for i in (mt.find(n, lineup.group(''), tri) for n in L.get('inj', [])) if i is not None)
    real = set(inj); api_ids = []
    for rec in api.get(tri, []):
        i = mt.find(rec[1] + ' ' + rec[2], 'G' if rec[4] == 'G' else ('D' if rec[4] == 'D' else 'F'), tri)
        if i is not None: real.add(i); api_ids.append(i)
    ids = {}
    for g in 'FDG':
        ids[g] = [mt.find(n, g, tri) if n else None for n in L[g]]
    lineup_ids = set(i for g in 'FDG' for i in ids[g] if i is not None)
    real |= lineup_ids          # everyone on the real lines belongs to the team's real roster (never a bench-eviction victim)
    # substitutes for names missing from the game
    for g, need in (('F', 12), ('D', 6), ('G', 2)):
        for k, i in enumerate(ids[g]):
            if i is None:
                cands = [p for p in inrows if lineup.group(tm.pos(p)) == g and p not in lineup_ids]
                if not cands: raise ValueError(f'{tri}: no substitute for a missing {g}')
                sub = max(cands, key=lambda p: (p not in inj, p in real, m.summary(p).get('ovr', 0))); ids[g][k] = sub; lineup_ids.add(sub)
                log(f'  {tri}: {L[g][k]} is not in the game -> {tm.name(sub)} fills the spot')
        if len(ids[g]) > need: ids[g] = ids[g][:need]
    if len(set(ids['F'] + ids['D'] + ids['G'])) != 20: raise ValueError(f'{tri}: duplicate players in lineup')
    # injured players play too: each takes the place of the weakest player of his slot type (kept in line order, by rating)
    ov = lambda p: m.summary(p).get('ovr', 0)
    def merge(lst, p):
        if p in lst: return lst
        k = next((k for k, q in enumerate(lst) if ov(p) > ov(q)), None)
        if k is None: return lst
        lst.insert(k, p); w = min((q for q in lst if q != p), key=ov); lst.remove(w)
        log(f'  {tri}: {tm.name(p)} ({tm.pos(p)} {ov(p)}, injured) plays instead of {tm.name(w)} ({ov(w)})')
        return lst
    Fl = {'LW': ids['F'][0::3], 'C': ids['F'][1::3], 'RW': ids['F'][2::3]}; Dl = {'LD': ids['D'][0::2], 'RD': ids['D'][1::2]}
    for p in sorted(inj, key=lambda q: -ov(q)):
        if p in lineup_ids: continue
        pos = tm.pos(p); g = lineup.group(pos)
        if g == 'F' and pos in Fl: merge(Fl[pos], p)
        elif g == 'D' and pos in Dl: merge(Dl[pos], p)
    ids['F'] = [x for k in range(4) for x in (Fl['LW'][k], Fl['C'][k], Fl['RW'][k])]
    ids['D'] = [x for k in range(3) for x in (Dl['LD'][k], Dl['RD'][k])]
    gc = list(dict.fromkeys(ids['G'] + [p for p in inj if tm.pos(p) == 'G']))
    ids['G'] = gc
    ids['G'].sort(key=lambda p: -ov(p)); ids['G'] = ids['G'][:2]
    lineup_ids = set(i for g in 'FDG' for i in ids[g])
    away = [i for g in 'FDG' for i in ids[g] if i not in inrows]
    bench = sorted((i for i in dict.fromkeys(api_ids) if i not in inrows and i not in away and m.summary(i).get('kind')), key=lambda p: -ov(p))
    free = [r for r in rows if occupant[r] is None]
    for i in away + bench:
        if i in bench:   # real roster members who are not on the team yet: only displace players who are not on the real roster
            g = lineup.group(tm.pos(i))
            if not free:
                cc = [p for p in inrows if p not in lineup_ids and p not in real and (lineup.group(tm.pos(p)) == 'G') == (g == 'G')]
                if not cc: continue
        g = lineup.group(tm.pos(i)); name = tm.name(i)
        if free:
            r = free.pop(0)
            log(f'  {tri}: {name} takes an empty roster row')
            if not dry: lineup.claim_empty_row(tm, i, r)
            continue
        cands = [p for p in inrows if p not in lineup_ids and (lineup.group(tm.pos(p)) == 'G') == (g == 'G')]
        if not cands: raise ValueError(f'{tri}: no row to give {name}')
        cands.sort(key=lambda p: (p in real, p in inj, m.summary(p).get('ovr', 0)))
        v = cands[0]
        if v in real and m.summary(v).get('ovr', 0) >= 85 and m.summary(v).get('ovr', 0) > m.summary(i).get('ovr', 0) + 8:
            # would push out a star of this team's real roster for a much weaker player: keep the star, use him in the lines instead
            slot_g = next((gg for gg in 'FDG' if i in ids[gg]), None)
            if slot_g and lineup.group(tm.pos(v)) == slot_g:
                ids[slot_g][ids[slot_g].index(i)] = v; lineup_ids.add(v); lineup_ids.discard(i)
                log(f'  {tri}: {name} not brought in: {tm.name(v)} ({m.summary(v).get("ovr")}) keeps his row and plays instead'); continue
        vr = inrows.pop(v)
        old_t = d.player_get(i, 'dXSB'); has_row = old_t >= 1 and tm.row_of(i, old_t - 1) is not None
        log(f'  {tri}: {name} ({tm.pos(i)} {m.summary(i).get("ovr")}) in, {tm.name(v)} out -> ' + (f'to team {old_t}' if has_row else 'free agent'))
        if not dry:
            if has_row: lineup.swap_rows(tm, v, i)
            else: lineup.remap_in(tm, i, v)
            if lineup.group(tm.pos(v)) != g and g != 'G': tm.p(vr, 'QgFs', DEFQ[g])
        inrows[i] = vr
    return ids

def main():
    slot = sys.argv[1]; dry = '--dry' in sys.argv
    only = None
    for a in sys.argv:
        if a.startswith('--teams='): only = a.split('=')[1].split(',')
    m = model.Model(slot); mt = Matcher(m); api = real_names()
    before = lineup.consistency(m); print('consistency problems before:', len(before), before[:5])
    plans = {}; errs = []
    for tri in LINES:
        if only and tri not in only: continue
        try: plans[tri] = process(m, mt, tri, api, dry, print)
        except Exception as e: errs.append((tri, str(e))); print('  SKIP', tri, e)
    if dry: print('dry run, nothing written'); return
    for tri, ids in plans.items():
        try: lineup.set_lineup(m, tri, ids['F'], ids['D'], ids['G'], log=lambda s: print(tri, s))
        except Exception as e: errs.append((tri, 'lineup: ' + str(e))); print('  LINEUP FAIL', tri, e)
    after = lineup.consistency(m); print('consistency problems after:', len(after), after[:5])
    bad = [(t, lineup.check_team(m, t)) for t in plans]; bad = [b for b in bad if b[1]]; print('team check problems:', bad)
    if errs: print('ERRORS', errs)
    m.log.append((0, 'DFO lines', 'all teams'));
    for t, ids in plans.items(): m.edited.update(i for g in 'FDG' for i in ids[g])
    if '--nosave' not in sys.argv: print(m.save(slot))

if __name__ == '__main__': main()
