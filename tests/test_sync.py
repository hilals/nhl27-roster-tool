"""Checks on the team index mapping in tool/sync.py.

TRI_TEAM0 maps club abbreviations to the 0-based team numbers the save uses;
every line/roster edit resolves teams through it, so it must stay exact.
plan item 01.
"""
import sync


def test_tri_team0_covers_all_32_teams():
    assert len(sync.TRI_TEAM0) == 32
    assert set(sync.TRI_TEAM0.values()) == set(range(32))


def test_team_name_is_the_exact_inverse():
    assert sync.TEAM_NAME == {v: k for k, v in sync.TRI_TEAM0.items()}
