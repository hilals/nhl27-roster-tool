"""The player list header must have the same columns as its rows (found as a wrapped OVR header).

The rows only have a Club cell in club mode (any view other than the NHL roster, or a league picked).
The header used to always include it, so in the default NHL roster view it had one cell too many:
OVR wrapped onto a second line and every header sat one column to the left of its data. The header
columns come from listCols() in players.js, which this test runs under node (skipped when node is not
installed). All data here is synthetic.
"""
import json
import os
import re
import shutil
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
PLAYERS_JS = os.path.join(os.path.dirname(HERE), "tool", "gui", "static", "js", "players.js")


def _cols(club_mode):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not found in PATH")
    src = open(PLAYERS_JS, encoding="utf8").read()
    m = re.search(r"const listCols=.*?;\r?\n", src, re.S)
    assert m, "listCols() not found in players.js"
    prog = m.group(0) + "console.log(JSON.stringify(listCols(%s).map(c=>c[0])));" % json.dumps(club_mode)
    res = subprocess.run([node, "-e", prog], capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout)


def test_nhl_roster_header_has_no_club_column():
    assert _cols(False) == ["name", "pos", "age", "role", "pot", "ovr"]


def test_club_mode_header_adds_the_club_column_after_the_name():
    assert _cols(True) == ["name", "club", "pos", "age", "role", "pot", "ovr"]
