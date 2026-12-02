"""League-wide lines check and per-team repair (issue #11, plan item 11).

lines_check(league_key) scans every team of a league in one pass and lists,
per team, the line problems the tool can see from the roster rows: a
missing goalie on the lines, too few / too many dressed players against
the league's roster rules (issue #12), players on lines who are no longer
on the team or dress undressed, the same player in two or more line slots
(the same rule the #10 lines editor checks before it saves), empty roster
rows, slot columns not in a readable state, and team players without a
roster row. Rule-less leagues (classic, national, chel, circuit,
circuit_9, unknown) run only the info checks: no dressed-count problems
are reported and no team offers an auto-repair.

lines_repair_preview / lines_repair fix one team with the #10 ovr/position
auto-fill (12 forwards / 6 defencemen / 2 goalies, best overall first):
the preview shows the current lines, the lines the repair would set and
the problems they fix; the apply writes them through the same set_lines
path the lines editor uses, so its pre-save checks (counts, duplicates,
position groups, the post-write slot-column check) run as well. A deal
that cannot be written - too few players with rows, or a picked player
whose rows cannot be resolved to one each (the duplicated-row layout) -
is reported in the preview's apply_error and refused by the apply. In
the server context the write is one journal entry (issue #23); a caller
without a journal gets an in-memory backup of the save bytes in the
result instead.
"""
import lineup
import leagues
import slotmap
from .lines import lines_state, set_lines, resolve_team

#: issue kinds a lines re-deal can fix (the rest are info only)
REPAIRABLE = ('missing_goalie', 'dressed_skaters', 'dressed_goalies',
              'left_team', 'undressed', 'duplicate')

def _issue(kind, message, slots=None):
    """One problem: kind (REPAIRABLE or info), a plain-words message and, when it is about line spots, their names."""
    out = {'kind': kind, 'message': message}
    if slots: out['slots'] = list(slots)
    return out

def _name(m, i):
    s = m.summary(i)
    return s['first'] + ' ' + s['last']

def _and(names):
    names = list(names)
    return names[0] if len(names) == 1 else ', '.join(names[:-1]) + ' and ' + names[-1]

def _advice(issues, offered, editable):
    """What the user can do about a team's problems, in one sentence."""
    if not issues: return ''
    kinds = {i['kind'] for i in issues}
    if 'unreadable' in kinds:
        return ("The editor can't repair this team: its line spots are mixed up, so its lines can't be read or set "
                "(setting its lines by hand or from Daily Faceoff is refused too).")
    if offered:
        s = 'Repair lines re-deals the lines with the best players on the team by overall and position.'
        if 'norow' in kinds:
            s += ' It does not give a roster spot to a player who has none.'
        return s
    if not editable:
        return 'Info only: this league has no roster rules, so there is no automatic repair.'
    return 'Info only: re-dealing the lines would not change this.'

def _scan(d, band0):
    """One pass over the save: (players_by_team, rows_by_team) for the team
    blocks in `band0` (team0 values). Each row entry is
    (row index, occupant player id or None, dressed bit, {slot tag: 0|1}) -
    the whole eGlu record is read once as one integer and every column is
    shifted out of it, which keeps a full-league scan well under the 10 s
    budget (issue #11). ZBac maps a roster-row key (vfEq) to a player
    (ykFq); the first ZBac row for a key wins, like the maps the line
    code builds."""
    E = d.E; ef = d.ef
    L = d.L
    k2w = {}
    for z in range(L.n):
        k2w.setdefault(d.get(L, d.lf, z, 'vfEq'), d.get(L, d.lf, z, 'ykFq'))
    w2p = {d.player_get(i, 'wBIz'): i for i in range(d.P.n)}
    players_by = {}
    for i in range(d.P.n):
        t = d.player_get(i, 'dXSB')
        if t - 1 in band0:
            players_by.setdefault(t - 1, []).append(i)
    on = [f[0] for f in E.fields if f[3] == 1][66]
    spec = {t: (ef[t][2], ef[t][3]) for t in lineup.ALL_TAGS}
    spec[on] = (ef[on][2], 1)
    dxb, towx, xswt = ef['dXSB'][2], ef['toWX'][2], ef['XSWT'][2]
    dxw, towxw, xswtw = ef['dXSB'][3], ef['toWX'][3], ef['XSWT'][3]
    rows_by = {}
    db, recs = d.db, E.rs
    for r in range(E.n):
        base = E.rec0 + r * recs
        rec = int.from_bytes(db[base:base + recs], 'little')
        t = (rec >> dxb) & ((1 << dxw) - 1)
        if t not in band0:
            continue
        if not ((rec >> towx) & ((1 << towxw) - 1)):
            continue
        k = (rec >> xswt) & ((1 << xswtw) - 1)
        occ = w2p.get(k2w.get(k))      # key 0 is a real key (in RC0/RC1 it is Jordan Staal's, player 0), not "no player"
        flags = {tg: (rec >> fo) & ((1 << w) - 1) for tg, (fo, w) in spec.items()}
        rows_by.setdefault(t, []).append((r, occ, flags[on], flags))
    return players_by, rows_by

def _check_team(m, t0, rules, players, rows):
    """One team's line problems: (issues, repair_offered). `rules` = the
    league's RosterRules, or None for a rule-less league (the rule checks
    are skipped and no auto-repair is ever offered). When the slot columns
    are not in a readable state the slot-based checks are skipped: their
    answers would be noise on a broken layout."""
    d = m.d
    hidden = set(slotmap.OTHER_TAGS)
    held_rows = {}
    for r, occ, dressed, flags in rows:
        for tg, v in flags.items():
            if v:
                held_rows.setdefault(tg, []).append(r)
    held = {tg: len(rs) for tg, rs in held_rows.items()}
    # same rule as lineup.bad_columns: a visible column must be held by exactly
    # one row (zero holders counts as unreadable); the hidden OTHER_TAGS may be
    # held by nobody but not by several rows.
    bad = {b: held.get(b, 0) for b in lineup.ALL_TAGS
           if held.get(b, 0) != 1 and not (b in hidden and b not in held)}
    issues = []
    if bad:
        occ_of = {r: occ for r, occ, dressed, flags in rows}
        who = lambda r: _name(m, occ_of[r]) if occ_of.get(r) is not None else None
        for msg, slots in lineup.describe_bad({b: held_rows.get(b, []) for b in bad}, who):
            issues.append(_issue('unreadable', msg, slots))
    else:
        # readable layout: every even-strength slot column is held by exactly one row
        left, undr, slots_of = {}, {}, {}
        dressed_g = False
        for r, occ, dressed, flags in rows:
            for tg in lineup.F_TAGS + lineup.D_TAGS + list(lineup.G_TAGS):
                if not flags[tg]:
                    continue
                if occ is None:
                    continue
                if d.player_get(occ, 'dXSB') != t0 + 1:
                    left.setdefault(occ, _name(m, occ))
                elif not dressed:
                    undr.setdefault(occ, _name(m, occ))
                else:
                    slots_of[occ] = slots_of.get(occ, 0) + 1
                    if tg in lineup.G_TAGS:
                        dressed_g = True
        if left:
            issues.append(_issue('left_team', 'Still on the lines although no longer on the team: ' + _and(left.values()) + '.'))
        if undr:
            issues.append(_issue('undressed', 'On a line but not dressed for games: ' + _and(undr.values()) + '.'))
        dups = sorted(i for i, c in slots_of.items() if c > 1)
        if dups:
            issues.append(_issue('duplicate', 'In two or more even-strength line spots at once: ' +
                                 _and(_name(m, i) for i in dups) + '.'))
        rowed = {occ for r, occ, dressed, flags in rows if occ is not None and d.player_get(occ, 'dXSB') == t0 + 1}
        goalies = [i for i in players if i in rowed and m.summary(i)['pos'] == 'G']
        if goalies and not dressed_g:
            issues.append(_issue('missing_goalie', 'No goalie is on the lines. Goalies on the roster: ' + _and(_name(m, i) for i in goalies) + '.'))
    if rules is not None:
        # the one-bit index 66 stays meaningful even on an unreadable layout
        dsk = dg = 0
        seen = set()
        for r, occ, dressed, flags in rows:
            if not dressed or occ is None or occ in seen:
                continue
            if d.player_get(occ, 'dXSB') != t0 + 1:
                continue
            seen.add(occ)
            if m.summary(occ)['pos'] == 'G':
                dg += 1
            else:
                dsk += 1
        if rules.dressed_skaters is not None and dsk != rules.dressed_skaters:
            issues.append(_issue('dressed_skaters', _rule_msg(rules, dsk, rules.dressed_skaters, 'skaters')))
        if rules.dressed_goalies is not None and dg != rules.dressed_goalies:
            issues.append(_issue('dressed_goalies', _rule_msg(rules, dg, rules.dressed_goalies, 'goalies')))
        rowed = {occ for r, occ, dressed, flags in rows if occ is not None and d.player_get(occ, 'dXSB') == t0 + 1}
        norow = [i for i in players if i not in rowed]
        if norow:
            one = len(norow) == 1
            issues.append(_issue('norow', '%s %s on the team but %s no roster spot, so %s be dressed for games.'
                                 % (_and(_name(m, i) for i in norow), 'is' if one else 'are', 'has' if one else 'have',
                                    "he can't" if one else "they can't")))
        _empty(issues, rows)
    else:
        _empty(issues, rows)
    offered = rules is not None and not bad and any(i['kind'] in REPAIRABLE for i in issues)
    return issues, offered

def _empty(issues, rows):
    empty = sum(1 for r, occ, dressed, flags in rows if occ is None)
    if empty:
        issues.append(_issue('empty_rows', '1 roster spot is empty (no player on it).' if empty == 1
                             else '%d roster spots are empty (no player on them).' % empty))

def _rule_msg(rules, actual, wanted, word):
    rule = '' if rules is leagues.NHL_ROSTER_RULES else ' (%s rule)' % rules.name
    return '%d %s dressed for games, but a team needs %d%s.' % (actual, word, wanted, rule)

def lines_check(m, league_key):
    """Every team of `league_key` with line rows or players, and the
    problems found on it (issue #11). Rule-less leagues (classic, national,
    chel, circuit, circuit_9, unknown) get the info-only checks: no
    dressed-count problems are reported and no team offers a repair. A
    team number in the band with neither players nor rows cannot have
    lines, so it does not appear in the report."""
    if league_key not in leagues.LEAGUES:
        raise ValueError('unknown league key %r; known keys: %s' % (league_key, ', '.join(leagues.LEAGUES)))
    lg = leagues.LEAGUES[league_key]
    rules = lg.roster_rules
    band0 = set()
    for lo, hi in lg.team_numbers:
        band0.update(range(lo - 1, hi))
    players_by, rows_by = _scan(m.d, band0)
    out = []
    for t0 in sorted(set(players_by) | set(rows_by)):
        issues, offered = _check_team(m, t0, rules, players_by.get(t0, ()), rows_by.get(t0, ()))
        out.append({'team': str(t0 + 1), 'number': t0 + 1, 'name': m.club_name(t0 + 1),
                    'issues': issues, 'repair_offered': offered, 'ok': not issues,
                    'advice': _advice(issues, offered, rules is not None)})
    return {'league': league_key, 'league_name': lg.name, 'line_editable': rules is not None,
            'teams': out, 'teams_checked': len(out),
            'with_issues': sum(1 for t in out if t['issues'])}

def _dealt(m, number, st):
    """The #10 auto-fill with one guard added for the repair (issue #11): a
    player who is on a line but no longer on the team (left_team) is dropped
    from the deal and his slot goes to the best player of the team, in the
    same dressed-first / ovr order the #10 guess uses. For a team whose line
    occupants are all its own players this returns the #10 auto-fill
    unchanged, so the repair and the editor's Auto-fill agree everywhere
    except where the editor could not fix the problem on its own. `number`
    is the team number (dXSB value = team0 + 1)."""
    have = lambda i: m.d.player_get(i, 'dXSB') == number
    picked = {x for k in ('F', 'D', 'G') for x in st['auto'][k] if x is not None and have(x)}
    out = {}
    for g, k in (('F', 'F'), ('D', 'D'), ('G', 'G')):
        slots = st['auto'][k]
        lst = [x for x in slots if x is not None and have(x)]
        bench = sorted((p for p in st['players']
                        if p['group'] == g and have(p['id']) and p['id'] not in picked),
                       key=lambda p: (not p['dressed'], -p.get('ovr', 0)))
        out[k] = (lst + [p['id'] for p in bench] + [None] * len(slots))[:len(slots)]
    return out

def _rowless(m, t0, ids):
    """Dealt players who hold no unique active roster row of the team - the
    condition lineup.set_all needs, it resolves every picked player to a
    single row before it can re-deal. A player who holds two rows (the
    duplicate-row layout a 'duplicate' check found) or none ('norow')
    cannot be re-dealt until the roster rows themselves are fixed
    (issue #11)."""
    tm = lineup.Team(m, t0)
    return [i for i in ids if tm.row_of(i) is None]

def _deal_error(m, t0, st, auto):
    """'' when the auto-fill deal can be written, otherwise the human
    reason it cannot: too few players with rows, or picked players whose
    roster rows cannot be resolved to one row each (issue #11)."""
    ids = auto['F'] + auto['D'] + auto['G']
    if any(x is None for x in ids):
        return 'not enough players with a roster row to fill 12 forwards, 6 defencemen and 2 goalies (this team has too few rows)'
    rowless = _rowless(m, t0, ids)
    if rowless:
        names = {p['id']: p['name'] for p in st['players']}
        return 'the lines cannot be re-dealt until the roster rows are fixed: %s hold no unique roster row' % ', '.join(names[i] for i in rowless)
    return ''

def lines_repair_preview(m, team_id):
    """What lines_repair would do for one team, without writing anything:
    the current problems, the lines as they are now and as the re-deal
    would set them - the #10 ovr/position guess restricted to the team's
    own players, so a player on a line who left the team is dropped and
    replaced by the best available player of the team (issue #11).
    can_apply is false when the team cannot be re-dealt (too few players
    with rows, or a picked player whose rows cannot be resolved - the
    apply_error field then says why) or has nothing the re-deal fixes."""
    t0, lg = resolve_team(team_id)     # read-only leagues are rejected up front
    chk = lines_check(m, lg.key)
    mine = next((t for t in chk['teams'] if t['number'] == t0 + 1), None)
    st = lines_state(m, team_id)       # players + default (the real lines) + auto guess
    auto = _dealt(m, t0 + 1, st)       # the #10 guess, restricted to the team's own players
    error = _deal_error(m, t0, st, auto)
    issues = mine['issues'] if mine else []
    fixes = [i for i in issues if i['kind'] in REPAIRABLE]
    names, pos = {}, {}
    for p in st['players']:
        names[p['id']] = p['name']; pos[p['id']] = p['pos']
    return {'team': t0 + 1, 'name': st.get('name', m.club_name(t0 + 1)), 'league': lg.key,
            'before': st['default'], 'after': auto, 'names': names, 'positions': pos,
            'issues': issues, 'fixes': [i['message'] for i in fixes],
            'can_apply': error == '' and bool(fixes), 'apply_error': error}

def lines_repair(m, team_id):
    """Apply the auto-fill re-deal to one team (issue #11): the same
    team-restricted ovr/position pick as the preview. Before anything is
    written it re-runs the same deal feasibility check the preview shows
    (apply_error), then the #10 set_lines pre-save checks (counts,
    duplicates, position groups, the post-write slot-column check).
    Without a journal (standalone callers) an in-memory backup of the
    save bytes is taken first and returned under 'backup'; server Models
    always carry one, and the server wraps the call in a journal entry
    (issue #23)."""
    t0, lg = resolve_team(team_id)
    st = lines_state(m, team_id)
    auto = _dealt(m, t0 + 1, st)
    error = _deal_error(m, t0, st, auto)
    if error:
        raise ValueError(error)
    backup = None
    if m.d.journal is None:
        backup = bytes(m.d.db)
    msg = set_lines(m, team_id, auto['F'], auto['D'], auto['G'])
    return {'message': msg, 'backup': backup,
            'lines': {'F': [int(x) for x in auto['F']], 'D': [int(x) for x in auto['D']],
                      'G': [int(x) for x in auto['G']]}}


def lines_repair_all(m, league_key='nhl'):
    """Repair all teams in the given league that have repairable line issues."""
    chk = lines_check(m, league_key)
    fixed = []
    failed = []
    for t in chk['teams']:
        if t['issues'] and t['repair_offered']:
            try:
                lines_repair(m, t['number'])
                fixed.append(t['name'] or f"Team #{t['number']}")
            except Exception as e:
                failed.append(f"{t['name'] or t['number']}: {e}")
    msg = (f'Lines repaired on {len(fixed)} team(s): {", ".join(fixed)}.' if fixed else 'Nothing to repair.')
    if failed:
        msg += f' Failed on: {", ".join(failed)}'
    return {'fixed': fixed, 'failed': failed, 'message': msg}
