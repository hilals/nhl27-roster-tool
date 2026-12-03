"""Check for a newer release on the GitHub releases page (issue #32).

The tool's one network call for updates. It runs when the user presses
"Check for updates" on the Help page, and - unless they switch it off there -
once a day when the editor page opens, to show an "update available" notice.
Nothing is downloaded or installed. It reads only this repo's releases API and
sends nothing.
"""
import json, urllib.request

import version

REPO = 'hilals/nhl27-roster-tool'
LATEST_API = 'https://api.github.com/repos/%s/releases/latest' % REPO
RELEASES_PAGE = 'https://github.com/%s/releases' % REPO
TIMEOUT = 8


def parse_v(s):
    """'2026.11' or 'v2026.12.1' -> (2026, 11, 0). Raises ValueError on junk."""
    out = []
    for p in str(s).lstrip('vV').strip().split('.'):
        p = p.split('-')[0].split('+')[0]
        if not p.isdigit():
            raise ValueError('cannot parse version %r' % (s,))
        out.append(int(p))
    while len(out) < 3:
        out.append(0)
    return tuple(out)


def needs_update(current, latest):
    """True when the latest release tag is newer than this copy's version."""
    return parse_v(latest) > parse_v(current)


def check(timeout=TIMEOUT):
    """Read the GitHub releases page (its JSON API) for this repo.

    Returns {'latest', 'name', 'url', 'assets', 'update'}. Raises on any
    network or parse problem - the route turns that into a friendly offline
    message instead of an error page.
    """
    req = urllib.request.Request(
        LATEST_API,
        headers={'User-Agent': 'nhl-24-roster-editor/' + version.__version__,
                 'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    tag = str(d.get('tag_name') or '')
    return {
        'latest': tag,
        'name': str(d.get('name') or tag),
        'url': str(d.get('html_url') or RELEASES_PAGE),
        'assets': [{'name': a.get('name'), 'url': a.get('browser_download_url'), 'size': a.get('size')}
                   for a in d.get('assets', []) if a.get('name')],
        'update': bool(tag) and needs_update(version.__version__, tag),
    }
