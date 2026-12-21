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

# The game files picks of moved franchises under the club that plays there now: in the shipped NHL 27 roster
# Kane / Bogosian (Atlanta) carry Winnipeg, Keller / Chychrun (Arizona) and Ekman-Larsson (Phoenix) carry Utah.
DRAFT_TEAM_ALIAS = {'ATL': 'WPG', 'PHX': 'UTA', 'ARI': 'UTA'}

# NHL birthCountry (ISO 3166 alpha-3) -> country name in gui/ops/national.COUNTRIES. Others are not in the game list.
BIRTH_COUNTRY = {'CAN': 'Canada', 'USA': 'USA', 'AUT': 'Austria', 'BLR': 'Belarus', 'CHN': 'China', 'CZE': 'Czechia',
                 'DNK': 'Denmark', 'FIN': 'Finland', 'FRA': 'France', 'DEU': 'Germany', 'GBR': 'Great Britain',
                 'HUN': 'Hungary', 'ITA': 'Italy', 'JPN': 'Japan', 'KAZ': 'Kazakhstan', 'LVA': 'Latvia', 'NOR': 'Norway',
                 'POL': 'Poland', 'RUS': 'Russia', 'SVK': 'Slovakia', 'SVN': 'Slovenia', 'KOR': 'South Korea',
                 'SWE': 'Sweden', 'CHE': 'Switzerland', 'UKR': 'Ukraine'}

def draft_team(tri):
    """The current club a drafting team's picks are filed under (see DRAFT_TEAM_ALIAS); None if it is no NHL club now."""
    tri = DRAFT_TEAM_ALIAS.get(tri, tri)
    return tri if tri in TEAMS else None

def parse_landing(j):
    """The bio facts create_missing needs from a /player/<id>/landing answer:
    {'draft': [year, tri, round, overall] or None (undrafted), 'country': ISO alpha-3 or ''}."""
    dd = j.get('draftDetails') or None
    draft = None
    if dd and dd.get('year'):
        draft = [int(dd['year']), dd.get('teamAbbrev') or '', int(dd.get('round') or 0), int(dd.get('overallPick') or 0)]
    return {'draft': draft, 'country': j.get('birthCountry') or ''}

def fetch_landing(pid, timeout=15):
    url = f'https://api-web.nhle.com/v1/player/{int(pid)}/landing'
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'nhl27-roster-sync'}), timeout=timeout) as r:
        return parse_landing(json.load(r))

def bios(ids, cache_path, timeout=15, fetch=None):
    """Draft + country for NHL player ids: from the cache file, else downloaded (and cached). An id that cannot be
    downloaded is left out, so the caller falls back to what it did before."""
    fetch = fetch or (lambda pid: fetch_landing(pid, timeout))
    try: cache = json.load(open(cache_path, encoding='utf8'))
    except (OSError, ValueError): cache = {}
    out = {}; changed = False; offline = False
    for pid in ids:
        k = str(int(pid))
        if k not in cache:
            if offline: continue   # one failed download: don't wait for a timeout per player
            try: cache[k] = fetch(int(pid)); changed = True
            except Exception: offline = True; continue
        out[int(pid)] = cache[k]
    if changed:
        try:
            with open(cache_path, 'w', encoding='utf8') as f: json.dump(cache, f)
        except OSError: pass
    return out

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
