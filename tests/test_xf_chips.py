"""X-Factor chips: one chip per ability, styled by the player's level for it (NHL 27).

The chip code is plain JavaScript, so this test runs the XF object from xfinfo.js under
node (skipped when node is not installed). All data here is synthetic.
"""
import json
import os
import re
import shutil
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
XFINFO = os.path.join(os.path.dirname(HERE), "tool", "gui", "static", "js", "xfinfo.js")
META = {"xf_info": {"5": {"name": "Quick Release", "applies_to": "skater", "description": ""},
                    "30": {"name": "Show Stopper", "applies_to": "goalie", "description": "Own-words text."}},
        "xf_levels": {"1": "Specialist", "2": "All-Star", "3": "Elite"}}


def _run(expr):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not found in PATH")
    src = open(XFINFO, encoding="utf8").read()
    m = re.search(r"const XF=\{.*?\n\};", src, re.S)
    assert m, "XF object not found in xfinfo.js"
    prog = ("const META=%s;const esc=s=>String(s);" % json.dumps(META)) + m.group(0) + ";console.log(JSON.stringify(%s));" % expr
    res = subprocess.run([node, "-e", prog], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout)


def _levels(html):
    return re.findall(r'class="xfchip lvl(\d)"', html)


def test_one_chip_per_ability_with_its_level():
    html = _run('XF.chips(%s)' % json.dumps({"kind": "S", "xf": [{"code": 18, "level": 1}, {"code": 5, "level": 2}, {"code": 20, "level": 3}]}))
    assert _levels(html) == ["1", "2", "3"]
    assert 'data-xf-code="5"' in html and 'data-xf-level="2"' in html and ">Quick Release<" in html


def test_unknown_code_falls_back_to_a_name():
    html = _run('XF.chips(%s)' % json.dumps({"kind": "S", "xf": [{"code": 11, "level": 1}]}))
    assert "Unknown ability (code 11)" in html


def test_player_with_no_abilities_has_no_chips():
    assert _run('XF.chips(%s)' % json.dumps({"kind": "S", "xf": []})) == ""
    assert _run('XF.chips(%s)' % json.dumps({"kind": "S"})) == ""


def test_accessible_label_names_the_level():
    assert _run('XF.a11y(5,2)') == "Quick Release (All-Star), skater ability"
    assert _run('XF.a11y(30,3)') == "Show Stopper (Elite), goalie ability — Own-words text."
    assert _run('XF.levelName(3)') == "Elite"
