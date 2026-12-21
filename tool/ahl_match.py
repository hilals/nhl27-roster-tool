"""Match data/ahl_rosters.txt entries to game players. Usage: python3 ahl_match.py <slot>   (prints statistics)"""
import sys, os, collections, unicodedata, re
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui')); sys.path.insert(0, os.path.join(HERE, '..', 'data'))
import model, sync, lineup, nhlapi
try:
    from dfo_lines import LINES
except ImportError:
    LINES = {}
from dfo_match import Matcher, norm

# game AHL team (dXSB-1 index, tname) <-> roster file section
GAME_NAME = {'Bridgeport': 'Hamilton', 'Hamilton': 'Bridgeport'}
FIRST_ALIASES = {'jj': 'johnjason', 'tj': 'thomas', 'aj': 'andrew', 'dj': 'donald', 'jr': 'john', 'pl': 'pierreluc', 'po': 'pierreolivier', 'zach': 'zachary', 'mitch': 'mitchell', 'matt': 'matthew', 'sam': 'samuel', 'alex': 'alexander', 'nick': 'nicholas', 'josh': 'joshua', 'joe': 'joseph', 'ben': 'benjamin', 'cam': 'cameron', 'jake': 'jacob', 'jack': 'john', 'tommy': 'thomas', 'mike': 'michael', 'chris': 'christopher', 'dan': 'daniel', 'danny': 'daniel', 'tim': 'timothy', 'tom': 'thomas', 'will': 'william', 'billy': 'william', 'bobby': 'robert', 'rob': 'robert', 'ozzy': 'oskar', 'ty': 'tyler', 'mark': 'marc'}

def load_ahl(path=None):
    path = path or os.path.join(HERE, '..', 'data', 'ahl_rosters.txt'); out = collections.OrderedDict(); cur = None
    if not os.path.isfile(path): return out
    for line in open(path, encoding='utf8'):
        line = line.rstrip('\n')
        if line.startswith('=='): cur = line[2:].strip().split(' !')[0].strip(); out[cur] = []; continue
        if not line or line.startswith('#'): continue
        n, pos, dob = line.split('|'); out[cur].append((n, pos, dob))
    return out

def grp(pos):
    p = pos.split('/')[0]
    return 'G' if p == 'G' else 'D' if p in ('D', 'LD', 'RD') else 'F'

class AhlMatcher:
    def __init__(self, m):
        self.m = m; self.d = m.d; self.by = collections.defaultdict(list)
        for i in range(self.d.P.n):
            f, l = m.names[i]
            if l: self.by[norm(l)].append(i)
        self.kind = {}
    def find(self, full, pos, dob=''):
        parts = full.split(); g = grp(pos)
        y = int(dob[:4]) if len(dob) >= 4 and dob[:4].isdigit() else None
        cands = []
        for k in range(1, len(parts)):
            first, last = ' '.join(parts[:k]), ' '.join(parts[k:]); q = norm(first)
            for i in self.by.get(norm(last), []):
                fn = norm(self.m.names[i][0])
                ok = fn == q or fn.startswith(q[:3]) and q.startswith(fn[:3]) or FIRST_ALIASES.get(q) == fn or FIRST_ALIASES.get(fn) == q or (len(fn) <= 2 or len(q) <= 2) and fn[:1] == q[:1]
                if ok: cands.append(i)
        cands = list(dict.fromkeys(cands))
        if not cands: return None
        def key(i):
            s = self.m.summary(i); by = self.d.player_get(i, 'qFnd') + 1900
            dy = abs(by - y) if y is not None else 0
            return (lineup.group(s['pos']) != g, dy, -s.get('ovr', 0))
        cands.sort(key=key); i = cands[0]; s = self.m.summary(i)
        if (y is not None and abs(self.d.player_get(i, 'qFnd') + 1900 - y) > 1) or lineup.group(s['pos']) != g:
            # the best candidate is out (wrong birth year, or no one is in the file's group): a namesake of the right group but
            # the wrong year ranks first, so the exact-name-and-year player of another group is still looked for
            return self._same_person_other_group(cands, full, g, y)
        return i
    def _same_person_other_group(self, cands, full, g, y):
        """The file and the save can disagree on a skater's position (a generic 'F', an F/D flip, or a player an earlier
        sync created with the wrong side). No candidate is in the file's position group, so take the one player whose full
        name AND birth year are exactly the file's; any doubt (no birth year, a goalie, two such players) is no match."""
        if y is None or g == 'G': return None
        want = norm(full)
        same = [i for i in cands if norm(self.m.names[i][0] + self.m.names[i][1]) == want
                and self.d.player_get(i, 'qFnd') + 1900 == y and lineup.group(self.m.summary(i)['pos']) != 'G']
        return same[0] if len(same) == 1 else None

def nhl_players(m, mt):
    api = nhlapi.load_cache(os.path.join(HERE, '..', 'data', 'api32.txt')); s = set()
    for tri, pl in api.items():
        for rec in pl:
            i = mt.find(rec[1] + ' ' + rec[2], 'G' if rec[4] == 'G' else 'D' if rec[4] == 'D' else 'F', tri, rec[5] if len(rec) > 5 else '')
            if i is not None: s.add(i)
    for tri, L in LINES.items():
        for g in 'FDG':
            for n in L[g]:
                if n:
                    i = mt.find(n, g, tri)
                    if i is not None: s.add(i)
        for n in L.get('inj', []):
            i = mt.find(n, lineup.group(''), tri)
            if i is not None: s.add(i)
    return s

if __name__ == '__main__':
    slot = sys.argv[1]; m = model.Model(slot); d = m.d
    mt = Matcher(m); am = AhlMatcher(m); nhl = nhl_players(m, mt); ahl = load_ahl()
    print('NHL-protected players:', len(nhl))
    tot = collections.Counter(); seen = {}
    for team, plist in ahl.items():
        c = collections.Counter(); miss = []
        for n, pos, dob in plist:
            i = am.find(n, pos, dob)
            if i is None: c['missing'] += 1; miss.append(f'{n}({pos})'); continue
            if i in nhl: c['nhl'] += 1; continue
            if i in seen: c['dup'] += 1; continue
            seen[i] = team; t = d.player_get(i, 'dXSB'); c['found'] += 1; c['already_here' if t == 36 + 0 else 'other'] += 0
        tot.update(c); print(team, dict(c), 'MISSING:', ', '.join(miss))
    print(dict(tot))
