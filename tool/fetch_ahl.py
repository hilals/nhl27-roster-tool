"""Fetch live AHL team rosters from the official HockeyTech/LeagueStat feed.

Extracts all 32 AHL club rosters with names, positions, and ISO birthdates,
and formats them as `data/ahl_rosters.txt` for use by `AhlSource` and `AhlMatcher`.
"""
import collections
import json
import re
import shutil
import os
import sys
import time
import urllib.request

APP_KEY = 'ccb91f29d6744675'
CLIENT_CODE = 'ahl'
BASE_URL = 'https://lscluster.hockeytech.com/feed/index.php'
DEFAULT_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
}

DEFAULT_OUTPUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'ahl_rosters.txt')

AHL_TEAM_MAP = {
    'Abbotsford Canucks': 'Abbotsford',
    'Bakersfield Condors': 'Bakersfield',
    'Belleville Senators': 'Belleville',
    'Calgary Wranglers': 'Calgary',
    'Charlotte Checkers': 'Charlotte',
    'Chicago Wolves': 'Chicago',
    'Cleveland Monsters': 'Cleveland',
    'Coachella Valley Firebirds': 'Coachella Valley',
    'Colorado Eagles': 'Colorado',
    'Grand Rapids Griffins': 'Grand Rapids',
    'Hamilton Hammers': 'Hamilton',
    'Bridgeport Islanders': 'Bridgeport',
    'Hartford Wolf Pack': 'Hartford',
    'Henderson Silver Knights': 'Henderson',
    'Hershey Bears': 'Hershey',
    'Iowa Wild': 'Iowa',
    'Laval Rocket': 'Laval',
    'Lehigh Valley Phantoms': 'Lehigh Valley',
    'Manitoba Moose': 'Manitoba',
    'Milwaukee Admirals': 'Milwaukee',
    'Ontario Reign': 'Ontario',
    'Providence Bruins': 'Providence',
    'Rochester Americans': 'Rochester',
    'Rockford IceHogs': 'Rockford',
    'San Diego Gulls': 'San Diego',
    'San Jose Barracuda': 'San Jose',
    'Springfield Thunderbirds': 'Springfield',
    'Syracuse Crunch': 'Syracuse',
    'Texas Stars': 'Texas',
    'Toronto Marlies': 'Toronto',
    'Tucson Roadrunners': 'Tucson',
    'Utica Comets': 'Utica',
    'Wilkes-Barre/Scranton Penguins': 'Wilkes-Barre',
}

TWO_WORD_CITIES = [
    'Grand Rapids', 'Lehigh Valley', 'San Diego', 'San Jose',
    'Coachella Valley', 'Wilkes-Barre',
]


def map_club_name(raw_name):
    """Map a feed teamName string to the standard in-game AHL club name."""
    clean = (raw_name or '').strip()
    if clean in AHL_TEAM_MAP:
        return AHL_TEAM_MAP[clean]
    for city in TWO_WORD_CITIES:
        if clean.startswith(city):
            return city
    return clean.split()[0] if clean else 'Unknown'


def _fetch_feed_json(url, opener=None):
    """Fetch and parse paren-wrapped JSONP or plain JSON from HockeyTech feed."""
    req = urllib.request.Request(url, headers=DEFAULT_HEADERS)
    op = opener or urllib.request.urlopen
    with op(req, timeout=15) as resp:
        raw = resp.read().decode('utf-8', errors='ignore').strip()
        if raw.startswith('(') and raw.endswith(')'):
            raw = raw[1:-1].strip()
        return json.loads(raw)


def fetch_ahl_rosters(output_path=None, opener=None):
    """Fetch all 32 AHL club rosters and write them to `output_path`.

    Returns dict with summary: `{'ok': True, 'teams': int, 'players': int, 'path': str}`.
    """
    out_file = output_path or DEFAULT_OUTPUT

    # 1. Fetch bootstrap to get current season ID and active team IDs
    bs_url = f'{BASE_URL}?feed=statviewfeed&view=bootstrap&key={APP_KEY}&client_code={CLIENT_CODE}&site_id=0&league_id=4&lang=en'
    bs = _fetch_feed_json(bs_url, opener=opener)
    season_id = bs.get('current_season_id') or '94'
    teams = [t for t in bs.get('teams', []) if t.get('id') not in (-1, '-1', None)]
    if not teams:
        raise ValueError('No AHL teams returned from bootstrap feed.')

    club_rosters = collections.OrderedDict()

    # 2. Fetch roster for each team
    for t in teams:
        tid = t['id']
        tname = t.get('name', '')
        roster_url = f'{BASE_URL}?feed=statviewfeed&view=roster&key={APP_KEY}&client_code={CLIENT_CODE}&site_id=0&league_id=4&lang=en&season_id={season_id}&team_id={tid}'
        rdata = _fetch_feed_json(roster_url, opener=opener)

        raw_team_name = rdata.get('teamName') or tname
        club_key = map_club_name(raw_team_name)

        plist = []
        for block in rdata.get('roster', []):
            for sec in block.get('sections', []):
                title = sec.get('title')
                if title == 'Team Personnel':
                    continue
                for item in sec.get('data', []):
                    row = item.get('row', {})
                    name = row.get('name', '').strip()
                    pos = row.get('position', '').strip() or ('G' if title == 'Goalies' else 'D' if title == 'Defenders' else 'F')
                    dob = row.get('birthdate', '').strip()
                    if name:
                        if ',' in name:
                            last, first = [x.strip() for x in name.split(',', 1)]
                            full_name = f'{first} {last}'
                        else:
                            full_name = name
                        plist.append((full_name, pos, dob))

        club_rosters[club_key] = plist

    # 3. Format and write to output file
    today = time.strftime('%Y-%m-%d')
    lines = [f'# AHL rosters fetched online from {CLIENT_CODE} feed ({today}). "== Team" then Name|Pos|YYYY-MM-DD\n']
    total_players = 0
    for club, plist in sorted(club_rosters.items()):
        lines.append(f'== {club}\n')
        for name, pos, dob in plist:
            lines.append(f'{name}|{pos}|{dob}\n')
            total_players += 1

    os.makedirs(os.path.dirname(os.path.abspath(out_file)), exist_ok=True)
    # data/ahl_rosters.txt is a git-ignored file that exists only on this PC (CLAUDE.md: never overwrite it):
    # keep the previous version as <file>.prev, and write the new one atomically so a failure cannot leave a half file
    if os.path.isfile(out_file):
        shutil.copyfile(out_file, out_file + '.prev')
    tmp = out_file + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        f.writelines(lines)
    os.replace(tmp, out_file)

    return {
        'ok': True,
        'teams': len(club_rosters),
        'players': total_players,
        'season_id': season_id,
        'path': out_file,
    }


def get_ahl_file_info(output_path=None):
    """Return status and modification date of the AHL rosters file."""
    out_file = output_path or DEFAULT_OUTPUT
    if not os.path.isfile(out_file):
        return {
            'present': False,
            'date': '',
            'mtime': '',
            'teams': 0,
            'players': 0,
            'path': out_file,
        }
    mtime = time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(out_file)))
    mdate = time.strftime('%Y-%m-%d', time.localtime(os.path.getmtime(out_file)))
    teams = 0
    players = 0
    header_date = ''
    try:
        with open(out_file, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                if line.startswith('#'):
                    if not header_date:
                        m = re.search(r'\((\d{4}-\d{2}-\d{2})\)', line)
                        if m:
                            header_date = m.group(1)
                    continue
                if line.startswith('=='):
                    teams += 1
                elif '|' in line:
                    players += 1
    except Exception:
        pass
    return {
        'present': True,
        'date': header_date or mdate,
        'mtime': mtime,
        'teams': teams,
        'players': players,
        'path': out_file,
    }


if __name__ == '__main__':
    print('Fetching AHL rosters online...')
    t0 = time.time()
    try:
        res = fetch_ahl_rosters()
        print(f"Successfully fetched {res['players']} players across {res['teams']} teams in {time.time()-t0:.1f}s.")
        print(f"Saved to: {res['path']}")
    except Exception as e:
        print(f'Error fetching rosters: {e}')
        sys.exit(1)
