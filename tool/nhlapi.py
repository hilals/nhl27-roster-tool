"""Fetch current NHL rosters from the public NHL web API (api-web.nhle.com)."""
import os, json, urllib.request

TEAMS = "ANA BOS BUF CAR CBJ CGY CHI COL DAL DET EDM FLA LAK MIN MTL NJD NSH NYI NYR OTT PHI PIT SEA SJS STL TBL TOR UTA VAN VGK WPG WSH".split()

def fetch(tri, timeout=20, hands=None):
    url = f'https://api-web.nhle.com/v1/roster/{tri}/current'
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'nhl27-roster-sync'}), timeout=timeout) as r:
        j = json.load(r)
    out = []
    for grp in ('forwards', 'defensemen', 'goalies'):
        for p in j.get(grp, []):
            if hands is not None and p.get('shootsCatches'): hands[p['id']] = p['shootsCatches']
            out.append([p['id'], p['firstName']['default'], p['lastName']['default'],
                        p.get('sweaterNumber') or 0, p['positionCode'], p.get('birthDate', '')])
    return out

def fetch_all(progress=None):
    res = {}
    for t in TEAMS:
        res[t] = fetch(t)
        if progress: progress(t, len(res[t]))
    return res

def load_cache(path):
    if not os.path.isfile(path):
        return {}
    if path.endswith('.json'):
        return json.load(open(path, encoding='utf8'))
    res = {}   # simple text format: TRI|id,first,last,num,pos,dob;...
    for line in open(path, encoding='utf8'):
        line = line.strip()
        if not line: continue
        t, rest = line.split('|')
        res[t] = [[int(p[0]), p[1], p[2], int(p[3]), p[4], p[5]] for p in (x.split(',') for x in rest.split(';'))]
    return res
