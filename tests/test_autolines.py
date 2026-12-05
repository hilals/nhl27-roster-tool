"""autolines regression (issue #17): a match on row 0 must count as a match.

The forward re-deal picked its player with `next((...), None) or left[0]`. A row
index of 0 is falsy, so when the player that matches a bundle sits on row 0 and
another row sorts first in the deal order, the `or left[0]` fallback dealt the
bundle to the wrong row. The stand-ins below are the minimum autolines reads
from: the lineup object (bits / eg / ep / block / row_class), the plan (info /
occ / created) and Skaters (score). No save file, no network.
"""
import lines

A, B = 100, 101          # the centre bundle and the wing bundle (slot flag ids)


class _Sy:
    """Minimal stand-in for the lineup object autolines reads from."""

    def __init__(self, rows_by_team, team_of, flags, dressed):
        self.bits = [100 + i for i in range(67)]      # 66 slot flags; index 66 = the dressed flag
        self.d = None
        self._rows = rows_by_team
        self._team = team_of
        self._flags = flags                           # (row, bit) -> 0/1
        self._on = dressed                            # row -> dressed 0/1

    def eg(self, r, b):
        if b == 'dXSB': return self._team[r]
        if b == self.bits[66]: return self._on.get(r, 0)
        return self._flags.get((r, b), 0)

    def ep(self, r, b, v):
        if b == self.bits[66]: self._on[r] = v
        else: self._flags[(r, b)] = v

    def block(self, t): return self._rows[t]

    def row_class(self, r): return 'F'


class _Sk:
    """Stand-in for newplayers.Skaters: a fixed score per player."""

    def __init__(self, scores): self._s = scores

    def score(self, p): return self._s.get(p)


def test_forward_bundle_goes_to_the_matching_row_even_on_row_zero(monkeypatch):
    # Team 0: row 0 = centre (id 10, ovr 90), row 1 = left wing (id 11, ovr 95).
    # The wing sorts first in the deal order (95 > 90), so left = [1, 0].
    # Team 1: rows 5 and 6 = centres (ids 12, 13, ovr 99) both holding A, which
    # makes A the more important bundle league-wide (imp 96 > 95), so the
    # centre bundle is dealt FIRST - and its only match on team 0 is row 0.
    sy = _Sy({0: [0, 1], 1: [5, 6]},
             {0: 1, 1: 1, 5: 2, 6: 2},
             {(0, A): 1, (1, B): 1, (5, A): 1, (6, A): 1},
             {0: 1, 1: 1, 5: 1, 6: 1})
    plan = {'info': {10: {'target': 0, 'rec': [0, 0, 0, 0, 'C']},
                     11: {'target': 0, 'rec': [0, 0, 0, 0, 'L']},
                     12: {'target': 1, 'rec': [0, 0, 0, 0, 'C']},
                     13: {'target': 1, 'rec': [0, 0, 0, 0, 'C']}},
            'occ': {0: 10, 1: 11, 5: 12, 6: 13},
            'created': set()}
    monkeypatch.setattr(lines, 'Skaters', lambda s: _Sk({10: 90, 11: 95, 12: 99, 13: 99}))
    # teams=[0]: only team 0 is re-dealt; the reach of the cls == 'F' branch is
    # proven by the assertions below - they can only pass if the forward re-deal
    # ran and assigned the bundles to the matching rows.
    lines.autolines(sy, plan, log=lambda msg: None, teams=[0])
    assert sy.eg(0, A) == 1 and sy.eg(0, B) == 0, 'row 0 (the centre) must keep the centre bundle'
    assert sy.eg(1, B) == 1 and sy.eg(1, A) == 0, 'row 1 (the wing) must get the wing bundle'
    # the other team was not touched (teams=[0])
    assert sy.eg(5, A) == 1 and sy.eg(6, A) == 1