"""Replace players on national, classic and PWHL teams (issue 23).

These teams' roster rows point at players of other clubs: Team Canada's rows hold NHL players. Every roster row has
its own link record (a ZBac record: the row's key XSWT -> vfEq, and ykFq = the player's game id wBIz). Crosby, for
example, holds five links: Pittsburgh, two Canada teams, an All-Star division team and a tournament team. Replacing
a player on a national team therefore re-points that one row's link record at the new player: his club, his club
roster row and the old player's club and rows stay exactly as they are. The row keeps its dressed state, line spots
and jersey number, so the new player plays where the old one did.

Refused, with the reason, rather than guessed: a row whose key is used by another roster row (leftover rows past the
roster table's record count do not count, see _links) or that does not have
exactly one link record, a new player who is already on the team, who shares his game id with another player, who
has no game id, or who is not the same kind of player (forward / defence / goalie), and the same player picked twice.
On a national team, a player who already holds a spot on another country's national team (any team in the national
band with a different name: senior, junior or women's) is refused too.

Nationality: the player field Lelh (measured on a test slot: on every national team all players share one value, a
different one per country; Canada 0, USA 14, Sweden 69, ...). QvxI is the birthplace (Canadian provinces 0-13, US
states 14-63, then the same country codes; 127 = not known). A team's country is the value most of its players share.
A new player of another nationality is refused. 0 (Canada) is also what a player can carry when nobody set it, so a 0
counts as Canadian only when the birthplace agrees (a province, or not known); otherwise his country is "unclear" and
the change is allowed with a warning.

Junior teams (the World Juniors block, 342-351 on a test slot) are recognised from their players' birth years, and
their pages mark the players who are too old for the next tournament (JUNIOR_YEAR).
"""
import leagues
import leagueteams
import lineup
from .common import G_, _label, _mark

JUNIOR_YEAR = 2027                 # the World Juniors these rosters are for: players born in JUNIOR_YEAR - 20 or later
BORN_FROM = JUNIOR_YEAR - 20       # 2007
JUNIOR_SHARE = 0.9                 # a team is a junior team when this share of its players was born in 2004 or later
NAT_TAG, BIRTH_TAG = 'Lelh', 'QvxI'  # nationality and birthplace (see the module notes)
CANADA = 0
CANADIAN_BIRTH = range(0, 14)      # the provinces and territories
UNKNOWN_BIRTH = 127
TEAM_SHARE = 0.6                   # a team has a country when this share of its players have the same nationality
JUNIOR_BORN = 2004                 # measured: the ten World Juniors teams are 100%, every other national team <= 40%


def born(m, i):
    return m.d.player_get(i, 'qFnd') + 1900


def is_junior(m, ids):
    """True for a junior national team: JUNIOR_SHARE or more of its players born in JUNIOR_BORN or later."""
    ids = list(ids)
    return bool(ids) and sum(1 for i in ids if born(m, i) >= JUNIOR_BORN) / len(ids) >= JUNIOR_SHARE


# Nationality codes (Lelh) measured on a test slot: every player of a country's national teams carries its code.
COUNTRIES = {'Canada': 0, 'USA': 14, 'Austria': 78, 'Belarus': 70, 'China': 103, 'Czechia': 82, 'Denmark': 66,
             'Finland': 67, 'France': 84, 'Germany': 85, 'Great Britain': 83, 'Hungary': 86, 'Italy': 87, 'Japan': 109,
             'Kazakhstan': 72, 'Latvia': 74, 'Norway': 68, 'Poland': 91, 'Russia': 76, 'Slovakia': 95, 'Slovenia': 96,
             'South Korea': 118, 'Sweden': 69, 'Switzerland': 97, 'Ukraine': 77}


def set_country(m, i, code):
    """Give player i a nationality from COUNTRIES. The birthplace follows it: a European is born in his country (as
    the game's own players almost always are), a Canadian or American gets the 'not known' birthplace (the game uses
    provinces and states there), so the country check counts him as Canadian / American without a warning."""
    if code not in COUNTRIES.values():
        raise ValueError('unknown country code %r' % (code,))
    m.d.player_put(i, NAT_TAG, code)
    m.d.player_put(i, BIRTH_TAG, UNKNOWN_BIRTH if code in (0, 14) else code)


def junior_teams(m):
    """The national teams that are junior teams (is_junior), as the Teams-tab list entries of the national league."""
    nat = _national_rows(m)
    return [t for t in m.teams(league='national') if is_junior(m, nat.get(t['number'], []))]


def nationality(m, i):
    """The player's nationality code, or None when it is unclear: a 0 (Canada) whose birthplace is not Canadian,
    or a save without the field."""
    if NAT_TAG not in m.d.pf or BIRTH_TAG not in m.d.pf:
        return None
    v = m.d.player_get(i, NAT_TAG)
    if v == CANADA:
        b = m.d.player_get(i, BIRTH_TAG)
        if b not in CANADIAN_BIRTH and b != UNKNOWN_BIRTH:
            return None
    return v


def _national_rows(m):
    """{national team number: [player ids on its rows]}, in one pass over the roster rows."""
    d = m.d; E = d.E
    k2w, w2p = leagueteams._row_players(d)
    out = {}
    for r in range(E.n):
        if d.get(E, d.ef, r, 'toWX') <= 0:
            continue
        t = d.get(E, d.ef, r, 'dXSB') + 1
        lg = leagues.league_of(t)
        if lg is None or lg.key != 'national':
            continue
        w = k2w.get(d.get(E, d.ef, r, 'XSWT'))
        out.setdefault(t, []).extend(w2p.get(w, ()) if w else ())
    return out


def _team_code(m, ids):
    """The nationality most of these players share (TEAM_SHARE or more of them), else None."""
    codes = [c for c in (nationality(m, i) for i in ids) if c is not None]
    if not codes:
        return None
    c = max(set(codes), key=codes.count)
    return c if codes.count(c) / len(codes) >= TEAM_SHARE else None


def _code_names(m, nat):
    """{nationality code: country name}, from the national teams that have a country."""
    out = {}
    for t, ids in sorted(nat.items()):
        c = _team_code(m, ids)
        if c is not None:
            out.setdefault(c, m.club_name(t))
    return out


def fit(m, number, ids):
    """For the Replace dialog's search list: each player's country and whether he can play for this team
    (True / False, or None when his country is unclear or the team has none)."""
    lg = leagues.league_of(number)
    ids = [i for i in ids if 0 <= i < m.d.P.n]
    if lg is None or lg.key != 'national':
        return {'team_country': None, 'players': {str(i): {'country': None, 'fits': None} for i in ids}}
    nat = _national_rows(m)
    names = _code_names(m, nat)
    tc = _team_code(m, nat.get(number, []))
    out = {}
    for i in ids:
        c = nationality(m, i)
        out[str(i)] = {'country': names.get(c, 'another country') if c is not None else None,
                       'fits': None if c is None or tc is None else c == tc}
    return {'team_country': names.get(tc) if tc is not None else None, 'players': out}


def _team(number):
    lg = leagues.league_of(number)
    if lg is None or not lg.lines_from_rows:
        raise ValueError('players can only be replaced this way on national, classic and PWHL teams')
    return number - 1, lg


def _rows(m, t0):
    """[(row, key, [player ids])] for the team's in-use rows, resolved through the link records."""
    d = m.d; E = d.E
    k2w, w2p = leagueteams._row_players(d)
    out = []
    for r in range(E.n):
        if d.get(E, d.ef, r, 'dXSB') != t0 or d.get(E, d.ef, r, 'toWX') <= 0:
            continue
        k = d.get(E, d.ef, r, 'XSWT')
        w = k2w.get(k)
        out.append((r, k, list(w2p.get(w, ())) if w else []))
    return out


def _abroad(m, number, nat):
    """{player id: names of the other countries whose national teams he is on} (teams named like this one count as
    this country: Canada's senior, junior and women's teams are all Canada)."""
    own = m.club_name(number)
    out = {}
    for t, ids in nat.items():
        name = m.club_name(t)
        if name != own:
            for p in ids:
                out.setdefault(p, set()).add(name)
    return out


def _links(m, key):
    """(roster rows using this key, link records carrying it).

    Only roster rows below eGlu's record count are counted. Past it lie leftover rows, some of which still carry a
    live row's key: on a test slot eGlu counts 10678 of its 19250 records, every in-use row below the count has its
    own link record and a key no other row below the count uses, and all 107 keys shared by two in-use rows come
    from the 571 leftovers past it. One of them (row 19158, "team 759", which does not exist) carries the key of
    Leon Muggli's spot on the Switzerland juniors, so his spot was refused as shared. Whether the rest of the tool
    should ignore eGlu rows past the count is still open (rostermod.DB)."""
    d = m.d; E = d.E; L = d.L
    live = min(E.n, E.rec_cnt)
    rows = [r for r in range(live) if d.get(E, d.ef, r, 'XSWT') == key and d.get(E, d.ef, r, 'toWX') > 0]
    recs = [z for z in range(L.n) if d.get(L, d.lf, z, 'vfEq') == key]
    return rows, recs


def _plan(m, number, pairs):
    """Check every (out, in) pair. -> (t0, lg, [(row, link record, out, in)], [error strings], [warnings])."""
    t0, lg = _team(number)
    d = m.d
    rows = _rows(m, t0)
    on_team = {p for _, _, ps in rows for p in ps}
    abroad, tcode, names = {}, None, {}
    if lg.key == 'national':
        nat = _national_rows(m)
        abroad = _abroad(m, number, nat)
        tcode = _team_code(m, on_team)
        names = _code_names(m, nat)
    team = m.club_name(number)
    plan, errors, warnings, seen_out, seen_in = [], [], [], set(), set()
    if not pairs:
        errors.append('pick at least one player to take off and one to put on')
    for pair in pairs:
        try:
            out, inn = int(pair[0]), int(pair[1])
        except (TypeError, ValueError, IndexError):
            errors.append('each change needs a player to take off and a player to put on'); continue
        if not (0 <= out < d.P.n and 0 <= inn < d.P.n):
            errors.append('unknown player'); continue
        who = '%s -> %s' % (_label(m, out), _label(m, inn))
        if out in seen_out or inn in seen_in:
            errors.append('%s: a player is picked twice' % who); continue
        seen_out.add(out); seen_in.add(inn)
        mine = [(r, k) for r, k, ps in rows if out in ps]
        if len(mine) != 1:
            errors.append('%s: %s is not on this team exactly once' % (who, _label(m, out))); continue
        r, k = mine[0]
        users, recs = _links(m, k)
        if users != [r] or len(recs) != 1:
            errors.append("%s: %s's spot on this team shares its link with another roster spot, so it can't be "
                          "changed safely" % (who, _label(m, out))); continue
        w = d.player_get(inn, 'wBIz')
        if not m.names[inn][1] or w == 0:
            errors.append('%s: %s has no game id, so he cannot hold a roster spot' % (who, _label(m, inn))); continue
        if sum(1 for i in range(d.P.n) if d.player_get(i, 'wBIz') == w) != 1:
            errors.append('%s: %s shares his game id with another player' % (who, _label(m, inn))); continue
        if inn in on_team:
            errors.append('%s: %s is already on this team' % (who, _label(m, inn))); continue
        if inn in abroad:
            errors.append('%s: %s already plays for %s, so he cannot play for %s' % (
                who, _label(m, inn), ' and '.join(sorted(abroad[inn])), team)); continue
        if tcode is not None:
            c = nationality(m, inn)
            if c is None:
                warnings.append("%s: %s's country is unclear in the save (Canadian, but born outside Canada); "
                                "make sure he can play for %s" % (who, _label(m, inn), team))
            elif c != tcode:
                errors.append('%s: %s is from %s, so he cannot play for %s' % (
                    who, _label(m, inn), names.get(c, 'another country'), team)); continue
        if G_(m.summary(out)['pos']) != G_(m.summary(inn)['pos']):
            errors.append('%s: replace a forward with a forward, a defenceman with a defenceman and a goalie with '
                          'a goalie' % who); continue
        plan.append((r, recs[0], out, inn))
    return t0, lg, plan, errors, warnings


def _entry(m, i):
    s = m.summary(i)
    own = m.d.player_get(i, 'dXSB')
    club = leagueteams.TEAM_NAME[own - 1] if 1 <= own <= 32 else (m.club_name(own) if own else 'free agent')
    return {'id': i, 'name': '%s %s' % m.names[i], 'pos': s['pos'], 'ovr': s.get('ovr'), 'born': born(m, i), 'club': club}


def replace_preview(m, number, pairs):
    """What replace() would do, without writing: the swaps, each player's club, and every problem."""
    t0, lg, plan, errors, warnings = _plan(m, number, pairs)
    swaps = []
    d = m.d; on = lineup.Team(m, t0).on
    for r, z, out, inn in plan:
        swaps.append({'out': _entry(m, out), 'in': _entry(m, inn),
                      'dressed': bool(d.get(d.E, d.ef, r, on)),
                      'number': d.get(d.E, d.ef, r, 'sVRt')})
    return {'team': number, 'name': m.club_name(number), 'league': lg.key, 'swaps': swaps, 'errors': errors, 'warnings': warnings,
            'can_apply': bool(swaps) and not errors}


def replace(m, number, pairs):
    """Re-point each (out, in) pair's roster row on this team at the new player. All pairs are checked first; any
    problem refuses the whole change. Afterwards every row must name its new player; on any failure every write is
    put back. Nothing else is written: no club, no other roster row, no line spot."""
    t0, lg, plan, errors, _ = _plan(m, number, pairs)
    if errors:
        raise ValueError('; '.join(errors))
    d = m.d
    j = getattr(d, 'journal', None); mk = j.mark() if j is not None else None
    snap = bytes(d.db) if mk is None else None
    try:
        for r, z, out, inn in plan:
            d.put(d.L, d.lf, z, 'ykFq', d.player_get(inn, 'wBIz'))
        d._maps = None
        after = {r: ps for r, _, ps in _rows(m, t0)}
        for r, z, out, inn in plan:
            if after.get(r) != [inn]:
                raise ValueError('%s did not end up on the team' % _label(m, inn))
    except Exception:
        if mk is not None: j.rollback_to(mk)
        else: d.db[:] = snap
        d._maps = None
        raise
    ids = [x for _, _, out, inn in plan for x in (inn, out)]
    name = m.club_name(number)
    _mark(m, ids, name, ', '.join('%s for %s' % (_label(m, inn), _label(m, out)) for _, _, out, inn in plan))
    return '%s: %s.' % (name, '; '.join('%s in for %s' % (_label(m, inn), _label(m, out)) for _, _, out, inn in plan))
