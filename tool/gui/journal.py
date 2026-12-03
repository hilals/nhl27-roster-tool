"""In-memory journal of pending changes: record, review, undo/redo (issue #23).

All DB writes go through DB.put / DB.set_pstr (tool/rostermod.py); when a Model is
attached (d.journal), each changed field is noted. The server wraps each edit
operation in begin()/commit(), so one user action = one entry. Entries that
append new table rows (player creation) are structural and cannot be undone -
use Discard for those. On save the journal is written to the backups folder as
<slot>_<timestamp>.journal.json (changed values + player names only) so a past
save can be inspected or reverted.
"""
import time


def _net(fields):
    """The net change of one entry: writes to the same field are merged (first old value, last new value) and fields
    that end where they started are dropped. A lineup re-deal clears every line marker and sets it again; without this
    an unchanged lineup showed up as 228 pending changes. Raw byte-slice notes are kept as they are."""
    out = []; at = {}
    for f in fields:
        if f['raw']:
            out.append(f); continue
        k = (f['table'], f['row'], f['field'])
        if k in at:
            at[k]['new'] = f['new']
        else:
            g = dict(f); at[k] = g; out.append(g)
    return [f for f in out if f['raw'] or f['old'] != f['new']]


class Journal:
    def __init__(self, d, model=None):
        self.d = d
        self.model = model
        d.journal = self
        self._loaded = {tag: T.rec_cnt for tag, T in d.tabs.items()}   # rows that existed at load time
        self.entries = []
        self.redo_stack = []
        self._seq = 0
        self._cur = None
        self._fm = {}

    # ---- recording
    def begin(self, kind, label=None):
        assert self._cur is None, 'a journal entry is already open'
        self.redo_stack = []
        self._cur = {'kind': kind, 'label': label, 'fields': []}

    def note(self, table, row, field, old, new, raw=False, off=0, n=0):
        """Record one field change. raw=True: a byte slice at table-row offset
        `off`, `n` bytes long (player names via set_pstr, whole rating rows via
        the legacy per-player revert). Notes outside an open entry are dropped."""
        if self._cur is None:
            return
        self._cur['fields'].append({'table': table, 'row': row, 'field': field,
                                    'old': old, 'new': new, 'raw': raw, 'off': off, 'n': n})

    def mark(self):
        """Position in the open entry (None when no entry is open), for rollback_to."""
        return len(self._cur['fields']) if self._cur is not None else None

    def rollback_to(self, mark):
        """Undo and forget the open entry's writes made after `mark`: a step that failed its own
        check (set_lines) leaves the roster exactly as it was. False when there is nothing to do."""
        if self._cur is None or mark is None:
            return False
        cur = self._cur
        tail = cur['fields'][mark:]
        self._cur = None                  # replay without noting the writes again
        try:
            self._replay({'fields': tail}, False)
        finally:
            self._cur = cur
        del cur['fields'][mark:]
        return True

    def commit(self, label=None, players=None):
        """Close the open entry (one per user action). Returns the entry, or None
        when nothing changed."""
        cur = self._cur
        self._cur = None
        if cur is not None:
            cur['fields'] = _net(cur['fields'])
        if cur is None or not cur['fields']:
            return None
        if label:
            cur['label'] = label
        self._seq += 1
        cur['id'] = self._seq
        cur['when'] = time.strftime('%Y-%m-%d %H:%M:%S')
        # an entry is structural (not undoable) if it touched a row that did not
        # exist at load time: the table's record count was bumped (player creation)
        cur['revertible'] = all(f['row'] < self._loaded.get(f['table'], f['row'] + 1) for f in cur['fields'])
        if not cur['revertible']:
            cur['label'] = ((cur['label'] + ' - ' if cur['label'] else '') + 'new rows were added, so this cannot be undone (Discard clears it)')
        self.entries.append(cur)
        if self.model is not None:
            self.model.on_journal_commit(cur, players)
        return cur

    # ---- replay
    def _fmap(self, table):
        fm = self._fm.get(table)
        if fm is None:
            fm = self._fm[table] = {x[0]: x for x in self.d.tabs[table].fields}
        return fm

    def _replay(self, e, forward):
        """Replay an entry's field values (forward: the 'new' side, else 'old').
        No journal entry is open while replaying, so the writes are not re-noted."""
        d = self.d
        for f in e['fields'] if forward else reversed(e['fields']):
            v = f['new'] if forward else f['old']
            if f['raw']:
                T = d.tabs[f['table']]
                off = T.rec0 + f['row'] * T.rs + f['off']
                d.db[off:off + f['n']] = v
            else:
                d.put(d.tabs[f['table']], self._fmap(f['table']), f['row'], f['field'], v)
        d._maps = None

    def undo(self):
        """Undo the newest undoable change; structural entries are skipped and kept."""
        for i in range(len(self.entries) - 1, -1, -1):
            e = self.entries[i]
            if not e['revertible']:
                continue
            del self.entries[i]
            self._replay(e, False)
            self.redo_stack.append(e)
            if self.model is not None:
                self.model.on_journal_apply('undo', [e])
            return e
        raise ValueError('nothing to undo')

    def redo(self):
        if not self.redo_stack:
            raise ValueError('nothing to redo')
        e = self.redo_stack.pop()
        self._replay(e, True)
        self.entries.append(e)
        if self.model is not None:
            self.model.on_journal_apply('redo', [e])
        return e

    def revert(self, entry_id):
        """Revert one change by id; it may overwrite later changes to the same
        fields (same semantics as the per-player Revert button)."""
        for i, e in enumerate(self.entries):
            if e['id'] == entry_id:
                if not e['revertible']:
                    raise ValueError('that change created new rows and cannot be undone')
                del self.entries[i]
                self._replay(e, False)
                self.redo_stack.append(e)
                if self.model is not None:
                    self.model.on_journal_apply('revert', [e])
                return e
        raise ValueError('no such change (it was already reverted or undone)')

    def undo_all(self):
        done = []
        while True:
            i = next((i for i in range(len(self.entries) - 1, -1, -1) if self.entries[i]['revertible']), None)
            if i is None:
                break
            e = self.entries.pop(i)
            self._replay(e, False)
            self.redo_stack.append(e)
            done.append(e)
        if done and self.model is not None:
            self.model.on_journal_apply('undo', done)
        return done

    def redo_all(self):
        done = []
        while self.redo_stack:
            e = self.redo_stack.pop()
            self._replay(e, True)
            self.entries.append(e)
            done.append(e)
        if done and self.model is not None:
            self.model.on_journal_apply('redo', done)
        return done

    def clear(self):
        self.entries = []; self.redo_stack = []

    def reset_baseline(self):
        """Call after save: the current state becomes the new 'loaded' state."""
        self._loaded = {tag: T.rec_cnt for tag, T in self.d.tabs.items()}

    # ---- API / journal file
    def api_entries(self):
        out = []
        for e in reversed(self.entries):
            out.append({'id': e['id'], 'kind': e['kind'], 'label': e['label'] or e['kind'], 'when': e['when'],
                        'revertible': e['revertible'], 'players': e.get('players', []), 'names': e.get('names', []),
                        'fields': len(e['fields'])})
        return out

    def to_file_dict(self):
        """What save() writes to the backups folder: the changed values (plus the
        players they belong to) and nothing else."""
        d = self.d

        def name(i):
            try: return d.first(i) + ' ' + d.last(i)
            except Exception: return 'player %d' % i

        return {
            'when': time.strftime('%Y-%m-%d %H:%M:%S'),
            'entries': [{'id': e['id'], 'kind': e['kind'], 'label': e['label'] or e['kind'], 'when': e['when'],
                         'revertible': e['revertible'],
                         'players': e.get('names', []),
                         'fields': [{'table': f['table'], 'row': f['row'], 'field': f['field'],
                                     'old': f['old'].decode('latin1') if f['raw'] else f['old'],
                                     'new': f['new'].decode('latin1') if f['raw'] else f['new']} for f in e['fields']]}
                    for e in self.entries],
        }
