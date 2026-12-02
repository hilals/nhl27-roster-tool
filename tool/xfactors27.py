"""NHL 27 X-Factors: up to three (ability code, level) pairs per player.

Layout and codes are documented in docs/xfactors-nhl27.md. In short:
- the rating tables (dSvy skaters, mHuy goalies) hold three code/level column
  pairs; the game fills them in SLOTS order and keeps the codes ascending;
- level 1 = Specialist, 2 = All-Star, 3 = Elite;
- skaters hold up to 3 abilities (codes 1-26), goalies 1 (codes 27-31).

The functions take plain get(tag) / put(tag, value) callables so they work on
any row of any table (and on simple dicts in tests).
"""

SLOTS = (('dimw', 'oxwo'), ('LFln', 'XBaQ'), ('nTld', 'iJzI'))   # (code column, level column), fill and display order
LEVELS = {1: 'Specialist', 2: 'All-Star', 3: 'Elite'}
MAX_ABILITIES = {'S': 3, 'G': 1}
CODE_TAGS = tuple(c for c, _ in SLOTS)
LEVEL_TAGS = tuple(lv for _, lv in SLOTS)
ALL_TAGS = CODE_TAGS + LEVEL_TAGS


def supported(fields):
    """True when a rating table's field map has the NHL 27 X-Factor columns."""
    return all(t in fields for t in ALL_TAGS)


def read(get):
    """[{'code', 'level'}] for the filled slots, in slot order."""
    out = []
    for c, lv in SLOTS:
        code = get(c)
        if code:
            out.append({'code': code, 'level': get(lv)})
    return out


def normalise(abilities, kind, catalog):
    """Check a requested ability set and return it as the game stores it.

    abilities: iterable of {'code', 'level'} dicts (or (code, level) pairs);
    entries with code 0 are empty slots and are dropped. kind: 'S' or 'G'.
    catalog: code -> name of the abilities this player type may hold.
    Returns [(code, level), ...] sorted by code. Raises ValueError with a
    message for people."""
    pairs = []
    for a in abilities or ():
        code, level = (a.get('code'), a.get('level')) if isinstance(a, dict) else a
        try:
            code = int(code or 0); level = int(level or 0)
        except (TypeError, ValueError):
            raise ValueError('ability and level must be whole numbers')
        if not code and not level:
            continue
        if not code:
            raise ValueError('a level was set on an empty X-Factor slot; pick an ability or clear the level')
        who = 'goalie' if kind == 'G' else 'skater'
        if code not in catalog:
            raise ValueError('ability code %d is not a known %s ability' % (code, who))
        if level not in LEVELS:
            raise ValueError('%s needs a level: Specialist, All-Star or Elite' % catalog[code])
        pairs.append((code, level))
    codes = [c for c, _ in pairs]
    if len(set(codes)) != len(codes):
        raise ValueError('an ability appears twice')
    limit = MAX_ABILITIES[kind]
    if len(pairs) > limit:
        raise ValueError('%s can hold at most %d X-Factor%s' % ('a goalie' if kind == 'G' else 'a skater', limit, '' if limit == 1 else 's'))
    return sorted(pairs)


def write(put, pairs):
    """Store normalised pairs: filled from the first slot, unused slots cleared to 0/0."""
    pairs = list(pairs)
    for k, (c, lv) in enumerate(SLOTS):
        code, level = pairs[k] if k < len(pairs) else (0, 0)
        put(c, code); put(lv, level)


def label(code, level, catalog):
    name = catalog.get(code, 'Unknown ability (code %d)' % code)
    return '%s (%s)' % (name, LEVELS.get(level, 'level %d' % level))
