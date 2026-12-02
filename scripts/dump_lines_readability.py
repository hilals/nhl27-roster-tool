"""Read-only lines-readability spike: how many teams outside the NHL read as valid lines.

Usage:
    python scripts/dump_lines_readability.py <path to a TEST slot folder, e.g. ...\\RosterCustom5>
        [--teams]        per-team detail for every unreadable team
        [--json OUT]     machine-readable per-league aggregates (for the RC5/RC6 cross-check)

Safety: refuses the Main slot (RosterCustom4); copies the slot to a temp folder and
only reads the copy; never calls save(). The round-trip dry run re-deals each
team's lines in memory on the COPY only - the slot on disk is never written.
Output is team names, slot tags and aggregate counts only (no player names, no
ratings), so it is safe to paste into docs/lines-readability.md.  #51 / plan item 51

Import hygiene: the top level imports stdlib plus game-free project modules
(lineup, slotmap, leagues, leagueteams - all verified import-safe without the
game: tests/synthetic_db.py and tests/test_dump_leagues.py import them in CI).
nhlsave/rostermod are imported inside functions, so importing this module never
needs the game and never runs model.configure(). tool/gui/model.py is NEVER
imported: lineup code only needs a stub object with .d (see StubModel below).
"""
import collections
import json
import os
import re
import shutil
import sys
import tempfile
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'tool'))
sys.path.insert(0, os.path.join(REPO, 'tool', 'gui'))

import lineup          # noqa: E402  the existing lines reader (game-free import)
import slotmap         # noqa: E402  decoded slot columns (game-free import)
from leagues import LEAGUES, league_of  # noqa: E402  team-number registry (issue #7)
import leagueteams     # noqa: E402  Teams-tab counts, cross-checked below (issue #8)

# The game's position codes (gkKW on ubPc) -> position letter. Copied EXACTLY from
# tool/gui/model.py line 133 (POS = {1: 'C', 2: 'LW', 3: 'RW', 4: 'LD', 5: 'RD', 6: 'G'});
# tests/test_dump_lines_readability.py fails if this drifts from that line.
POS = {1: 'C', 2: 'LW', 3: 'RW', 4: 'LD', 5: 'RD', 6: 'G'}

#: expected position per EVF/EVD/goalie slot, derived from the slotmap.MODES slot
#: names ('L1LW' -> LW, 'L1C' -> C, 'P1LD' -> LD: the position follows the L<n>/P<n>
#: line prefix) and the goalie columns (starter/backup -> G).
EXPECT_POS = {}
for _key, _label, _names, _tags in slotmap.MODES:
    if _key in ('EVF', 'EVD'):
        for _n, _t in zip(_names, _tags):
            EXPECT_POS[_t] = re.match(r'^[LP]\d+([A-Z]+)$', _n).group(1)
EXPECT_POS.update({t: 'G' for t in slotmap.G_TAGS})
LINE_TAGS = list(lineup.F_TAGS) + list(lineup.D_TAGS) + list(slotmap.G_TAGS)

#: tag -> (mode, slot index in that mode's tag list); read_all's output lists
#: are ordered exactly like the tag lists (lineup.read_all)
TAG_SLOT = {}
for _mode, _tags in (('EVF', lineup.F_TAGS), ('EVD', lineup.D_TAGS),
                     ('G', lineup.G_TAGS)):
    for _j, _t in enumerate(_tags):
        TAG_SLOT[_t] = (_mode, _j)


class StubModel:
    """lineup code only ever uses m.d (a rostermod.DB); read_all/read_lines/set_all
    never need ratings. summary() is a trap: if a team's write path falls into
    set_all's scratch-slot fallback (the 'rest' loop in lineup.set_all), m.summary
    is called and the dry run reports it as a raise instead of guessing ratings.
    club_name() keeps leagueteams.league_teams() callable (names are not needed)."""

    def __init__(self, d):
        self.d = d

    def summary(self, i):
        raise AssertionError('m.summary needed (stub has no ratings)')

    def club_name(self, t):
        return ''


def holder_bucket(team_number):
    """Aggregate bucket for a player's team number: 'free agent' for 0, the registry
    league key otherwise ('unknown' for the special/non-league bucket)."""
    if team_number == 0:
        return 'free agent'
    lg = league_of(team_number)
    return lg.key if lg is not None else 'unknown'


def classify_row_holder(key, zby_key, wbi2players, team_of, own_number):
    """Classify the occupant of one roster row (pure; made-up data is fine).

    key = the row's XSWT (ZBac key); zby_key = {ZBac key: [player wBIz values]};
    wbi2players = {wBIz: [player indexes]}; team_of = {player index: team number}.
    Returns (kind, occupants) with kind in 'none' (no occupant resolves), 'multi'
    (2+ distinct occupants), 'own' (the single occupant is on this team) or
    'other' (the single occupant is on another team).
    """
    occ = set()
    if key:
        for w in zby_key.get(key, ()):
            occ.update(wbi2players.get(w, ()))
    if not occ:
        return 'none', []
    if len(occ) > 1:
        return 'multi', sorted(occ)
    (p,) = occ
    return ('own', p) if team_of.get(p, 0) == own_number else ('other', p)


def classify_unreadable(n_rows, bad, slot_none=0):
    """Cause labels for a team that does not read as real lines (pure).

    n_rows = block rows on the team; bad = lineup.bad_columns() result ({tag:
    holder count}); slot_none = how many EVF/EVD/G slots are readable at column
    level but held by another team's player or by nobody (only non-zero when the
    columns themselves are readable). 'no roster rows' is the sole cause for empty
    shells; the other labels can combine.
    """
    if n_rows == 0:
        return ['no roster rows']
    out = []
    hidden = set(slotmap.OTHER_TAGS)
    unheld = doubled = 0
    for tag, n in sorted(bad.items()):
        if n == 0:
            if tag not in hidden:
                unheld += 1      # hidden columns held by nobody are tolerated (lineup.bad_columns)
        elif tag in hidden:
            doubled += 1
        else:
            doubled += 1
    if unheld:
        out.append('%d visible column(s) held by nobody' % unheld)
    if doubled:
        out.append('%d column(s) held by 2+ rows (visible or hidden)' % doubled)
    if slot_none:
        out.append('%d EVF/EVD/G slot(s) held by another team or nobody' % slot_none)
    if not out:
        out.append('unreadable: no bad column found (unexpected)')
    return out


def expect_pos(tag):
    """Position letter a slot holder must have for the slot to count as a match."""
    return EXPECT_POS[tag]


def zero_key_rows(d):
    """team0 -> eGlu rows whose XSWT key is a 'player-less' ZBac key: a key that
    at least one ZBac record links with ykFq == 0 (no occupant), including key 0.

    RC5/RC6 hold ~3,200 empty ZBac records (ykFq=0, vfEq=0) and thousands of
    empty rows (XSWT=0), and thousands of players share the empty id wBIz=0, so
    DB.roster_row() on such a player walks the cross product of those two
    buckets - measured at 3.9 s per player on RC5, ~3.5 h for all of them. For a
    wBIz=0 player the original method returns exactly this team's rows, so the
    spike precomputes them once. toWX/dXSB filtering is deliberately not done
    here: roster_row's callers do it (lineup.Team.row_of).
    """
    L, lf, E, ef = d.L, d.lf, d.E, d.ef
    k0 = set()
    for z in range(L.n):
        if d.get(L, lf, z, 'ykFq') == 0:
            k0.add(d.get(L, lf, z, 'vfEq'))
    out = {}
    for r in range(E.n):
        if d.get(E, ef, r, 'XSWT') in k0:
            out.setdefault(d.get(E, ef, r, 'dXSB'), []).append(r)
    return out


def install_roster_row_shim(d, zero_rows):
    """Make d.roster_row() fast for wBIz=0 players (see zero_key_rows) while
    returning exactly the rows the original method would return. w!=0 players
    go through the original method (fast on real saves: ~0.07 s for all of
    them on RC5). In-memory only, on a temp copy of the slot. #51"""
    orig = d.roster_row

    def roster_row(i, team0=None):
        if d.player_get(i, 'wBIz') == 0:
            if team0 is None:
                team0 = d.player_get(i, 'dXSB') - 1
            return list(zero_rows.get(team0, ()))
        return orig(i, team0)

    d.roster_row = roster_row
    return d


def pos_group(pos):
    """Coarse group of a position letter: G / D (LD, RD) / F (everything else)."""
    return 'G' if pos == 'G' else ('D' if pos in ('LD', 'RD') else 'F')


def round_trip(stub, d, team0, lines):
    """In-memory dry run of the write path: re-deal `lines` (as read_lines returned
    them) through lineup.set_all and compare the eGlu record bytes before/after.
    Mutates d's blob (callers pass a throwaway DB over a bytearray: set_all
    writes in place, and an immutable bytes blob would raise TypeError on the
    first write, faking a 'raised' result). Never writes to disk.

    Returns (status, detail): status 'identical' (byte-exact round trip),
    'changed' (writing the same lines still re-dealt something - special-team
    roles or dressed bits), 'none' (set_all refused: a player has no single row
    on the team) or 'raised' (the write path needed something the stub cannot
    give, e.g. m.summary from the scratch-slot fallback; detail = exc type name).
    """
    before = bytes(d.db[d.E.rec0:d.E.end])
    try:
        r = lineup.set_all(stub, team0, lines['F'], lines['D'], lines['G'])
    except Exception as e:  # noqa: BLE001 - the exception TYPE is the measurement
        return 'raised', type(e).__name__
    if r is None:
        return 'none', None
    after = bytes(d.db[d.E.rec0:d.E.end])
    return ('identical' if after == before else 'changed'), None


def load_db(slot_dir):
    """Copy `slot_dir` to a temp folder and open the copy read-only (dump_leagues pattern)."""
    import nhlsave, rostermod
    tmp = tempfile.mkdtemp(prefix='dump_lines_')
    copy = os.path.join(tmp, os.path.basename(os.path.normpath(slot_dir)))
    shutil.copytree(slot_dir, copy)
    return rostermod.DB(nhlsave.Roster(copy).db), tmp


def precompute(d, n_teams):
    """One pass over eGlu / ubPc / ZBac. Returns (stats, holder): per-row occupant
    data plus the player/position lookups the readability pass needs. Only rows
    with toWX > 0 on team numbers 1..n_teams are counted (the same predicate as
    lineup.Team.rows / leagueteams.league_teams)."""
    E, ef, P, L = d.E, d.ef, d.P, d.L
    bits = [f[0] for f in E.fields if f[3] == 1]
    on = bits[66]  # dressed bit: same derivation as leagueteams / model._roster_index
    rows_by_team = collections.defaultdict(list)
    dressed_by_team = collections.defaultdict(int)
    row_key, row_on = {}, {}
    for r in range(E.n):
        t0 = d.get(E, ef, r, 'dXSB')
        if t0 < 0 or t0 >= n_teams or d.get(E, ef, r, 'toWX') <= 0:
            continue
        rows_by_team[t0].append(r)
        if d.get(E, ef, r, on):
            dressed_by_team[t0] += 1
        row_key[r] = d.get(E, ef, r, 'XSWT')
        row_on[r] = d.get(E, ef, r, on)
    row_t0 = {r: t0 for t0, rs in rows_by_team.items() for r in rs}

    players_by_num = collections.defaultdict(list)
    team_of, wbi, wbi2players, pos_code = {}, {}, {}, {}
    wbi0_by_team = collections.Counter()
    for i in range(P.n):
        w = d.player_get(i, 'wBIz')
        team_of[i] = team_of0 = d.player_get(i, 'dXSB')
        wbi[i] = w
        players_by_num[team_of0].append(i)
        pos_code[i] = d.player_get(i, 'gkKW')
        if w:
            wbi2players.setdefault(w, []).append(i)
        else:
            # the empty game id (wBIz = 0) is shared by thousands of players and
            # by the empty ZBac records; it is a 'no occupant' marker, not an id
            # a row can be held through (see zero_key_rows), so it is kept out of
            # wbi2players and only counted here
            wbi0_by_team[team_of0] += 1

    zby_key = {}
    for z in range(L.n):
        k = d.get(L, d.lf, z, 'vfEq')
        if k:
            zby_key.setdefault(k, []).append(d.get(L, d.lf, z, 'ykFq'))

    # occupant anomalies (aggregate only; see the issue): a ZBac key resolving to
    # 2+ rows, a wBIz used by 2+ players, a player holding 2+ real rows on one
    # team. The last is derived from the precomputed key maps (DB.roster_row is
    # O(huge) for wBIz=0 players on real saves, see zero_key_rows).
    k2rows = collections.defaultdict(list)
    for r, k in row_key.items():
        if k:
            k2rows[k].append(r)
    keys_multi = {k: rs for k, rs in k2rows.items() if len(rs) > 1}
    wbi_multi = {w: ps for w, ps in wbi2players.items() if len(ps) > 1}
    rows_by_w = {}  # nonzero wBIz -> {team0: real rows (toWX > 0) its keys hold}
    for k, ws in zby_key.items():
        for w in set(ws):
            if w:
                rows_by_w.setdefault(w, collections.Counter())
    for r, k in row_key.items():
        if k:
            for w in set(zby_key.get(k, ())):
                if w:
                    rows_by_w[w][row_t0[r]] += 1
    players_multi_rows = {}  # player -> their team0 (where they hold 2+ rows)
    for i in range(P.n):
        own = team_of[i] - 1
        c = rows_by_w.get(wbi[i], {})
        if c.get(own, 0) >= 2:
            players_multi_rows[i] = own

    stats = {
        'rows_total': sum(len(v) for v in rows_by_team.values()),
        'dressed_total': sum(dressed_by_team.values()),
        'rows_by_team': rows_by_team, 'dressed_by_team': dressed_by_team,
        'players_by_num': players_by_num,
        'keys_multi': keys_multi, 'wbi_multi': wbi_multi,
        'players_multi_rows': players_multi_rows,
        'wbi0_by_team': dict(wbi0_by_team),
        'zero_rows': zero_key_rows(d),
    }
    holder = {'zby_key': zby_key, 'wbi2players': wbi2players, 'team_of': team_of,
              'pos_code': pos_code, 'row_key': row_key, 'row_on': row_on}
    return stats, holder


def team_holders(stats, holder, t0, number):
    """Per-row occupant breakdown for one team: counts by kind over the team's rows
    plus {bucket: rows} for rows held by other teams (bucket = the holder's league
    key or 'free agent')."""
    rows = stats['rows_by_team'].get(t0, [])
    out = {'own': 0, 'other': 0, 'none': 0, 'multi': 0, 'other_by_bucket': {}}
    if not rows:
        return out
    zby, wbi, team_of = holder['zby_key'], holder['wbi2players'], holder['team_of']
    buckets = collections.Counter()
    for r in rows:
        kind, occ = classify_row_holder(holder['row_key'][r], zby, wbi, team_of, number)
        out[kind] += 1
        if kind == 'other':
            # classify_row_holder returns the single occupant as a bare player id
            # for 'own'/'other' and a list for 'multi'
            buckets[holder_bucket(team_of[occ])] += 1
    out['other_by_bucket'] = dict(buckets)
    return out


def measure_team(stub, d, t0, number, stats, holder):
    """Readability of one team with the EXISTING reader (lineup.read_all; the
    read_lines condition is derived from it with the same predicate as
    lineup.read_lines) plus, for readable teams, the position-match counts and
    the lines themselves (for the round-trip dry run). Read-only.

    Teams with zero block rows skip the reader entirely: with no rows every
    visible column is held 0x, so read_all is guaranteed to return None and the
    cause is 'no roster rows' (this also keeps the scan fast on the ~half of the
    save that is empty shells)."""
    out = {'team0': t0, 'number': number,
           'rows': len(stats['rows_by_team'].get(t0, [])),
           'dressed': stats['dressed_by_team'].get(t0, 0),
           'players': len(stats['players_by_num'].get(number, []))}
    out['holders'] = team_holders(stats, holder, t0, number)
    if out['rows'] == 0:
        out['columns_ok'] = False
        out['lines_ok'] = False
        out['causes'] = ['no roster rows']
        out['bad'] = {}
        out['lines'] = None
        out['pos'] = None
        return out
    a = lineup.read_all(stub, t0)
    out['columns_ok'] = a is not None
    if a is None:
        bad = lineup.bad_columns(lineup.Team(stub, t0))
        out['bad'] = bad
        out['causes'] = classify_unreadable(out['rows'], bad)
        out['lines_ok'] = False
        out['lines'] = None
        out['pos'] = None
        return out
    slot_none = sum(1 for k in ('EVF', 'EVD', 'G') for x in a[k] if x is None)
    out['lines_ok'] = slot_none == 0
    out['lines'] = {'F': a['EVF'], 'D': a['EVD'], 'G': a['G']}
    out['bad'] = {}
    out['cross_slots'] = slot_none
    out['causes'] = classify_unreadable(out['rows'], {}, slot_none) if slot_none else []
    # position match: does each EVF/EVD/G slot hold a player of the slot's position?
    exact = group = tot = unk = 0
    for tag in LINE_TAGS:
        mode, j = TAG_SLOT[tag]
        pi = a[mode][j]
        if pi is None:
            continue
        pos = POS.get(holder['pos_code'][pi], '?')
        exp = EXPECT_POS[tag]
        tot += 1
        if pos == '?':
            unk += 1
            continue                       # unknown position: no group claim
        if pos == exp:
            exact += 1
        if pos_group(pos) == pos_group(exp):
            group += 1
    out['pos'] = {'exact': exact, 'group': group, 'total': tot, 'unknown': unk}
    return out


def aggregate(teams):
    """Per-league table from the per-team measurements (pure over the team dicts)."""
    acc = {}
    for key, lg in LEAGUES.items():
        acc[key] = {'teams': sum(hi - lo + 1 for lo, hi in lg.team_numbers),
                    'active': 0, 'shell': 0, 'teams_with_rows': 0,
                    'teams_with_players': 0, 'rows': 0, 'own_rows': 0,
                    'dressed20': 0, 'readable': 0, 'unreadable': 0,
                    'pos_exact': 0, 'pos_group': 0, 'pos_tot': 0,
                    'causes': collections.Counter(), 'rt': collections.Counter()}
    for t in teams:
        s = acc[league_of(t['number']).key]
        if t['rows'] == 0 and t['players'] == 0:
            s['shell'] += 1
        else:
            s['active'] += 1
        if t['players']:
            s['teams_with_players'] += 1
        if t['rows']:
            s['teams_with_rows'] += 1
            s['rows'] += t['rows']
            s['own_rows'] += t['holders']['own']
            if t['dressed'] == 20:
                s['dressed20'] += 1
            if t['lines_ok']:
                s['readable'] += 1
                if t['pos']:
                    s['pos_exact'] += t['pos']['exact']
                    s['pos_group'] += t['pos']['group']
                    s['pos_tot'] += t['pos']['total']
            else:
                s['unreadable'] += 1
                for c in t['causes']:
                    s['causes'][c] += 1
        s['rt'][t.get('rt', 'skipped')] += 1
    out = {}
    for key, s in acc.items():
        out[key] = {
            'teams': s['teams'], 'active': s['active'], 'shell': s['shell'],
            'teams_with_rows': s['teams_with_rows'],
            'teams_with_players': s['teams_with_players'],
            'rows': s['rows'],
            'own_held_pct': round(100.0 * s['own_rows'] / s['rows'], 1) if s['rows'] else None,
            'readable': s['readable'], 'unreadable': s['unreadable'],
            'dressed20': s['dressed20'],
            'pos_exact_pct': round(100.0 * s['pos_exact'] / s['pos_tot'], 1) if s['pos_tot'] else None,
            'pos_group_pct': round(100.0 * s['pos_group'] / s['pos_tot'], 1) if s['pos_tot'] else None,
            'causes': dict(sorted(s['causes'].items())),
            'round_trip': {st: s['rt'][st] for st in ('identical', 'changed', 'none', 'raised', 'skipped')},
        }
    return out


def sample_for_league(teams, key):
    """The league's largest team (most block rows; ties -> smaller number), or the
    first team of the band when none has rows - one team per league for the
    Teams-tab cross-check in the doc."""
    lg = LEAGUES[key]
    inb = [t for t in teams if lg.has(t['number'])]
    if not inb:
        return None
    return sorted(inb, key=lambda t: (-t['rows'], -t['players'], t['number']))[0]


def cross_check(stub, key, sample):
    """The Teams-tab numbers (leagueteams.league_teams, issue #8) for the sample
    team next to this script's own counts. Same predicates by construction - any
    difference here is a bug in one of the two count paths, not a data property."""
    # NO_RULES: the cross-check compares counts only, and the stub's summary()
    # is a deliberate trap (issue #12 added health checks to league_teams).
    entries = {e['number']: e for e in leagueteams.league_teams(stub, key, leagueteams.NO_RULES)}
    e = entries.get(sample['number'])
    if e is None:
        return None
    return {'number': sample['number'], 'name': sample['name'],
            'list_players': e['players'], 'own_players': sample['players'],
            'list_rows': e['roster_rows'], 'rows': sample['rows'],
            'list_dressed': e['dressed'], 'dressed': sample['dressed'],
            'list_roster': e['roster'],
            'cross_held': sample['holders']['other'],
            'unheld': sample['holders']['none']}


def run(d, slot_label, teams_flag, json_path, t_start):
    K = d.tabs['kOtt']
    n_teams = K.n
    t0_ = time.perf_counter()
    stats, holder = precompute(d, n_teams)
    t_pre = time.perf_counter() - t0_
    # DB.roster_row is quadratic for wBIz=0 players on real saves (see
    # zero_key_rows); answer that case from the precomputed table for the rest
    # of the run. Results are unchanged (the shim returns the same rows).
    install_roster_row_shim(d, stats['zero_rows'])

    names = {}
    for k in range(K.n):
        rec = bytes(d.db[K.rec0 + k * K.rs:K.rec0 + (k + 1) * K.rs])
        runs = re.findall(rb'[ -~]{3,}', rec)
        names[k + 1] = runs[0].decode('latin1') if runs else ''

    stub = StubModel(d)
    t0_ = time.perf_counter()
    teams = []
    for number in range(1, n_teams + 1):
        t = measure_team(stub, d, number - 1, number, stats, holder)
        t['name'] = names[number]
        teams.append(t)
    t_read = time.perf_counter() - t0_

    # round-trip dry run on a FRESH DB over the same bytes: the dry-run stub
    # points at `fresh` (set_all mutates it), and only that DB's bytes are
    # compared before/after. One shared fresh DB is safe because the write path
    # bails before touching rows when it raises / returns None, and different
    # teams touch disjoint eGlu rows.
    # `fresh.db` must be a bytearray: set_all writes the blob in place, so an
    # immutable bytes blob makes its FIRST put raise TypeError and every team
    # would report 'raised' (harness bug found in the #51 review).
    fresh = type(d)(bytearray(d.db))
    assert isinstance(fresh.db, bytearray), 'dry-run DB must be writable'
    install_roster_row_shim(fresh, stats['zero_rows'])
    stub_rt = StubModel(fresh)
    t0_ = time.perf_counter()
    for t in teams:
        if t['lines_ok']:
            st, det = round_trip(stub_rt, fresh, t['team0'], t['lines'])
            t['rt'] = st
            if st == 'raised':
                t['rt_exc'] = det
        else:
            t['rt'] = 'skipped'
    t_rt = time.perf_counter() - t0_

    out = []
    a = out.append
    a('slot=%s  players(ubPc)=%d  roster_rows(eGlu)=%d  teams(kOtt)=%d' %
      (slot_label, d.P.n, d.E.n, n_teams))
    a('counted rows (toWX>0, teams 1..%d): %d, dressed: %d' %
      (n_teams, stats['rows_total'], stats['dressed_total']))
    a('timings: pre-scan %.1fs  readability %.1fs  round-trip dry run %.1fs' %
      (t_pre, t_read, t_rt))
    a('')
    a('== PER-LEAGUE (registry order) ==')
    per = aggregate(teams)
    a('%-16s %6s %6s %7s %7s %9s %8s %9s   round-trip (identical/changed/none/raised)' %
      ('league', 'teams', 'rows', 'readok', 'dress20', 'ownheld%', 'posx%', 'posg%'))
    for key in LEAGUES:
        s = per[key]
        rts = '/'.join(str(s['round_trip'][st]) for st in ('identical', 'changed', 'none', 'raised'))
        a('%-16s %6d %6d %7d %7d %9s %8s %9s   %s' % (
            key, s['teams'], s['rows'], s['readable'], s['dressed20'],
            s['own_held_pct'], s['pos_exact_pct'], s['pos_group_pct'], rts))
    a('')
    a('== UNREADABLE-TEAM CAUSE MIX (label = teams showing that cause) ==')
    for key in LEAGUES:
        if per[key]['causes']:
            a('%-16s %s' % (key, '  '.join('%s=%d' % (c, n) for c, n in per[key]['causes'].items())))
    a('')
    a('== ANOMALIES (aggregate only) ==')
    kb = collections.Counter(holder_bucket(d.get(d.E, d.ef, r, 'dXSB') + 1)
                             for rs in stats['keys_multi'].values() for r in rs)
    a('ZBac key held by 2+ rows: %d keys, %d rows  %s' %
      (len(stats['keys_multi']), sum(len(v) for v in stats['keys_multi'].values()),
       dict(sorted(kb.items())) if kb else 'none'))
    wm = collections.Counter(holder_bucket(holder['team_of'][p])
                             for ps in stats['wbi_multi'].values() for p in ps)
    a('wBIz used by 2+ players: %d ids, %d players  %s' %
      (len(stats['wbi_multi']), sum(len(v) for v in stats['wbi_multi'].values()),
       dict(sorted(wm.items())) if wm else 'none'))
    pm = collections.Counter(holder_bucket(holder['team_of'][p]) for p in stats['players_multi_rows'])
    a('player holding 2+ real rows on one team: %d players  %s' %
      (len(stats['players_multi_rows']), dict(sorted(pm.items())) if pm else 'none'))
    w0 = stats['wbi0_by_team']
    w0_roster = {t: n for t, n in w0.items() if t > 0}
    a('players with empty game id (wBIz=0): %d total, %d on team rosters: %s' %
      (sum(w0.values()), sum(w0_roster.values()), dict(sorted(w0_roster.items())) or 'none'))
    zr = stats['zero_rows']
    a('rows on player-less ZBac keys (ykFq=0, incl. key 0): %d rows on %d team blocks' %
      (sum(len(v) for v in zr.values()), len(zr)))
    a('')
    a('== NATIONAL BLOCK 305-378: who holds the rows ==')
    nat = [t for t in teams if 305 <= t['number'] <= 378 and t['rows']]
    nb = collections.Counter()
    for t in nat:
        nb.update(t['holders']['other_by_bucket'])
    a('rows on national blocks: %d; held by own players: %d; by other: %s; unheld: %d' % (
        sum(t['rows'] for t in nat), sum(t['holders']['own'] for t in nat),
        dict(sorted(nb.items(), key=lambda x: -x[1])), sum(t['holders']['none'] for t in nat)))
    a('readable national teams: %d of %d with rows' %
      (sum(1 for t in nat if t['lines_ok']), len(nat)))
    a('')
    a('== TEAMS-TAB CROSS-CHECK (one team per league; list = leagueteams.league_teams) ==')
    for key in [k for k in LEAGUES if k != 'unknown']:
        s = sample_for_league(teams, key)
        c = cross_check(stub, key, s) if s else None
        if c is None:
            a('%-16s no team with rows or players in the band' % key)
            continue
        a('%-16s n=%-4d %-18s players %d/%d  rows %d/%d  dressed %d/%d  '
          'list-roster %d  cross-held %d  unheld %d' % (
              key, c['number'], c['name'][:18], c['list_players'], c['own_players'],
              c['list_rows'], c['rows'], c['list_dressed'], c['dressed'],
              c['list_roster'], c['cross_held'], c['unheld']))
    a('')
    if teams_flag:
        a('== UNREADABLE TEAMS (per-team detail) ==')
        for t in teams:
            if t['lines_ok']:
                continue
            h = t['holders']
            ob = ' '.join('%s=%d' % (b, n) for b, n in sorted(h['other_by_bucket'].items()))
            bad = ' '.join('%s:%d' % (tg, n) for tg, n in sorted(t['bad'].items())) if t['bad'] else ''
            a('n=%-4d %-18s rows=%-3d dressed=%-3d players=%-3d '
              'holders own=%d other=%d none=%d multi=%d [%s]  %s  %s' % (
                  t['number'], t['name'][:18], t['rows'], t['dressed'], t['players'],
                  h['own'], h['other'], h['none'], h['multi'], ob,
                  ' | '.join(t['causes']), bad))
    total = time.perf_counter() - t_start
    a('')
    a('total scan time: %.1fs (issue #11 wants a full-league check under 10 s)' % total)
    if json_path:
        json.dump({
            'slot': slot_label, 'players': d.P.n, 'rows': d.E.n, 'teams': n_teams,
            'timings': {'prescan': t_pre, 'readability': t_read, 'round_trip': t_rt, 'total': total},
            'leagues': per,
            'anomalies': {'keys_multi': len(stats['keys_multi']),
                          'wbi_multi': len(stats['wbi_multi']),
                          'players_multi_rows': len(stats['players_multi_rows']),
                          'wbi0_total': sum(stats['wbi0_by_team'].values()),
                          'wbi0_rostered': {str(t): n for t, n in stats['wbi0_by_team'].items()
                                            if t > 0},
                          'zero_key_rows': {str(t): len(v) for t, v in stats['zero_rows'].items()}},
            'national': {'rows': sum(t['rows'] for t in nat),
                         'readable': sum(1 for t in nat if t['lines_ok']),
                         'with_rows': len(nat),
                         'other_by_bucket': dict(nb)},
            'teams': [{k: t[k] for k in ('number', 'name', 'rows', 'dressed', 'players',
                                         'lines_ok', 'columns_ok', 'causes', 'pos', 'rt')}
                      | {'holders': t['holders'], 'cross_slots': t.get('cross_slots', 0),
                         'rt_exc': t.get('rt_exc')}
                      for t in teams],
        }, open(json_path, 'w'), indent=1, ensure_ascii=False)
        a('wrote %s' % json_path)
    print('\n'.join(out))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if not args:
        sys.exit(__doc__)
    t_start = time.perf_counter()
    slot = os.path.realpath(args[0])
    if 'rostercustom4' in slot.lower():
        sys.exit('Refusing to open the Main slot (RosterCustom4).')
    missing = [f for f in ('DATA', 'INDEX', 'NAME') if not os.path.isfile(os.path.join(slot, f))]
    if missing:
        sys.exit('not a save slot folder (missing %s): %s' % (', '.join(missing), slot))
    d, tmp = load_db(slot)
    try:
        run(d, os.path.basename(slot), '--teams' in sys.argv,
            sys.argv[sys.argv.index('--json') + 1] if '--json' in sys.argv else None, t_start)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
