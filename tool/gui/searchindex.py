"""Player search index for the GUI (issue #34, plan item 34).

One dict per player id, aligned with Model.names over range(d.P.n) — the table
CAPACITY (edb.py sets T.n = T.cap once at parse). Zero-padded records beyond
rec_cnt sit in the index with empty names and are skipped by the unnamed
filter, exactly like the old linear scan. Players the tool creates land in the
same gap, so a full rebuild after a structural op (create / trade / replace /
release) picks them up: Model.sidx_structural() marks the index stale and the
next search() rebuilds it lazily.

Row fields:
  static  id first last namekey number(dXSB) team(tri) parent(tri) club lvl
          league league_name pos age hand edited
  dynamic kind ovr role pot role_name xf  (patched in place; xf = [{code, level}])

The index rows are owned by the index: search() returns them by reference so a
full-DB search stays cheap, and nothing downstream mutates the dicts (the
server only JSON-encodes them). edit()/revert() re-patch a row via
Model.sidx_touch(); a patch refreshes the dynamic fields, the detail fields
(number / league / hand - the bulk hand op, issue #24, is the only non-structural
write that can change one of them) and 'edited'. A team move still needs the full
rebuild that sidx_structural() marks, since a patch cannot see a changed team.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, TOOL)
from leagues import league_of      # registry (issue #7): classifies a dXSB team number
from model import POS, role_labels, pot_tag   # noqa: E402  model imports this module once those constants exist


def detail_fields(m, i):
    """number/league/league_name/hand for player id i — the same rules the
    index rows use, read live from the DB (used by PlayerIndex.rebuild and
    by Model.detail so a detail page is never shown from a stale row)."""
    d = m.d
    number = d.player_get(i, 'dXSB')
    lg = league_of(number)
    # GRkp == 1 means right-handed (established in ops.lines_state / newplayers.apply_bio)
    return {'number': number, 'league': lg.key if lg else 'unknown',
            'league_name': lg.name if lg else 'Unknown / special (non-league)',
            'hand': 'R' if d.player_get(i, 'GRkp') == 1 else 'L'}


class PlayerIndex:
    """Search rows for model.search: one dict per player id (issue #34)."""

    def __init__(self, m):
        self.m = m
        self.rows = []
        self.rebuild()

    def rebuild(self):
        """Full rebuild from the DB (after load, or after a structural op)."""
        m = self.m
        d = m.d
        rows = []
        for i in range(d.P.n):
            first, last = m.names[i]
            number = d.player_get(i, 'dXSB')
            tri = m.team_tri(i)
            row = {
                'id': i, 'first': first, 'last': last, 'namekey': (first + ' ' + last).lower(),
                'team': tri, 'parent': m.parent_tri(i),
                'club': tri if tri else ('Free agent' if not number else m.club_name(number)),
                'lvl': m.level(i),
                'pos': POS.get(d.player_get(i, 'gkKW'), '?'),
                'age': m.age(i),
                'edited': i in m.edited,
            }
            row.update(detail_fields(m, i))
            self._dyn(i, row)
            rows.append(row)
        self.rows = rows

    def _dyn(self, i, row):
        """The fields an edit can change (kind, ovr, role, pot, X-Factors)."""
        m = self.m
        kind, r = m.rows(i)
        row['kind'] = kind
        row['ovr'] = row['role'] = row['pot'] = row['role_name'] = None
        row['xf'] = None
        if kind:
            row['ovr'] = m.g(kind, r, 'hFLF')
            role = m.g(kind, r, 'QoMA')
            row['role'] = role
            row['pot'] = pot_tag(m.g(kind, r, 'mBef'))
            row['role_name'] = role_labels(kind, row['pos']).get(role, 'Role %d' % role)
            row['xf'] = m.xf_read(kind, r)
        return row

    def patch(self, i):
        """Refresh one row in place after a non-structural change (edit / revert).
        The detail fields (number, league, hand) are re-read as well: the bulk hand
        op (issue #24) is the only non-structural write that can change one of them.
        A team move still needs the full rebuild that sidx_structural() marks,
        since a patch cannot see a changed team / club / level."""
        if i < 0 or i >= len(self.rows):
            return
        row = self.rows[i]
        row.update(detail_fields(self.m, i))
        self._dyn(i, row)
        row['edited'] = i in self.m.edited
