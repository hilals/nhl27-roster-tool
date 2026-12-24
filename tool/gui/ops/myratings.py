"""My ratings list (issue 14): the player cards you choose to keep, saved on your own computer in data/my_ratings.json,
so you can put them back on any roster, also on a fresh roster from EA that would otherwise wipe your hand edits.

A card is the whole rating side of a player: overall, role, potential, shot bias, X-Factors and every attribute. Overall alone is
not enough, because the game does not recalculate overall from the attributes: a player with only his overall restored
would look right on the card but play like his old ratings.

A player is found again by his name (accents, case and punctuation ignored) and birth year, within one year, the same
rule the NHL sync uses (issue 12), and must be the same kind (goalie or skater). Nothing here runs on its own: Remember,
Forget and Apply are the user's actions, and syncs still never change ratings (docs/ratings-policy.md, Part A). The file
is the user's own data: never committed (scripts/check_data_hygiene.py) and never part of a shared package.
"""
import json, os, time
from .common import TOOL

PATH = os.path.join(TOOL, '..', 'data', 'my_ratings.json')
VERSION = 1


def _norm(s):
    from dfo_match import norm
    return norm(s)


def key(name, born):
    return '%s|%s' % (_norm(name), born)


# ---------------------------------------------------------------- the file

def load(path=None):
    """{key: entry}. A missing file is an empty list; a damaged one raises with a plain message."""
    path = path or PATH
    if not os.path.isfile(path):
        return {}
    try:
        data = json.load(open(path, encoding='utf8'))
    except (OSError, ValueError) as e:
        raise ValueError('data/my_ratings.json could not be read (%s). Fix or remove the file; the editor never '
                         'changes it except through Remember and Forget.' % e)
    return {key(e['name'], e['born']): e for e in data.get('players', []) if e.get('name') and e.get('born')}


def _write(entries, path=None):
    path = path or PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = {'version': VERSION, 'about': 'Your own player cards, kept by the NHL 27 Roster Editor (My ratings). '
                                         'Local to this computer; never shared.',
            'players': sorted(entries.values(), key=lambda e: (e['name'].split()[-1].lower(), e['name'].lower()))}
    tmp = path + '.new'
    with open(tmp, 'w', encoding='utf8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


# ---------------------------------------------------------------- cards

def _born(m, i):
    return m.d.player_get(i, 'qFnd') + 1900


def card(m, i):
    """The entry Remember saves for player i: his whole current card."""
    p = m.detail(i)
    return {'name': ('%s %s' % (p['first'], p['last'])).strip(), 'born': _born(m, i), 'kind': p['kind'], 'pos': p['pos'],
            'team': p.get('team') or p.get('club') or '', 'ovr': p['ovr'], 'role': p['role'], 'pot': p['pot'],
            'xf': [{'code': a['code'], 'level': a['level']} for a in p.get('xf', [])] if p.get('xf_supported') else None,
            **({'shotBias': p['shotBias']} if 'shotBias' in p else {}),
            'attrs': dict(p['attrs']), 'saved': time.strftime('%Y-%m-%d')}


def _diff(m, i, e, p=None):
    """Plain-language differences between player i's card and entry e: ['overall 80 → 86', ...]. `p` is his detail
    dict when the caller has it (Model.detail itself asks, so it passes its own)."""
    p = p if p is not None else m.detail(i); out = []
    if p['ovr'] != e['ovr']: out.append('overall %d → %d' % (p['ovr'], e['ovr']))
    if p['pot'] != e['pot']: out.append('potential %s → %s' % (p['pot'], e['pot']))
    if p['role'] != e['role']:
        lab = p['role_labels']
        out.append('role %s → %s' % (lab.get(p['role'], p['role']), lab.get(e['role'], e['role'])))
    if 'shotBias' in e and 'shotBias' in p and p['shotBias'] != e['shotBias']:      # entries remembered before shot bias have none
        out.append('shot bias %d → %d' % (p['shotBias'], e['shotBias']))
    n = sum(1 for k, v in e['attrs'].items() if k in p['attrs'] and p['attrs'][k] != v)
    if n: out.append('%d attribute%s' % (n, '' if n == 1 else 's'))
    if e.get('xf') is not None and p.get('xf_supported'):
        have = sorted((a['code'], a['level']) for a in p['xf']); want = sorted((a['code'], a['level']) for a in e['xf'])
        if have != want: out.append('X-Factors')
    return out


def _index(m):
    """{normalised name: [player ids]} of every named player."""
    by = {}
    for i in range(m.d.P.n):
        f, l = m.names[i]
        if l: by.setdefault(_norm(f + ' ' + l), []).append(i)
    return by


def find(m, e, by=None):
    """-> (player id, None) or (None, reason). Same name, born within a year, same kind; the exact year wins a tie."""
    by = by if by is not None else _index(m)
    cands = [i for i in by.get(_norm(e['name']), []) if abs(_born(m, i) - e['born']) <= 1 and m.rows(i)[0] == e['kind']]
    if len(cands) > 1:
        exact = [i for i in cands if _born(m, i) == e['born']]
        cands = exact if exact else cands
    if not cands:
        return None, 'not in this roster'
    if len(cands) > 1:
        return None, 'more than one player in this roster has that name and age'
    return cands[0], None


# ---------------------------------------------------------------- actions

def remember(m, i, path=None):
    """Save player i's current card in the list (replaces his older entry). -> the entry."""
    if not m.rows(i)[0]: raise ValueError('this player has no rating card to remember')
    entries = load(path); e = card(m, i)
    entries[key(e['name'], e['born'])] = e
    _write(entries, path)
    return e


def forget(m=None, i=None, k=None, path=None):
    """Remove an entry, by player id or by key. -> True if one was removed."""
    entries = load(path)
    if k is None:
        k = key(('%s %s' % m.names[i]).strip(), _born(m, i))
    if k not in entries: return False
    del entries[k]; _write(entries, path)
    return True


def status(m, i, path=None, card=None):
    """For the player page: None when he is not in the list, else {'key', 'saved', 'same', 'diff'}. `card` is his
    detail dict (Model.detail passes the one it is building)."""
    try: entries = load(path)
    except ValueError: return None
    k = key(('%s %s' % m.names[i]).strip(), _born(m, i))
    e = entries.get(k)
    if e is None or e.get('kind') != m.rows(i)[0]:
        return None
    d = _diff(m, i, e, card)
    return {'key': k, 'saved': e.get('saved', ''), 'same': not d, 'diff': d}


def preview(m, path=None):
    """Every entry compared with the open roster -> {'rows': [...], 'counts': {...}}. Each row: key, name, born, team,
    saved, and 'state': 'differs' (with 'diff' and 'id'), 'same' (with 'id') or 'missing' (with 'reason')."""
    entries = load(path); by = _index(m); rows = []
    for k, e in entries.items():
        i, why = find(m, e, by)
        r = {'key': k, 'name': e['name'], 'born': e['born'], 'saved': e.get('saved', ''), 'team': e.get('team', '')}
        if i is None:
            r.update(state='missing', reason=why)
        else:
            s = m.summary(i); d = _diff(m, i, e)
            r.update(id=i, team=s.get('team') or s.get('club') or 'free agent', state='differs' if d else 'same', diff=d)
        rows.append(r)
    rows.sort(key=lambda r: ({'differs': 0, 'missing': 1, 'same': 2}[r['state']], r['name'].split()[-1].lower()))
    counts = {s: sum(1 for r in rows if r['state'] == s) for s in ('differs', 'same', 'missing')}
    return {'rows': rows, 'counts': counts, 'path': 'data/my_ratings.json'}


def _put(m, i, e):
    """Write entry e's card on player i through the normal editor path (validated, journaled, undoable)."""
    p = m.detail(i)
    ch = {'ovr': e['ovr'], 'pot': e['pot'], 'attrs': {k: v for k, v in e['attrs'].items() if k in p['attrs']}}
    if e['role'] in p['role_labels'] or str(e['role']) in p['role_labels']:
        ch['role'] = e['role']
    if 'shotBias' in e and 'shotBias' in p:
        ch['shotBias'] = e['shotBias']
    if e.get('xf') is not None and p.get('xf_supported'):
        ch['xf'] = e['xf']
    return m.edit(i, ch)


def apply(m, keys, path=None):
    """Put the cards of the given entries back on the open roster. -> {'applied', 'lines', 'failed'}. Nothing is saved."""
    entries = load(path); by = _index(m); log = []; failed = []; n = 0
    for k in keys:
        e = entries.get(k)
        if e is None: failed.append('%s: no longer in your list' % k); continue
        i, why = find(m, e, by)
        if i is None: failed.append('%s: %s' % (e['name'], why)); continue
        d = _diff(m, i, e)
        if not d: continue
        try: _put(m, i, e)
        except ValueError as ex: failed.append('%s: %s' % (e['name'], ex)); continue
        n += 1; log.append('%s: %s.' % (e['name'], ', '.join(d)))
    return {'applied': n, 'lines': log, 'failed': failed}


def apply_new(m, i, path=None):
    """A player a sync just created: if he is in the list, he gets his card from it. -> a note for the log, or ''."""
    try: entries = load(path)
    except ValueError: return ''
    e = entries.get(key(('%s %s' % m.names[i]).strip(), _born(m, i)))
    if e is None or e.get('kind') != m.rows(i)[0]:
        return ''
    try: _put(m, i, e)
    except ValueError: return ''
    return ' Card from your ratings list (overall %d).' % e['ovr']
