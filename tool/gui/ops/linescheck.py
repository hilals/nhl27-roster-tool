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


def _club_team(team_id):
    """resolve_team for the repair tools (Repair lines, Repair line spots): only the club leagues with roster
    rules. Classic, national and PWHL teams have editable lines since issue 22, but their rows hold players of
    other clubs, so the automatic re-deal and the spot repair must keep leaving them alone."""
    t0, lg = resolve_team(team_id)
    if lg.lines_from_rows:
        raise ValueError("teams in %s can't be repaired automatically; edit their lines by hand in the lines window" % lg.name)
    return t0, lg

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

def _advice(issues, offered, editable, spots=None):
    """What the user can do about a team's problems, in one sentence. spots = the Repair line spots plan, if any."""
    if not issues: return ''
    kinds = {i['kind'] for i in issues}
    if 'unreadable' in kinds:
        if spots and spots['ok']:
            return ('Repair line spots fixes this: ' + ' '.join(spots['steps']) +
                    ' After that the lines can be set again (Fix lines, Edit lines, Daily Faceoff).')
        return ("The editor can't repair this team's line spots automatically: " + (spots['reason'] if spots else 'unknown layout') +
                '. Until they are repaired its lines can\'t be set.')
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
    zero = d.zero_rows() if hasattr(d, 'zero_rows') else set()   # in use although toWX is 0 (Granlund's Anaheim row, rostermod)
    spare = {r for r in getattr(d, '_spare_cand', {}) if not d.in_use(r)}   # his leftover second row (rostermod.DB.in_use)
    db, recs = d.db, E.rs
    for r in range(E.n):
        base = E.rec0 + r * recs
        rec = int.from_bytes(db[base:base + recs], 'little')
        t = (rec >> dxb) & ((1 << dxw) - 1)
        if t not in band0:
            continue
        if (not ((rec >> towx) & ((1 << towxw) - 1)) and r not in zero) or r in spare:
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
        _empty(m, issues, rows)
    else:
        _empty(m, issues, rows)
    offered = rules is not None and not bad and any(i['kind'] in REPAIRABLE for i in issues)
    return issues, offered

def _empty(m, issues, rows):
    # a row past the record count that nobody dresses from and that holds no line spot came with EA's roster and does
    # nothing (model.Model._leftover_row): the team page shows it as a note, so it is not a problem here either
    count = getattr(m.d.E, 'rec_cnt', m.d.E.n)
    empty = sum(1 for r, occ, dressed, flags in rows
                if occ is None and not (r >= count and not dressed and not any(flags.get(t) for t in lineup.ALL_TAGS)))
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
        spots = _spot_plan(m, t0) if rules is not None and any(i['kind'] == 'unreadable' for i in issues) else None
        out.append({'team': str(t0 + 1), 'number': t0 + 1, 'name': m.club_name(t0 + 1),
                    'issues': issues, 'repair_offered': offered, 'ok': not issues,
                    'spots_repair': bool(spots and spots['ok']),
                    'advice': _advice(issues, offered, rules is not None, spots)})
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
    t0, lg = _club_team(team_id)       # read-only and row-read leagues are rejected up front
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
    t0, lg = _club_team(team_id)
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


# ---- Repair line spots: a team whose spot columns are mixed up (lineup.bad_columns), so no lineup can be read or set.
# Two shapes are repaired; anything else is refused with the reason (nothing is guessed):
#   - every doubled spot has one roster row in common, and that row's player is not on the team (or the row is empty):
#     that row gives the doubled spots up and leaves the dressed lineup; each spot keeps its other holder.
#     (OTT and UTA in the shipped NHL 27 roster: Rasmus Ekstrom's row, an empty row.)
#   - doubled spots that are a copy of the spots of the team's row whose toWX is 0 (rostermod.DB.zero_rows): Repair line
#     spots before 2026.12.6 made that copy of Granlund's Anaheim spots (it crashed the game), and lines set afterwards
#     may have spread it over several rows. The copy comes off those rows; a row left without a spot leaves the lineup.
#   - the spots nobody holds are one player's set (exactly one even-strength or goalie spot among them): they go to the
#     best player of that position group on the team who has a roster row but no line spot, who is dressed.
#     (No team in the shipped roster: before 2026.12.6 the editor did not see Granlund's row and filled ANA's line 2
#     centre set this way, which doubled it.)
# Only the one-bit spot columns and the dressed bit of those rows are written; no row is moved, added or removed.

def _spot_plan(m, t0):
    """-> {'ok', 'reason', 'steps': [sentence], 'writes': [(row, tag, value)], 'players': [ids]} for team block t0."""
    d = m.d; tm = lineup.Team(m, t0); on = tm.on
    bad = lineup.bad_columns(tm)
    out = {'ok': False, 'reason': '', 'steps': [], 'writes': [], 'players': []}
    if not bad:
        out['reason'] = "this team's line spots are fine; nothing to repair"
        return out
    held = lineup._held(tm); rows = tm.rows()
    who = lineup._row_players(m, rows)
    mine = lambda r: who.get(r) is not None and d.player_get(who[r], 'dXSB') == t0 + 1
    label = lambda r: ('%s %s' % m.names[who[r]]) if who.get(r) is not None else None
    dressed = {r for r in rows if tm.g(r, on)}
    dup = [b for b in lineup.ALL_TAGS if bad.get(b, 1) > 1]
    none = [b for b in lineup.ALL_TAGS if b in bad and bad[b] == 0]
    copies = [(r, tags) for t, r, tags in lineup.zero_row_copies(m) if t == t0]
    if dup and copies and set(dup) <= {b for _, tags in copies for b in tags}:
        # Repair line spots before 2026.12.6 copied the spots of the row whose toWX is 0 (Granlund's Anaheim row) to
        # another row, and lines set afterwards may have spread the copy over several rows. The copy comes off; the zero
        # row keeps its spots (lineup.undo_zero_row_copies does the same when the roster is saved).
        hidden = set(slotmap.OTHER_TAGS)
        z = next((r for r in rows if r in d.zero_rows() and tm.g(r, on)), None)
        zname = label(z) if z is not None and who.get(z) is not None else 'the row whose id is 0'
        for r, tags in copies:
            out['writes'] += [(r, b, 0) for b in tags]
            whose = ('An empty roster row' if who.get(r) is None else
                     "%s's second roster row" % label(r) if who.get(r) == who.get(z) else "%s's roster row" % label(r))
            st = ("%s holds a copy of %d of %s's line spots, left by Repair line spots in an earlier version (it crashes "
                  "games). The repair removes the copy" %(whose, len(tags), zname))
            rest = [b for b in tm.flags(r) if b in lineup.ALL_TAGS and b not in hidden and b not in tags]
            if r in dressed and not rest:
                out['writes'].append((r, on, 0)); dressed.discard(r)
                st += ' and takes that row out of the dressed lineup'
            out['steps'].append(st + '.')
            if who.get(r) is not None: out['players'].append(who[r])
        dup = []
    if dup:
        import collections
        cnt = collections.Counter(r for b in dup for r in held[b])
        common = [r for r, n in cnt.items() if n == len(dup)]       # rows in every doubled pair (two when one set was copied)
        if not common or any(bad[b] != 2 for b in dup):
            out['reason'] = ('the doubled line spots do not all come from one extra roster row, so the editor cannot tell '
                             'which holder of each spot to keep')
            return out
        extra = [r for r in common if not mine(r)]
        if not extra:
            out['reason'] = ('every doubled line spot is also held by %s, who plays for this team, so the editor cannot tell '
                             'whose spots they are' % label(common[0]))
            return out
        if len(extra) > 1:
            out['reason'] = 'the doubled line spots come from more than one extra roster row, so the editor cannot tell which to clear'
            return out
        r0 = extra[0]
        out['writes'] += [(r0, b, 0) for b in dup]
        rest = [b for b in tm.flags(r0) if b in lineup.ALL_TAGS and b not in dup]
        whose = ("%s's roster row (he plays for %s)" % (label(r0), _team_label(m, d.player_get(who[r0], 'dXSB')))
                 if who.get(r0) is not None else 'An empty roster row')
        team = m.club_name(t0 + 1) or 'this team'
        s = '%s has a leftover copy of %d of %s\'s line spots. The repair removes the copy' % (whose, len(dup), team)
        if r0 in dressed and not rest:
            out['writes'].append((r0, on, 0)); dressed.discard(r0)
            s += ' and takes that row out of the dressed lineup'
        s += "; %s's players keep their spots." % team
        out['steps'].append(s)
        if who.get(r0) is not None: out['players'].append(who[r0])
    if none:
        ev = [b for b in none if b in lineup.F_TAGS or b in lineup.D_TAGS or b in lineup.G_TAGS]
        if len(ev) != 1:
            out['reason'] = ('the %d line spots nobody holds are not one player\'s set (%d even-strength or goalie spots among them), '
                             'so the editor cannot tell who should get them' % (len(none), len(ev)))
            return out
        g = 'F' if ev[0] in lineup.F_TAGS else ('D' if ev[0] in lineup.D_TAGS else 'G')
        taken = {r for r, *_ in out['writes']}
        free = [r for r in rows if mine(r) and r not in taken and lineup.group(m.summary(who[r])['pos']) == g
                and not [b for b in tm.flags(r) if b in lineup.ALL_TAGS]]
        if not free:
            out['reason'] = ('nobody holds %s and its %d related spots, and no %s on the team has a roster spot without a line spot '
                             'to take them' % (lineup.slot_name(ev[0]), len(none) - 1, {'F': 'forward', 'D': 'defenceman', 'G': 'goalie'}[g]))
            return out
        r1 = max(free, key=lambda r: m.summary(who[r]).get('ovr', 0))
        s1 = m.summary(who[r1])
        out['writes'] += [(r1, b, 1) for b in none]
        s = 'Give the %d line spots nobody holds (%s and its related spots) to %s (%s %s), who has a roster spot but no line spot' % (
            len(none), lineup.slot_name(ev[0]), label(r1), s1['pos'], s1.get('ovr'))
        if r1 not in dressed:
            out['writes'].append((r1, on, 1)); dressed.add(r1); s += ', and dress him'
        out['steps'].append(s + '.')
        out['players'].append(who[r1])
    if len(dressed) != 20:
        out['reason'] = 'after the repair %d players would be dressed instead of 20' % len(dressed)
        return out
    out['ok'] = True
    return out

def _team_label(m, number):
    """NHL tri code, the club name of any other team, or 'the free agents'."""
    import sync
    if number == 0: return 'the free agents'
    if 1 <= number <= 32: return sync.TEAM_NAME.get(number - 1, 'team %d' % number)
    return m.club_name(number) or 'team %d' % number

def spots_repair_preview(m, team_id):
    """What Repair line spots would do for one team, without writing anything."""
    t0, lg = _club_team(team_id)
    p = _spot_plan(m, t0)
    # the journal can undo writes to rows that existed at load time; Ottawa's and Utah's extra rows lie past the
    # table's record count, so that change can only be cleared with Discard (journal.commit marks it so)
    loaded = getattr(getattr(m.d, 'journal', None), '_loaded', {}).get('eGlu', m.d.E.rec_cnt)
    return {'team': t0 + 1, 'name': m.club_name(t0 + 1), 'can_apply': p['ok'], 'steps': p['steps'],
            'reason': p['reason'], 'changes': len(p['writes']),
            'undoable': all(r < loaded for r, _, _ in p['writes'])}

def spots_repair(m, team_id):
    """Repair one team's mixed-up line spots (see _spot_plan). Writes, then checks that the spots are readable again and
    20 players are dressed; on any failure every write is put back and the reason is raised."""
    t0, lg = _club_team(team_id)
    p = _spot_plan(m, t0)
    if not p['ok']:
        raise ValueError("can't repair the line spots: " + p['reason'])
    tm = lineup.Team(m, t0); d = m.d
    j = getattr(d, 'journal', None); mk = j.mark() if j is not None else None
    snap = bytes(d.db) if mk is None else None
    try:
        for r, tag, v in p['writes']:
            tm.p(r, tag, v)
        d._maps = None
        bad = lineup.check_team(m, t0)
        if bad:
            raise ValueError("the repair didn't leave the line spots in order, so nothing was changed")
    except Exception:
        if mk is not None: j.rollback_to(mk)
        else: d.db[:] = snap
        d._maps = None
        raise
    from .common import _mark
    if p['players']:
        _mark(m, p['players'], 'Spots %s' % (t0 + 1), 'line spots repaired')
    name = m.club_name(t0 + 1) or 'team %d' % (t0 + 1)
    return {'message': 'Line spots of %s repaired: ' % name + ' '.join(p['steps']) + ' Its lines can be set again.',
            'steps': p['steps']}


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
