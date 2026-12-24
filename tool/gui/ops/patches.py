"""Roster patch export / preview / apply (issue #26, moved from ops.py into the ops package).

A .nhlpatch.json is a set of card edits, creates and releases taken from the open
roster's journal. export_patch writes it; preview_patch / apply_patch run it against
another save (matching by name + birth year). Nothing is written until the user Saves.
"""
import json, time
import sync, eaattr, model, xfactors27
from .common import _label
from .players import release, create_free_agent

PATCH_FORMAT = 'nhlpatch/1'


def _key(m, i):
    first, last = m.names[i]
    return (first.lower(), last.lower(), m.detail(i)['bio']['birth_year'])


def _ch_from_fields(m, entry, player_i):
    """Group a journal entry's rating-table notes into the ch dict model.edit()
    understands ({ovr, role, pot, shotBias, attrs, xf}). P-row (moves) and roster (lines)
    notes are ignored - a patch record is a card edit, a create or a release.
    Only the card fields the user changed are returned; hidden ratings (which
    follow the card delta) are left for the target's edit() to re-derive."""
    rating = {m.sk.T.tag: 'S', m.G.tag: 'G'}
    kind = next((rating[f['table']] for f in entry['fields'] if f['table'] in rating), None)
    if kind is None:
        return {}
    cols = eaattr.GOALIE if kind == 'G' else eaattr.SKATER
    tag2name = {c: k for k, c in cols.items()}
    hidden = set(eaattr.GOALIE_HIDDEN if kind == 'G' else eaattr.SKATER_HIDDEN)
    ch = {'attrs': {}, 'xf': None}
    for f in entry['fields']:
        if rating.get(f['table']) != kind:
            continue
        t = f['field']
        if t in hidden:
            continue
        if t == 'hFLF':
            ch['ovr'] = int(f['new'])
        elif t == 'QoMA':
            ch['role'] = int(f['new'])
        elif t == 'mBef':
            ch['pot'] = model.pot_tag(f['new'])
        elif t == eaattr.SHOT_BIAS and kind == 'S':
            ch['shotBias'] = int(f['new'])
        elif t in xfactors27.ALL_TAGS:
            # any X-Factor touch means the user re-set the abilities: carry the
            # player's full current set ([{code, level}]), not just the changed slots
            ch['xf'] = m.detail(player_i)['xf']
        elif t in tag2name:
            ch['attrs'][tag2name[t]] = int(f['new'])
    for k in ('attrs', 'xf'):
        if not ch[k]:
            del ch[k]
    return ch


def _create_spec(m, i):
    """Rebuild the create() / create_free_agent() spec from a created player's
    card, so the same player can be re-created on another save."""
    d = m.d
    first, last = m.names[i]
    s = m.summary(i); det = m.detail(i); bio = det['bio']
    spec = {'first': first, 'last': last, 'pos': model.POS.get(d.player_get(i, 'gkKW'), 'C'),
            'dob': '%d-01-01' % bio['birth_year'], 'number': bio['number'],
            'ovr': s['ovr'], 'role': s['role'], 'pot': s['pot']}
    yw = d.player_get(i, 'YKzW')
    if yw != 255:
        spec.update({'draft_year': yw + 1900, 'draft_pick': bio['draft_pick'], 'draft_round': bio['draft_round']})
        dt = d.player_get(i, 'vgWu')
        if 1 <= dt <= 32:
            spec['draft_team'] = sync.TEAM_NAME.get(dt - 1)
    return spec


def _released_player(m, entry):
    """The player a release entry took off the roster: the P-row note whose dXSB
    went to 0. The player who took the row keeps a non-zero dXSB, so only the
    released one matches."""
    d = m.d
    for f in entry['fields']:
        if f['table'] == 'ubPc' and f['field'] == 'dXSB' and int(f['new']) == 0:
            return f['row']
    return None


def export_patch(m):
    """The .nhlpatch.json for the open roster: card edits, new players and
    releases from the journal. Line sets and team moves are reported as skipped,
    not exported."""
    if m is None:
        raise ValueError('load a roster first')
    bykey = {}; order = []; skipped_lines = []; skipped_moves = []
    for e in m.journal.entries:
        kind = (e.get('kind') or '').lower()
        if kind == 'lines' or kind.startswith('lines '):
            if e.get('label'):
                skipped_lines.append(e['label'])
            continue
        if kind == 'release':
            rel = _released_player(m, e)
            if rel is None:
                continue
            k = _key(m, rel)
            if k in bykey:
                continue
            bykey[k] = {'op': 'release', 'name': {'first': m.names[rel][0], 'last': m.names[rel][1]},
                        'birth_year': k[2], 'team': m.team_tri(rel) or None}
            order.append(k)
            continue
        players = e.get('players', [])
        if not players:
            continue
        head = players[0]
        if kind == 'create':
            k = _key(m, head)
            if k in bykey:
                continue
            bykey[k] = {'op': 'create', 'name': {'first': m.names[head][0], 'last': m.names[head][1]},
                        'birth_year': k[2], 'team': m.team_tri(head) or None, 'spec': _create_spec(m, head)}
            order.append(k)
            continue
        # an edit (or any other kind that touched card fields)
        ch = _ch_from_fields(m, e, head)
        if not ch:
            if e.get('label'):
                skipped_moves.append(e['label'])
            continue
        k = _key(m, head)
        rec = bykey.get(k)
        if rec is None:
            rec = {'op': 'edit', 'name': {'first': m.names[head][0], 'last': m.names[head][1]},
                   'birth_year': k[2], 'team': m.team_tri(head) or None, 'changes': {}}
            bykey[k] = rec; order.append(k)
        for field in ('ovr', 'role', 'pot', 'shotBias'):
            if field in ch:
                rec['changes'][field] = ch[field]
        for a, v in ch.get('attrs', {}).items():
            rec['changes'].setdefault('attrs', {})[a] = v
        if 'xf' in ch:
            rec['changes']['xf'] = ch['xf']
        if not rec['changes'].get('attrs'):
            rec['changes'].pop('attrs', None)
    skipped = {}
    if skipped_lines:
        skipped['lines'] = skipped_lines
    if skipped_moves:
        skipped['moves'] = skipped_moves
    return {'format': PATCH_FORMAT, 'created': time.strftime('%Y-%m-%d %H:%M:%S'),
            'source': {'save': m.slot, 'label': model.slot_label(m.slot)},
            'players': [bykey[k] for k in order], 'lines': None, **({'skipped': skipped} if skipped else {})}


def _validate_patch(patch):
    """Normalise a .nhlpatch.json (a dict with a 'players' list, or a bare list
    of records) into a list of record dicts. Raises ValueError on a bad format."""
    if isinstance(patch, str):
        patch = json.loads(patch)
    if isinstance(patch, dict):
        if patch.get('format') not in (None, PATCH_FORMAT):
            raise ValueError('unknown patch format %r (this tool writes %s)' % (patch.get('format'), PATCH_FORMAT))
        recs = patch.get('players')
    else:
        recs = patch
    if not isinstance(recs, list):
        raise ValueError('a patch is a list of player records (or an object with a "players" list)')
    out = []
    for i, r in enumerate(recs):
        if not isinstance(r, dict) or r.get('op') not in ('edit', 'create', 'release') or not r.get('name'):
            raise ValueError('record %d is not a valid edit / create / release record' % i)
        nm = r['name']
        if not nm.get('first') or not nm.get('last'):
            raise ValueError('record %d is missing a first or last name' % i)
        out.append(r)
    return out


def _find(m, first, last, birth_year):
    """Players on this save whose name matches and (if a birth year is given)
    whose year matches too."""
    first = first.lower(); last = last.lower()
    out = []
    for i in range(m.d.P.n):
        f, l = m.names[i]
        if not l and not f:
            continue
        if f.lower() != first or l.lower() != last:
            continue
        if birth_year and m.d.player_get(i, 'qFnd') + 1900 != birth_year:
            continue
        out.append(i)
    return out


def _summ(m, i):
    s = m.summary(i)
    return {'name': _label(m, i), 'team': s['team'] or 'FA', 'pos': s['pos'], 'ovr': s.get('ovr')}


def _on_nhl_roster(m, i):
    """True when the player holds a roster row on an NHL team (the precondition
    release() needs to hand the row to a spare free agent)."""
    d = m.d
    if not 1 <= d.player_get(i, 'dXSB') <= 32:
        return False
    return any(d.in_use(r) for r in d.roster_row(i))


def _resolve(m, patch):
    """Match each patch record against this save. Returns one entry per record:
    the record plus status (ok | conflict), reason, warnings and the matched
    player (target for apply). Nothing is written."""
    out = []
    for r in _validate_patch(patch):
        nm = (r['name']['first'], r['name']['last'])
        cands = _find(m, nm[0], nm[1], r.get('birth_year'))
        base = {'record': r, 'name': _label_by_name(nm)}
        if r['op'] == 'create':
            if cands:
                base.update(status='conflict', reason='a player named %s already exists on this save' % nm[1],
                            matches=[_summ(m, i) for i in cands])
            else:
                base.update(status='ok', reason='will be created as a free agent')
        elif not cands:
            base.update(status='conflict', reason='player not found on this save')
        elif len(cands) > 1:
            base.update(status='conflict', reason='%d players match that name' % len(cands),
                        matches=[_summ(m, i) for i in cands])
        else:
            i = cands[0]
            if r['op'] == 'release' and not _on_nhl_roster(m, i):
                base.update(status='conflict', reason='not on an NHL roster here (nothing to release)', match=_summ(m, i))
            else:
                warn = []
                if r.get('team') and m.team_tri(i) and r['team'] != m.team_tri(i):
                    warn.append('on %s here (the patch said %s)' % (m.team_tri(i), r['team']))
                base.update(status='ok', match=_summ(m, i), target=i, warnings=warn)
        out.append(base)
    return out


def _label_by_name(nm):
    return (nm[0] + ' ' + nm[1]).strip()


def _jop(m, kind, fn, players=None, label=None):
    """Run one patch apply as a single journal entry, like the server's jop. The
    entry is committed even if the operation fails partway (the DB may already
    have changed then); the exception is re-raised for the caller to record."""
    m.d.journal.begin(kind, label)
    try:
        out = fn()
    except Exception as e:
        m.d.journal.commit(label=(label or kind) + ' - failed: ' + str(e), players=players)
        raise
    lab = label
    if isinstance(out, tuple) and out and isinstance(out[-1], str):
        lab = out[-1]
    m.d.journal.commit(label=lab, players=players)
    return out


def preview_patch(m, patch):
    """What applying `patch` to this save would do, per record - no writes."""
    res = _resolve(m, patch)
    return {'format': PATCH_FORMAT,
            'ok': sum(1 for r in res if r['status'] == 'ok'),
            'conflicts': sum(1 for r in res if r['status'] == 'conflict'),
            'records': [{k: v for k, v in r.items() if k != 'target'} for r in res]}


def apply_patch(m, patch):
    """Apply the records that preview/resolve marked ok to the open roster: edit via
    m.edit, release via release(), create via create_free_agent() - each as its own
    journal entry, so the whole import is one reviewable set of pending changes.
    Like every other op here, nothing is written to disk until the user Saves
    (which makes the backup). Conflicting records are reported, not applied.
    Returns {applied, skipped, message}."""
    res = _resolve(m, patch)
    applied = []; skipped = []
    for r in res:
        rec = r['record']
        if r['status'] != 'ok':
            skipped.append({'name': r['name'], 'reason': r.get('reason', 'conflict')})
            continue
        try:
            if rec['op'] == 'edit':
                ch = dict(rec.get('changes') or {})
                if not ch:
                    skipped.append({'name': r['name'], 'reason': 'no changes to apply'})
                    continue
                _jop(m, 'edit', lambda: m.edit(r['target'], ch), players=[r['target']], label='patch: ' + r['name'])
                applied.append({'name': r['name'], 'op': 'edit'})
            elif rec['op'] == 'release':
                _jop(m, 'release', lambda: release(m, r['target']), players=[r['target']], label='patch: %s released' % r['name'])
                applied.append({'name': r['name'], 'op': 'release'})
            else:  # create
                spec = dict(rec.get('spec') or {})
                spec.pop('replace_id', None)
                _jop(m, 'create', lambda: create_free_agent(m, spec), label='patch: %s created' % r['name'])
                applied.append({'name': r['name'], 'op': 'create'})
        except Exception as e:
            skipped.append({'name': r['name'], 'reason': str(e)})
    if applied:
        message = '%d change(s) applied to the open roster, %d skipped. Nothing is written until you Save (a backup is made first).' % (len(applied), len(skipped))
    elif skipped:
        message = 'Nothing applied: ' + '; '.join(s['reason'] for s in skipped[:3])
    else:
        message = 'The patch had no records.'
    return {'applied': applied, 'skipped': skipped, 'message': message}
