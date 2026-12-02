"""Apply nhlratings.net overalls (data/nhlratings.txt) to NHL-team players that are NOT in EA's top 300.
Usage: python3 apply_nhlratings.py <slot> [--dry] [--min=N]   (run BEFORE dfo_apply.py)"""
import sys, os, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui'))
import model, ea300, lineup
from dfo_match import norm

OVERRIDE = {   # user judgement beats the site (name -> overall); keep manual goalie edits
    'Zachary Bolduc': 83,
}
SKIP = {'Jacob Fowler', 'Samuel Montembeault'}

def load_nr():
    out = {}
    p = os.path.join(HERE, '..', 'data', 'nhlratings.txt')
    if not os.path.isfile(p):
        return out
    for line in open(p, encoding='utf8'):
        if line.startswith('#') or '|' not in line: continue
        n, o = line.rstrip('\n').rsplit('|', 1)
        try: out.setdefault(norm(n), []).append((n, int(o)))
        except ValueError: pass
    return out

def plan(m, min_delta=1):
    ea = ea300.load(); nr = load_nr(); d = m.d; rows = []; miss = []
    for i in range(d.P.n):
        t = d.player_get(i, 'dXSB')
        if not 1 <= t <= 32: continue
        s = m.summary(i)
        if not s['kind']: continue
        full = s['first'] + ' ' + s['last']
        if norm(full) in ea or full in SKIP: continue
        c = nr.get(norm(full))
        if not c:
            # first-name fuzzy: same last name, first name prefix 3
            ln = norm(s['last']); c = [x for k, v in nr.items() for x in v if k.endswith(ln) and norm(x[0].split()[0])[:3] == norm(s['first'])[:3]]
        if not c: miss.append((full, s['team'], s['ovr'])); continue
        tgt = OVERRIDE.get(full, c[0][1])
        rows.append((i, full, s['team'], s['pos'], s['ovr'], tgt))
    return rows, miss

if __name__ == '__main__':
    slot = sys.argv[1]; dry = '--dry' in sys.argv
    md = [int(a[6:]) for a in sys.argv if a.startswith('--min=')]; md = md[0] if md else 1
    m = model.Model(slot); rows, miss = plan(m)
    if '--roles' in sys.argv:        # second pass: roles/potential follow the (new) overall for these players; roles only ever improve
        n = 0
        for i, full, tri, pos, cur, tgt in rows:
            s = m.summary(i); kind = s['kind']; ch = {}
            if kind == 'S':
                want = (2 if cur >= 86 else 3 if cur >= 80 else 4 if cur >= 77 else 5) if pos not in ('LD', 'RD') else (3 if cur >= 80 else 4 if cur >= 75 else 5)
                if s['role'] in (0, None) or want < s['role']: ch['role'] = want
                if s['pot'] != 'HIGH' and ((s['age'] <= 22 and cur >= 84) or (s['age'] <= 23 and cur >= 88) or (s['age'] <= 20 and cur >= 80)): ch['pot'] = 'HIGH'
            elif kind == 'G':
                want = 2 if cur >= 86 else 3 if cur >= 80 else 4 if cur >= 77 else 5
                if want < s['role']: ch['role'] = want
            if ch and m.edit(i, ch): n += 1; print(f'{full:26} {tri} {pos} {cur}: {ch}')
        print(n, 'role/potential changes'); print(m.save(slot)); sys.exit()
    rows.sort(key=lambda r: -abs(r[5] - r[4]))
    n = 0
    for i, full, tri, pos, cur, tgt in rows:
        if abs(tgt - cur) < md: continue
        print(f'{full:28} {tri:4} {pos:3} {cur:3} -> {tgt:3} ({tgt-cur:+d})'); n += 1
        if not dry:
            kind, r = m.rows(i); det = m.detail(i); dl = tgt - cur
            attrs = {k: max(1, min(99, v + dl)) for k, v in det['attrs'].items()}
            m.edit(i, {'ovr': tgt, 'attrs': attrs})
    print(n, 'changes;', len(miss), 'NHL-team non-EA players without a nhlratings entry')
    if '--miss' in sys.argv:
        for x in sorted(miss, key=lambda x: -x[2]): print('  MISS', x)
    if not dry: print(m.save(slot))
