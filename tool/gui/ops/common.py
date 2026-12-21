"""Shared bootstrap + helpers for the ops package (issue #3).

The old single ops.py put tool/ and data/ on sys.path at the top so its code could
import the tool's modules (sync, lineup, ...) no matter where the server started from;
this module keeps that bootstrap so the ops submodules can do the same plain imports.
"""
import os, sys
TOOL = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, TOOL); sys.path.insert(0, os.path.join(TOOL, '..', 'data'))
import eaattr, lineup
G_ = lineup.group

def _label(m, i): return '%s %s' % m.names[i]
def _mark(m, ids, who, what):
    m.edited.update(ids); m.log.append((ids[0], who, what)); m.d._maps = None
    for i in ids: m.sidx_touch(i)   # issue #34: the edited flag of every marked player changed

def _team_of(m, i):
    t = m.d.player_get(i, 'dXSB')
    if not (1 <= t <= 32 or 37 <= t <= 68 or t >= 69): raise ValueError(_label(m, i) + ' is not on a team with a roster row')
    tm = lineup.Team(m, t - 1)
    if tm.row_of(i, t - 1) is None: raise ValueError(_label(m, i) + ' has no roster row on his team')
    return tm, t


def _nk(s): return eaattr._nk(s)

def _spare_fas(m, g, near_ovr):
    """Spare free agents of position group `g` (issue #13): release()'s pool
    rule - a named player with a rating row (a skater's or, since issue #122, a goalie's), on no team, not yet
    bound to any roster row (his wBIz is absent from ZBac), young enough to
    be one (born 1996+, the release() rule) - sorted by overall closeness to
    `near_ovr` (ties by player id, so min-by-closeness picks the same first
    as before the split). release() and the move preview both select from
    this, so what the preview says is exactly what the move does."""
    d = m.d; L = d.L
    keyed = {d.get(L, d.lf, zi, 'ykFq') for zi in range(L.rec_cnt)}
    pool = [p for p in range(d.P.n)
            if m.names[p][1] and d.player_get(p, 'dXSB') == 0 and m.rows(p)[0] is not None
            and d.player_get(p, 'wBIz') not in keyed
            and G_(m.summary(p)['pos']) == g and d.player_get(p, 'qFnd') + 1900 >= 1996]
    return sorted(pool, key=lambda p: (abs(m.summary(p).get('ovr', 0) - near_ovr), p))

RETIRE_OVR = 40     # issue #122: the lowest overall the editor accepts (model.edit: 40-99)

def _lowest_rating(m, i):
    """Set player i's overall to the lowest the editor allows (a retiree: the game's season-time free-agent signings go by
    rating). -> a sentence to append to the move message. A player without a rating row keeps what he has, and says so."""
    try:
        ch = [c for c in m.edit(i, {'ovr': RETIRE_OVR}) if c.startswith('overall')]
    except ValueError as e:
        return ' Rating left as it was: %s.' % e
    return ' Rating set to the lowest (%s).' % ch[0] if ch else ' Rating was already the lowest.'

def _has_row(m, i):
    t = m.d.player_get(i, 'dXSB')
    return t >= 1 and lineup.Team(m, t - 1).row_of(i, t - 1) is not None

def _same_kind(a, b):
    w = ('LW', 'RW'); return a == b or (a in w and b in w)
