"""Lines of national, classic and PWHL teams can be edited (issue 22).

These teams' roster rows hold players of other clubs: Team Canada's rows point at NHL players. Their lines are
markers on the team's own rows, so the lines editor reads each slot's player from the row (lineup._who) and
writes only the team's own rows. The repair tools (Repair lines, Repair line spots) and the offseason wizard
keep leaving them alone: the leagues get no roster rules, only leagues.lines_from_rows.

The registry tests need no save. The real-save tests (skipped without NHL27_TEST_SAVE) work on a copy of a
test slot in memory: nothing is written back. They assert counts, clubs and bytes, not player names.
"""
import pytest

import leagues


def test_registry_lines_editable_leagues():
    on = {k for k, lg in leagues.LEAGUES.items() if leagues.lines_editable(lg)}
    assert {'classic', 'national', 'pwhl', 'nhl', 'ahl', 'echl'} <= on
    assert not {'chel', 'circuit', 'circuit_9', 'unknown'} & on
    for k in ('classic', 'national', 'pwhl'):
        lg = leagues.LEAGUES[k]
        assert lg.lines_from_rows and lg.roster_rules is None   # no roster rules: the offseason and repairs skip them
    assert not any(lg.lines_from_rows for k, lg in leagues.LEAGUES.items() if k not in ('classic', 'national', 'pwhl'))


# ---- real save (skipped without NHL27_TEST_SAVE)

CANADA, USA, MIXED_UP, PWHL = 320, 338, 323, 382


def _model(real_save):
    import os
    import model
    model.SAVES = os.path.dirname(real_save)
    return model.Model(os.path.basename(real_save))


def test_real_save_lines_window_lists_the_rows_players(real_save):
    import ops
    m = _model(real_save)
    st = ops.lines_state(m, CANADA)
    assert st['league'] == 'national' and st['real_lines'] is True
    assert len(st['players']) == 28
    assert all(p['name'].endswith(')') for p in st['players'])        # every player shown with his club
    ids = {p['id'] for p in st['players']}
    assert all(x in ids for x in st['default']['F'] + st['default']['D'] + st['default']['G'])
    assert all(1 <= m.d.player_get(x, 'dXSB') <= 32 for x in st['default']['F'])   # the forwards belong to NHL clubs
    for team in (USA, PWHL):
        assert ops.lines_state(m, team)['real_lines'] is True


def test_real_save_setting_canada_lines_touches_only_canadas_rows(real_save):
    import ops
    m = _model(real_save)
    d = m.d
    st = ops.lines_state(m, CANADA)
    F, D, G = list(st['default']['F']), list(st['default']['D']), list(st['default']['G'])
    F[1], F[4] = F[4], F[1]                                           # swap the first- and second-line centres
    before = bytes(d.db)
    ops.set_lines(m, CANADA, F, D, G)
    after = bytes(d.db)
    assert before != after
    E = d.E
    changed_rows = set()
    for off in (i for i in range(len(before)) if before[i] != after[i]):
        assert E.rec0 <= off < E.rec0 + E.cap * E.rs, 'a byte outside the roster-row table changed: %d' % off
        changed_rows.add((off - E.rec0) // E.rs)
    assert changed_rows
    assert all(d.get(E, d.ef, r, 'dXSB') == CANADA - 1 for r in changed_rows)   # only Canada's own rows
    st2 = ops.lines_state(m, CANADA)
    assert st2['default']['F'] == F and st2['default']['D'] == D and st2['default']['G'] == G
    import lineup
    assert lineup.check_team(m, CANADA - 1) == []


def test_real_save_mixed_up_team_is_refused_without_a_write(real_save):
    import ops
    m = _model(real_save)
    st = ops.lines_state(m, MIXED_UP)
    assert st['real_lines'] is False and st['lines_problem']
    before = bytes(m.d.db)
    F = [p['id'] for p in st['players'] if p['group'] == 'F'][:12]
    D = [p['id'] for p in st['players'] if p['group'] == 'D'][:6]
    G = [p['id'] for p in st['players'] if p['group'] == 'G'][:2]
    with pytest.raises(ValueError):
        ops.set_lines(m, MIXED_UP, F, D, G)
    assert bytes(m.d.db) == before


def test_real_save_repair_tools_refuse_row_read_teams(real_save):
    import ops
    m = _model(real_save)
    for fn in (ops.lines_repair_preview, ops.spots_repair_preview):
        with pytest.raises(ValueError, match="can't be repaired automatically"):
            fn(m, CANADA)
