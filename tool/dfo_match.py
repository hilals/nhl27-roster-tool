import sys, os, collections, unicodedata, re
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui')); sys.path.insert(0, os.path.join(HERE, '..', 'data'))
import model, sync, lineup
try:
    from dfo_lines import LINES
except ImportError:
    LINES = {}          # the data file is gitignored (scraped); the __main__ checker simply has no data

def norm(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]', '', s)

class Matcher:
    def __init__(self, m):
        self.m = m; self.d = m.d
        self.by = collections.defaultdict(list)
        for i in range(self.d.P.n):
            f, l = m.names[i]
            if f or l: self.by[norm(l)].append(i)
    def find(self, full, grp, tri, dob=''):
        """-> player id or None. grp F/D/G; prefers players of that group, then the exact name, then on `tri`, then
        higher overall. The exact name comes before the team and overall: "Andre Lee" also accepts Anders Lee (same
        first three letters, the Matt / Matthew rule), and the better-rated Anders used to win, so the real Andre Lee
        (on the Kings' farm team) was reported missing although he is in the game.
        With a birth date ('YYYY-MM-DD', the NHL list has one) a player born more than a year apart is not him, the
        rule the AHL matcher uses (game birth year: qFnd + 1900). The game's country field is not decoded, so country
        is not used."""
        parts = full.split(); t0 = sync.TRI_TEAM0[tri] + 1
        cands = []
        for k in range(1, len(parts)):                     # try every split of first/last name
            first, last = ' '.join(parts[:k]), ' '.join(parts[k:])
            for i in self.by.get(norm(last), []):
                fn = norm(self.m.names[i][0]); q = norm(first)
                if fn == q or fn.startswith(q[:3]) and q.startswith(fn[:3]) or (fn and q and fn[0] == q[0] and (len(fn) <= 2 or len(q) <= 2)):
                    cands.append(i)
        cands = list(dict.fromkeys(cands))
        if not cands:                                       # nickname fallback (Tommy/Thomas): the only player with that last name on this team
            last = norm(parts[-1]); on_team = [i for i in self.by.get(last, []) if self.d.player_get(i, 'dXSB') == t0]
            if len(on_team) == 1: cands = on_team
        y = int(dob[:4]) if len(dob or '') >= 4 and dob[:4].isdigit() else None
        if y is not None:
            cands = [i for i in cands if abs(self.d.player_get(i, 'qFnd') + 1900 - y) <= 1]
        if not cands: return None
        want = norm(full)
        def key(i):
            s = self.m.summary(i)
            return (lineup.group(s['pos']) != grp, norm(' '.join(self.m.names[i])) != want,
                    self.d.player_get(i, 'dXSB') != t0, -s.get('ovr', 0))
        cands.sort(key=key); return cands[0]

if __name__ == '__main__':
    slot = sys.argv[1] if len(sys.argv) > 1 else 'RosterCustom4'
    m = model.Model(slot); mt = Matcher(m); d = m.d
    tot = collections.Counter()
    for tri, L in LINES.items():
        tm = lineup.Team(m, tri); t0 = tm.t
        notfound, away, ok = [], [], 0
        for grp, names in (('F', L['F']), ('D', L['D']), ('G', L['G'])):
            for nm in names:
                if nm is None: continue
                i = mt.find(nm, grp, tri)
                if i is None: notfound.append(nm); continue
                if tm.row_of(i) is not None: ok += 1
                else:
                    away.append(f"{nm} [{m.summary(i)['pos']} {m.summary(i).get('ovr')} team {d.player_get(i,'dXSB')}]")
        tot['ok'] += ok; tot['away'] += len(away); tot['nf'] += len(notfound)
        print(f"{tri}: on team {ok}/{sum(1 for n in L['F']+L['D']+L['G'] if n)}  away {away}  not in game {notfound}")
    print(dict(tot))
