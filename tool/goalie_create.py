"""Create a brand-new goalie on a team: he takes over the roster row (ZBac key) of a goalie who is released (free agent).
Goalie rows keep their class, so depth charts stay valid (a team always keeps the same number of goalie rows)."""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui'))
import newplayers

def goalie_ovr_ahl(age):
    return 60 if age <= 19 else 64 if age <= 21 else 66 if age <= 23 else 69 if age <= 25 else 71 if age <= 28 else 73

class GoalieMaker:
    def __init__(self, m, exclude=()):
        self.m = m; d = m.d; self.pool = []; self.n = 0
        for i in range(d.P.n):
            if not m.names[i][1] or i in exclude: continue
            t = d.player_get(i, 'dXSB')
            if m.rows(i)[0] == 'G' and (37 <= t <= 68 or 97 <= t <= 156 or 159 <= t <= 256):
                self.pool.append((m.summary(i)['ovr'], i))
        self.pool.sort()
    def template(self, target):
        near = sorted(self.pool, key=lambda x: abs(x[0] - target))[:6]; self.n += 1
        return near[self.n % len(near)][1]
    def create(self, tm, zrow, free_ids, v, vr, t1, first, last, dob, par, ovr, role, pot, used_numbers, draft=None):
        m = self.m; d = m.d
        tmpl = self.template(ovr); d._next_w = next(free_ids)
        num = next(x for x in list(range(30, 99)) + list(range(1, 30)) if x not in used_numbers)
        newp = newplayers.add_goalie(d, m, tmpl, (0, first[:24], last[:24], num, 'G', dob), num)
        d.player_put(newp, 'dXSB', t1); d.player_put(newp, 'dbBW', par)
        y = int(dob[:4]); d.player_put(newp, 'qFnd', y - 1900); d.player_put(newp, 'oENT', y - 1881)
        if draft:
            yr, pick, rnd, dteam = draft
            d.player_put(newp, 'YKzW', yr - 1900); d.player_put(newp, 'tTfW', pick); d.player_put(newp, 'ccjU', rnd); d.player_put(newp, 'vgWu', dteam)
        else:
            d.player_put(newp, 'YKzW', 255); d.player_put(newp, 'tTfW', 0); d.player_put(newp, 'ccjU', 0); d.player_put(newp, 'vgWu', 0)
        w = d.player_get(newp, 'wBIz'); k = tm.g(vr, 'XSWT'); d.put(d.L, d.lf, zrow[k], 'ykFq', w)
        d.player_put(v, 'dXSB', 0); d.player_put(v, 'dbBW', 0); tm.p(vr, 'sVRt', num)
        m.names[newp] = (first, last); m.edited.add(newp); d._maps = None
        det = m.detail(newp); cur = m.summary(newp)['ovr']
        ch = {'ovr': ovr, 'attrs': {k2: max(1, min(99, v2 + ovr - cur)) for k2, v2 in det['attrs'].items()}, 'role': role}
        if pot: ch['pot'] = pot
        m.edit(newp, ch)
        return newp, num
