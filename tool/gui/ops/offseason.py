"""Offseason wizard (issue #28, plan item 28): a guided end-of-season flow for the
open roster. Six OPTIONAL steps, each with a pure preview (reads only, writes
nothing, leaves no journal entry) and an apply (one #23 journal entry via the
server's jop, so one Undo takes exactly one step back; the disk backup happens
in Model.save, the only write path to the save file):

1. age      - age everyone by N years (the qFnd birth year, and oENT on saves
              that have the field); players with no usable birth year are left
              alone; implausible results are listed for review, never blocked
2. retire   - release players over an age threshold (on a team that has roster
              rules and a row there) to the free agents, with the #13 move
              engine's spare-FA row backfill
3. draft    - add the draft class from data/draft_picks.txt (absent file ->
              graceful skip, never a crash); new draftees get the #21 policy
              ratings and NEVER X-Factors
4. assign   - drafted free agents from the recent draft window join their
              drafting team (undrafted / unsigned stay off-team)
5. unsigned - players on a team without a row go to the free agents; free
              agents who still hold roster rows have those rows backfilled
6. fill     - bring every roster-rule league's teams to the #12 RosterRules
              (18 skaters + 2 goalies) with the #11 auto-fill repair; teams the
              repair cannot fill are reported, not forced

WHAT "RETIRED" MEANS IN THIS GAME (the only expression the save has - the full
known / unknown split with the RC6 probe evidence is in docs/offseason.md):
there is no retirement field of any kind. Retired players simply sit in the
free agent pool (dXSB=0, dbBW=0), and the game never culls by age on its own:
the RC6 probe found six 40+ NHL veterans still on rosters (some dressed).
Step 2 "retires" by releasing to that pool, and steps 5/6 only touch teams of
leagues that carry #12 roster rules (the 14 own-held leagues).
"""
import lineup
import leagues
import ratings_policy
from sources.base import SrcPlayer
from dfo_match import norm

from .common import G_, _label, _mark, _spare_fas
from .lines import lines_state
from .linescheck import REPAIRABLE, lines_check, lines_repair, _deal_error, _dealt
from .transfers import move_to, plan_move, _owner_of, _target_name

#: the wizard's steps, in flow order (also the API's step= values)
STEPS = ('age', 'retire', 'draft', 'assign', 'unsigned', 'fill')

#: step 4: only picks from this draft window are acted on. YKzW = year - 1900,
#: so 124 = the 2024 draft; anything older is a veteran's stale draft tag, not
#: the draft class, and shipping a 34-year-old to his 2008 draft team would be
#: wrong. (The picks file the wizard reads covers 2024-26, prospects_apply.py.)
DRAFT_WINDOW_MIN = 124
#: step 4: a drafted player older than this is no longer a draft prospect
DRAFT_MAX_AGE = 23
#: step 3: the league the #21 policy rates created draftees under. They join
#: their drafting NHL club (step 4), so the NHL base applies - not the
#: junior / European club named in the file's league column.
DRAFTEE_LEAGUE = 'nhl'

#: the file's position letters -> the spec positions create_free_agent takes
_POS_SPEC = {'C': 'C', 'L': 'LW', 'R': 'RW', 'LW': 'LW', 'RW': 'RW',
             'LD': 'LD', 'RD': 'RD', 'D': 'LD', 'G': 'G'}


def _pos_spec(pos):
    """The spec position string for a file position letter (unknown letters
    fall back to centre - the least surprising forward)."""
    return _POS_SPEC.get((pos or 'C').upper(), 'C')


def _age_of(d, i):
    """The player's age in the game's era - the same formula as model.Model.age
    (2026 - (qFnd + 1900)). A junk record with qFnd=0 reads as age 126, which
    the previews flag for review instead of inventing a rule for it."""
    return 2026 - (d.player_get(i, 'qFnd') + 1900)


def _rule_leagues():
    """The leagues that carry #12 roster rules (the 14 own-held ones)."""
    return [lg for lg in leagues.LEAGUES.values() if lg.roster_rules is not None]


def _named(m):
    """Row ids of the players with a recorded name (anonymous shell records are
    never part of the wizard's counts or writes)."""
    return [i for i in range(m.d.P.n) if m.names[i][1]]


# ---------------------------------------------------------------- step 1: age

def _check_n(n):
    if type(n) is not int or not 1 <= n <= 50:
        raise ValueError('N must be a whole number of years, 1-50')


def offseason_age_preview(m, n):
    """What offseason_age_apply would do, without writing anything (issue #28).

    Every named player whose stored birth year (qFnd) can take N more years is
    aged; the oENT "last updated" year moves with it on saves that carry the
    field (the synthetic test fixture does not). Players with qFnd < N -
    including the qFnd=0 junk records the RC6 probe found in the hundreds -
    are left alone and counted. No league rule is invented: a new age over 60
    or under 13 is only listed under 'edge' for the user to review.
    """
    _check_n(n)
    d = m.d
    total = aged = skipped = 0
    edge = []
    for i in _named(m):
        total += 1
        q = d.player_get(i, 'qFnd')
        if q < n:
            skipped += 1
            note = ('no birth year stored (qFnd=0) - left as is' if q == 0
                    else 'stored birth year %d is not old enough to age by %d - left as is' % (q + 1900, n))
            edge.append({'id': i, 'name': _label(m, i), 'age': _age_of(d, i), 'note': note})
            continue
        aged += 1
        na = 2026 - (q - n + 1900)
        if na > 60:
            edge.append({'id': i, 'name': _label(m, i), 'age': _age_of(d, i),
                         'note': 'would be %d - likely a junk or legacy record' % na})
        elif na < 13:
            edge.append({'id': i, 'name': _label(m, i), 'age': _age_of(d, i),
                         'note': 'would be %d - implausibly young' % na})
    return {'step': 'age', 'n': n, 'named': total, 'aged': aged, 'skipped': skipped,
            'edge': edge[:50], 'edge_more': max(0, len(edge) - 50),
            'message': '%d of %d named player(s) would age by %d year(s); %d without a usable birth year stay put.'
                       % (aged, total, n, skipped)}


def offseason_age_apply(m, n):
    """Step 1 apply: qFnd -= N (and oENT -= N where present) for every player
    the preview aged. Only the birth-year fields are touched - no ratings,
    lines, roles or teams (issue #28 acceptance)."""
    _check_n(n)
    d = m.d
    has_oent = 'oENT' in d.pf      # real saves have it, the synthetic fixture does not
    touched = []
    for i in _named(m):
        q = d.player_get(i, 'qFnd')
        if q < n:
            continue
        d.player_put(i, 'qFnd', q - n)
        if has_oent and d.player_get(i, 'oENT') >= n:
            d.player_put(i, 'oENT', d.player_get(i, 'oENT') - n)
        touched.append(i)
    if touched:
        m.sidx_structural()   # issue #34: age is a static index field, only a rebuild can refresh it
        _mark(m, touched, 'Offseason', 'aged %d player(s) by %d year(s)' % (len(touched), n))
    return {'step': 'age', 'n': n, 'aged': len(touched),
            'message': 'Aged %d player(s) by %d year(s).' % (len(touched), n)}


# ---------------------------------------------------------------- step 2: retire

def _retire_targets(m, age_min):
    """Step 2's targets (issue #28): players aged at least `age_min` who hold a
    roster row on a team of a league that has roster rules. The save has no
    retirement field (RC6 probe / #29 spike - see the module docstring), so
    retiring means releasing to the free agent pool via the #13 move engine.
    Team players without a row are step 5's job; rule-less leagues (classic /
    national / mode teams) are left alone - nothing there is a "roster"."""
    d = m.d
    out = []
    for i in _named(m):
        t = d.player_get(i, 'dXSB')
        if t < 1:
            continue
        lg = leagues.league_of(t)
        if lg is None or lg.roster_rules is None:
            continue
        if _age_of(d, i) < age_min:
            continue
        tm = lineup.Team(m, t - 1)
        if tm.row_of(i, t - 1) is None:
            continue
        out.append(i)
    return sorted(out)


def offseason_retire_preview(m, age_min):
    """What offseason_retire_apply would do, without writing anything.

    The spare-FA pool is simulated in order (a spare consumed for one release
    is gone for the next), so the preview says exactly which players can be
    released and which will fail for lack of a same-position spare."""
    if type(age_min) is not int or not 16 <= age_min <= 60:
        raise ValueError('the retirement age must be a whole number, 16-60')
    d = m.d
    consumed = set()
    players = []
    for i in _retire_targets(m, age_min):
        g = G_(m.summary(i)['pos'])
        ovr = m.summary(i).get('ovr', 60)
        cands = [s for s in _spare_fas(m, g, ovr) if s not in consumed]
        if cands:
            x = cands[0]
            consumed.add(x)
            players.append({'id': i, 'name': _label(m, i), 'age': _age_of(d, i),
                            'team': d.player_get(i, 'dXSB'),
                            'team_name': _target_name(m, d.player_get(i, 'dXSB')),
                            'action': 'release', 'ok': True,
                            'spare': _label(m, x),
                            'message': 'released to the free agents; %s (a spare free agent) takes the row' % _label(m, x)})
        else:
            players.append({'id': i, 'name': _label(m, i), 'age': _age_of(d, i),
                            'team': d.player_get(i, 'dXSB'),
                            'team_name': _target_name(m, d.player_get(i, 'dXSB')),
                            'action': None, 'ok': False, 'spare': None,
                            'message': 'no spare free agent of that position is left to take the row'})
    ok = sum(1 for p in players if p['ok'])
    return {'step': 'retire', 'age_min': age_min, 'players': players, 'retirable': ok,
            'blocked': len(players) - ok,
            'message': '%d player(s) aged %d+ would be released to the free agents; %d cannot be (%s).'
                       % (ok, age_min, len(players) - ok,
                          'no same-position spare left' if len(players) - ok else 'nobody is blocked')}


def offseason_retire_apply(m, age_min):
    """Step 2 apply: release each target with the #13 move engine (move_to to 0),
    which re-plans against the live spare pool, so a step that runs out of
    spares stops failing per player instead of aborting the whole step."""
    if type(age_min) is not int or not 16 <= age_min <= 60:
        raise ValueError('the retirement age must be a whole number, 16-60')
    retired, failed = [], []
    for i in _retire_targets(m, age_min):
        try:
            move_to(m, i, 0)
            retired.append(_label(m, i))
        except ValueError as e:
            failed.append({'name': _label(m, i), 'message': str(e)})
    return {'step': 'retire', 'age_min': age_min, 'retired': retired, 'failed': failed,
            'message': '%d player(s) released to the free agents%s.'
                       % (len(retired), ' - %d could not be (no spare of that position)' % len(failed) if failed else '')}


# ---------------------------------------------------------------- step 3: draft

def _load_drafts():
    """The draft picks file (data/draft_picks.txt: one
    `year|overall|round|team|first|last|pos|club|league` line per pick).

    Returns [] when the file is absent - the draft step then skips gracefully
    with a guidance message instead of crashing (the file is local-only,
    DATA_POLICY.md; it is gitignored on purpose). Imported locally so the
    module stays light where the file is not needed."""
    import prospects_apply
    return prospects_apply.load_drafts()


def _name_index(m):
    """{(norm(last), norm(first)[:3]): player id} - the same name convention as
    prospects_apply.build(), so a pick the CLI script would match is matched
    here, and a pick it would create is created here."""
    out = {}
    for i in range(m.d.P.n):
        f, l = m.names[i]
        if l:
            out[(norm(l), norm(f)[:3])] = i
    return out


def _draft_spec(rec, rat):
    """The create_free_agent spec for one pick: the file's data plus the #21
    policy ratings, and a birth date ESTIMATED as the draft year minus 18
    (the file publishes no DOBs; prospects_apply uses the same convention)."""
    return {'first': rec['first'], 'last': rec['last'], 'pos': _pos_spec(rec['pos']),
            'dob': '%04d-07-01' % (rec['year'] - 18),
            'ovr': rat['ovr'], 'role': rat['role'], 'pot': rat['pot'],
            'number': 88,
            'draft_year': rec['year'], 'draft_pick': rec['pick'],
            'draft_round': rec['rnd'], 'draft_team': rec['tri']}


def _create_draftee(m, rec, spec):
    """Create one draftee as a free agent - the real path: the model's
    create_free_agent, which also writes the rating tables, so it needs a real
    model. CI tests monkeypatch this seam with a fixture-safe fake (the
    synthetic fixture has no rating tables); the created players' cards carry
    the #21 policy ratings and no X-Factors either way (issue #21 Part B)."""
    from .players import create_free_agent
    newp, _msg = create_free_agent(m, spec)
    return newp


def offseason_draft_preview(m):
    """What offseason_draft_apply would do, without writing anything.

    Each pick either matches a player already in the save (status 'exists' -
    reported, never touched) or would be created (status 'create') with the
    #21 policy ratings under the NHL base (the draftee joins his drafting NHL
    club in step 4; see DRAFTEE_LEAGUE). An absent file is a graceful skip,
    never an error."""
    recs = _load_drafts()
    if not recs:
        return {'step': 'draft', 'ok': False,
                'error': 'data/draft_picks.txt was not found: put the draft file in the data folder and preview again, or skip this step',
                'total': 0, 'exists': 0, 'create': 0, 'players': [],
                'message': 'draft file missing - nothing to draft'}
    idx = _name_index(m)
    players = []
    for rec in recs:
        name = rec['first'] + ' ' + rec['last']
        i = idx.get((norm(rec['last']), norm(rec['first'])[:3]))
        out = {'name': name, 'year': rec['year'], 'pick': rec['pick'], 'rnd': rec['rnd'],
               'team': rec['tri'], 'pos': rec['pos'], 'club': rec['club'], 'league': rec['league']}
        if i is not None:
            out['status'] = 'exists'
            out['player_id'] = i
            out['player_team'] = m.d.player_get(i, 'dXSB')
        else:
            # the same estimated birth date the created card will record, so the
            # policy's age adjustment and potential match the new player's age
            rat = ratings_policy.for_new_player(
                SrcPlayer(name=name, pos=_pos_spec(rec['pos']),
                          dob='%04d-07-01' % (rec['year'] - 18)),
                DRAFTEE_LEAGUE)
            out['status'] = 'create'
            out['ovr'], out['role'], out['pot'], out['from'] = rat['ovr'], rat['role'], rat['pot'], rat['from']
        players.append(out)
    n_ex = sum(1 for p in players if p['status'] == 'exists')
    return {'step': 'draft', 'ok': True, 'total': len(players), 'exists': n_ex,
            'create': len(players) - n_ex, 'players': players,
            'message': '%d pick(s): %d already in the roster, %d to be created with policy ratings '
                       '(no X-Factors; new players cannot be undone - Discard clears them).'
                       % (len(players), n_ex, len(players) - n_ex)}


def offseason_draft_apply(m):
    """Step 3 apply: create the missing draftees as free agents (one per pick),
    with the #21 policy ratings and the pick's draft tags (YKzW/tTfW/ccjU/vgWu).
    A creation that fails (a real-model quirk, an unknown drafting team) is
    reported per pick - the rest of the class is still created and the partial
    step is one journal entry. New rows are structural: the entry cannot be
    undone, only cleared by Discard (issue #23)."""
    recs = _load_drafts()
    if not recs:
        return {'step': 'draft', 'message': 'draft file missing - nothing drafted',
                'created': [], 'exists': 0, 'failed': []}
    idx = _name_index(m)
    created, failed = [], []
    existed = 0
    for rec in recs:
        key = (norm(rec['last']), norm(rec['first'])[:3])
        if key in idx:
            existed += 1
            continue
        name = rec['first'] + ' ' + rec['last']
        rat = ratings_policy.for_new_player(
            SrcPlayer(name=name, pos=_pos_spec(rec['pos']),
                      dob='%04d-07-01' % (rec['year'] - 18)),
            DRAFTEE_LEAGUE)
        try:
            _create_draftee(m, rec, _draft_spec(rec, rat))
            idx[key] = None        # the fake/real seam names the player; block a duplicate line
            created.append(name)
        except Exception as e:
            failed.append({'name': name, 'message': str(e)})
    return {'step': 'draft', 'created': created, 'exists': existed, 'failed': failed,
            'message': '%d draftee(s) created as free agents%s%s.'
                       % (len(created),
                          ', %d already in the roster' % existed if existed else '',
                          ' - %d failed' % len(failed) if failed else '')}


# ---------------------------------------------------------------- step 4: assign

def _assign_targets(m):
    """Step 4's targets (issue #28): free agents with a recorded pick -
    YKzW = draft year - 1900 (255 = undrafted), tTfW = the overall pick,
    vgWu = the drafting team number - whose draft is in the recent window
    (DRAFT_WINDOW_MIN, the 2024 draft and later) and who are young enough to
    be prospects (DRAFT_MAX_AGE), on a drafting team of a league that has
    roster rules. Everything else stays off-team: undrafted players
    (YKzW=255), pickless records, and veterans holding a stale draft tag from
    a draft years ago - the window + age guard keeps them out (the save
    records when a player was drafted, not when he retired)."""
    d = m.d
    out = []
    for i in _named(m):
        if d.player_get(i, 'dXSB') != 0:
            continue
        y = d.player_get(i, 'YKzW')
        if y < DRAFT_WINDOW_MIN or y >= 255:
            continue
        if d.player_get(i, 'tTfW') < 1:
            continue
        if _age_of(d, i) > DRAFT_MAX_AGE:
            continue
        t = d.player_get(i, 'vgWu')
        if t < 1:
            continue
        lg = leagues.league_of(t)
        if lg is None or lg.roster_rules is None:
            continue
        out.append((i, t))
    return sorted(out)


def offseason_assign_preview(m):
    """What offseason_assign_apply would do: each draft-class free agent's
    move plan to his drafting team (the #13 engine: take a same-position
    candidate's row, or an empty row)."""
    d = m.d
    players = []
    for i, t in _assign_targets(m):
        plan = plan_move(m, i, t)
        players.append({'id': i, 'name': _label(m, i),
                        'draft_year': d.player_get(i, 'YKzW') + 1900,
                        'pick': d.player_get(i, 'tTfW'),
                        'team': t, 'team_name': plan['target_name'],
                        'action': plan['action'], 'ok': plan['ok'],
                        'message': plan['message']})
    ok = sum(1 for p in players if p['ok'])
    return {'step': 'assign', 'players': players, 'movable': ok, 'blocked': len(players) - ok,
            'message': '%d drafted free agent(s) would join their drafting team; %d have no room (see details).'
                       % (ok, len(players) - ok)}


def offseason_assign_apply(m):
    """Step 4 apply: move each draft-class free agent to his drafting team
    with the #13 engine. A team with no same-position candidate and no empty
    row cannot take the player; that is reported per player, never aborts
    the rest of the step."""
    moved, failed = [], []
    for i, t in _assign_targets(m):
        try:
            moved.append({'name': _label(m, i), 'team': t,
                          'team_name': _target_name(m, t),
                          'message': move_to(m, i, t)})
        except ValueError as e:
            failed.append({'name': _label(m, i), 'team': t, 'message': str(e)})
    return {'step': 'assign', 'moved': moved, 'failed': failed,
            'message': '%d draftee(s) joined their drafting team%s.'
                       % (len(moved), ' - %d could not be (no room)' % len(failed) if failed else '')}


# ---------------------------------------------------------------- step 5: unsigned

def _row_blocks(d, i):
    """The team blocks (eGlu dXSB values) of every in-use roster row bound to
    player i - the rows and the record can disagree on a broken save, so the
    wizard looks at both (issue #13's guard, reused)."""
    w2k, k2rows = d.maps()
    out = set()
    for k in w2k.get(d.player_get(i, 'wBIz'), ()):
        for r in k2rows.get(k, ()):
            if d.get(d.E, d.ef, r, 'toWX') > 0:
                out.add(d.get(d.E, d.ef, r, 'dXSB'))
    return out


def _unsigned_scan(m):
    """The step's state, in one pass:

    A: named players on a team (a league that has roster rules) who hold no
       roster row anywhere -> they go to the free agents (the #13 'drop');
    B: named free agents who still hold roster rows on a rule-bearing team
       block (the RC6 probe found 3257 of these on a real slot) -> the rows
       are backfilled with a same-position spare free agent, the way
       release() backfills them;
    C: everything odd (an on-team player whose rows sit on other blocks, a
       free agent holding rows on several blocks, rows on rule-less teams)
       is reported for manual fixing - the wizard never guesses on those.
    """
    d = m.d
    cat_a, cat_b, odd = [], [], []
    for i in _named(m):
        t = d.player_get(i, 'dXSB')
        blocks = _row_blocks(d, i)
        if t >= 1:
            if not blocks:
                lg = leagues.league_of(t)
                if lg is not None and lg.roster_rules is not None:
                    cat_a.append(i)
            elif t - 1 not in blocks or len(blocks) > 1:
                odd.append({'id': i, 'name': _label(m, i),
                            'problem': 'recorded on team %s but his rows sit on %s - fix first'
                                       % (_target_name(m, t),
                                          ', '.join(_target_name(m, b + 1) for b in sorted(blocks)) or 'nowhere')})
        elif blocks:
            rule_blocks = []
            for b in sorted(blocks):
                lg = leagues.league_of(b + 1)
                if lg is not None and lg.roster_rules is not None:
                    rule_blocks.append(b)
            if len(blocks) > 1:
                odd.append({'id': i, 'name': _label(m, i),
                            'problem': 'free agent holding rows on several teams (%s) - fix first'
                                       % ', '.join(_target_name(m, b + 1) for b in sorted(blocks))})
            elif rule_blocks:
                b = rule_blocks[0]
                rows = [r for r in d.roster_row(i, b) if d.get(d.E, d.ef, r, 'toWX') > 0]
                cat_b.append({'id': i, 'name': _label(m, i), 'team0': b, 'rows': rows})
    return cat_a, cat_b, odd


def _backfill_row(m, tnum, row, occupant, exclude=()):
    """Give row `row` of team `tnum` (still held by free agent `occupant`) to
    a spare free agent of the occupant's position group - the same pool
    release() draws from (issue #13): a named free agent with a rating row,
    not bound to any row, born 1996+. `exclude` keeps the pool faithful to
    the preview: the preview computes it from the pre-step state, so players
    this very step releases to the pool (cat A) are not backfill spares.
    Returns the spare's id, or None when the pool is empty (the caller
    reports it)."""
    d = m.d
    g = G_(m.summary(occupant)['pos'])
    ovr = m.summary(occupant).get('ovr', 60)
    spares = [s for s in _spare_fas(m, g, ovr) if s not in exclude]
    if not spares:
        return None
    x = spares[0]
    tm = lineup.Team(m, tnum - 1)
    lineup.claim_empty_row(tm, x, row)
    if tnum > 32:
        d.player_put(x, 'dbBW', _owner_of(m, tnum))     # farm clubs are owned by their NHL parent
    _mark(m, [x, occupant], 'Offseason',
          '%s (spare free agent) takes %s\'s old row on %s' % (_label(m, x), _label(m, occupant), _target_name(m, tnum)))
    m.sidx_structural()
    return x


def offseason_unsigned_preview(m):
    """What offseason_unsigned_apply would do, without writing anything.

    The spare pool is simulated in order (A drops first, then B's backfills
    consume spares one row at a time), so the preview says exactly which rows
    can be backfilled and which will run out of spares."""
    d = m.d
    consumed = set()

    def spare_for(g, ovr):
        return next((s for s in _spare_fas(m, g, ovr) if s not in consumed), None)

    a_out, b_out, odd = [], [], []
    cat_a, cat_b, odd_problems = _unsigned_scan(m)
    for i in cat_a:
        t = d.player_get(i, 'dXSB')
        # a player with no row anywhere: the #13 engine's record-vs-rows guard
        # refuses to plan his move (its 'drop' action is unreachable through
        # the guard), but the drop itself is trivially defined - clearing his
        # team fields breaks no row, since he holds none
        a_out.append({'id': i, 'name': _label(m, i), 'team': t,
                      'team_name': _target_name(m, t), 'ok': True,
                      'message': 'on %s without a roster row; the move to the free agents just clears the team' % _target_name(m, t)})
    for item in cat_b:
        i, tnum = item['id'], item['team0'] + 1
        g = G_(m.summary(i)['pos'])
        ovr = m.summary(i).get('ovr', 60)
        rows_out = []
        for r in item['rows']:
            x = spare_for(g, ovr)
            if x is None:
                rows_out.append({'row': r, 'ok': False, 'message': 'no spare free agent of that position is left to take the row'})
            else:
                consumed.add(x)
                rows_out.append({'row': r, 'ok': True, 'spare': _label(m, x),
                                 'message': '%s (a spare free agent) takes the row; %s stays a free agent' % (_label(m, x), _label(m, i))})
        b_out.append({'id': i, 'name': item['name'], 'team': tnum,
                      'team_name': _target_name(m, tnum), 'rows': rows_out})
    ok_rows = sum(1 for b in b_out for r in b['rows'] if r['ok'])
    all_rows = sum(len(b['rows']) for b in b_out)
    return {'step': 'unsigned', 'to_fa': a_out, 'backfill': b_out, 'odd': odd_problems,
            'rows_backfilled': ok_rows, 'rows_blocked': all_rows - ok_rows,
            'message': '%d player(s) without a row would go to the free agents; %d of %d rows held by free agents would be backfilled%s.'
                       % (len(a_out), ok_rows, all_rows,
                          ' - %d player(s) need manual fixing' % len(odd_problems) if odd_problems else '')}


def offseason_unsigned_apply(m):
    """Step 5 apply: (A) drop row-less on-team players to the free agents by
    clearing their team fields directly - the #13 engine's record-vs-rows
    guard refuses to plan such a move, but the drop is the engine's own
    'drop' semantics (no row to break, so no spare needed) - then (B)
    backfill the rows free agents still hold, one row at a time with the
    live spare pool. Per-row / per-player failures are collected, never
    aborting the rest of the step (issue #28)."""
    d = m.d
    dropped, backfilled, failed = [], [], []
    cat_a, cat_b, odd = _unsigned_scan(m)
    dropped_ids = []
    for i in cat_a:
        d.player_put(i, 'dXSB', 0)
        d.player_put(i, 'dbBW', 0)
        dropped_ids.append(i)
        dropped.append(_label(m, i))
    if dropped_ids:
        _mark(m, dropped_ids, 'Offseason',
              'moved %d row-less player(s) to the free agents' % len(dropped_ids))
        m.sidx_structural()
    for item in cat_b:
        i, tnum = item['id'], item['team0'] + 1
        for r in item['rows']:
            # the players this step itself released are not backfill spares:
            # the preview's pool is the pre-step pool, and a player the step
            # released to the pool must not be handed a team row again
            x = _backfill_row(m, tnum, r, i, exclude=frozenset(cat_a))
            if x is None:
                failed.append({'name': _label(m, i),
                               'message': 'no spare free agent of that position is left to take a row on %s' % _target_name(m, tnum)})
            else:
                backfilled.append(_label(m, x))
    return {'step': 'unsigned', 'to_fa': dropped, 'backfilled': backfilled, 'failed': failed,
            'odd': odd,
            'message': '%d player(s) moved to the free agents, %d row(s) backfilled%s%s.'
                       % (len(dropped), len(backfilled),
                          ' - %d problem(s) could not be fixed' % len(failed) if failed else '',
                          ' - %d odd case(s) need manual fixing' % len(odd) if odd else '')}


# ---------------------------------------------------------------- step 6: fill

def _fill_scan(m):
    """The teams the #11 auto-fill repair can (or cannot) bring to the league's
    RosterRules: one lines_check pass per rule-bearing league, and for each
    team with a repairable issue the #10 ovr/position deal the repair would
    write (linescheck._dealt, team-restricted) plus the feasibility error the
    apply would raise (too few players with rows, or a duplicate-row layout).
    Teams whose only issues the repair cannot fix are reported as 'cannot
    fill' - the wizard never forces a lines state the game would not accept."""
    out = []
    for lg in _rule_leagues():
        chk = lines_check(m, lg.key)
        for t in chk['teams']:
            if not t['issues']:
                continue
            entry = {'league': lg.key, 'league_name': lg.name, 'number': t['number'],
                     'name': t['name'],
                     'issues': [x['message'] for x in t['issues']],
                     'fixes': [x['message'] for x in t['issues'] if x['kind'] in REPAIRABLE]}
            if t['repair_offered']:
                st = lines_state(m, t['number'])
                auto = _dealt(m, t['number'], st)
                err = _deal_error(m, t['number'] - 1, st, auto)
                entry.update({'can_apply': err == '', 'apply_error': err,
                              'before': st['default'], 'after': auto,
                              'names': {p['id']: p['name'] for p in st['players']}})
            else:
                entry.update({'can_apply': False,
                              'apply_error': 'no auto-repair for: ' + ', '.join(x['kind'] for x in t['issues'])})
            out.append(entry)
    return out


def offseason_fill_preview(m):
    """What offseason_fill_apply would do, without writing anything: every team
    of the roster-rule leagues that is short (or over) against its RosterRules,
    with the lines the repair would set - and the teams the repair refuses,
    reported under can_apply=False so the wizard says what it cannot fill."""
    teams = _fill_scan(m)
    fixable = [t for t in teams if t['can_apply']]
    return {'step': 'fill', 'teams': teams, 'fixable': len(fixable),
            'unfixable': len(teams) - len(fixable),
            'message': ('%d team(s) would be re-dealt to the league rules; %d cannot be filled by the auto-repair and are reported only.'
                        % (len(fixable), len(teams) - len(fixable))) if teams
                       else 'every checked team already meets its league rules - nothing to fill'}


def offseason_fill_apply(m):
    """Step 6 apply: re-run the same scan and repair every fixable team with
    the public lines_repair (which re-checks feasibility and runs the #10
    set_lines pre-save checks). The whole step is ONE journal entry (the
    server's jop), so one Undo re-deals all the teams back at once."""
    fixed, unfixable = [], []
    for t in _fill_scan(m):
        if not t['can_apply']:
            unfixable.append({'name': t['name'], 'number': t['number'],
                              'reason': t['apply_error']})
            continue
        try:
            r = lines_repair(m, t['number'])
            fixed.append({'name': t['name'], 'number': t['number'], 'message': r['message']})
        except ValueError as e:
            unfixable.append({'name': t['name'], 'number': t['number'], 'reason': str(e)})
    return {'step': 'fill', 'fixed': fixed, 'unfixable': unfixable,
            'message': ('Re-dealt %d team(s) to their league rules%s.'
                        % (len(fixed), ' - %d could not be filled' % len(unfixable) if unfixable else ''))
                       if fixed else
                       ('no team needed re-dealing' if not unfixable
                        else '%d team(s) could not be filled by the auto-repair' % len(unfixable))}
