import collections
def check(sy, plan=None):
    d = sy.d; E = d.E; bad = []
    blocks = collections.defaultdict(list)
    for r in range(E.n):
        t = sy.eg(r, 'dXSB'); s = sy.eg(r, 'toWX')
        if s > 0: blocks[t].append(r)
    for t, rows in blocks.items():
        slots = sorted(sy.eg(r, 'toWX') for r in rows)
        if len(set(slots)) != len(slots): bad.append(('dup slot', t))
        if slots != list(range(slots[0], slots[0] + len(slots))): bad.append(('gap', t, slots[0], slots[-1], len(slots)))
        if any(not (t * 40 <= s < t * 40 + 40) for s in slots): bad.append(('slot range', t))
        if t < 32:
            for j, b in enumerate(sy.bits):
                if j == 66: continue
                n = sum(1 for r in rows if sy.eg(r, b))
                if n > 1: bad.append(('col shared', t, j, n))
    return bad
