"""Apply in the Replace players dialog always does something (issue 23 follow-up).

Apply used to stay greyed out until Preview was pressed, so picking two players and pressing
Apply did nothing. replaceGo() now checks the picks itself when they changed since the last
check, shows the result, and writes only when the check allows it. This runs the real function
from teams.js under node (skipped when node is not installed); all data is synthetic.
"""
import json
import os
import re
import shutil
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
TEAMS_JS = os.path.join(os.path.dirname(HERE), "tool", "gui", "static", "js", "teams.js")

STUBS = r"""
let LOG=[],SHOWN=[],OK=true;
async function api(p,body){
  LOG.push((body&&body.apply?'apply ':'check ')+JSON.stringify(body.pairs));
  if(body.apply)return {message:'done',pending:1};
  return {swaps:[],errors:OK?[]:['not allowed'],can_apply:OK};
}
const show=pv=>SHOWN.push(pv.errors.join('|')||'ok');
"""


def _run(scenario):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not found in PATH")
    src = open(TEAMS_JS, encoding="utf8").read()
    m = re.search(r"async function replaceGo\(.*?\n}\r?\n", src, re.S)
    assert m, "replaceGo() not found in teams.js"
    prog = STUBS + m.group(0) + scenario + (
        "\nrun().then(res=>console.log(JSON.stringify({res,LOG,SHOWN})))"
        ".catch(e=>{console.error(e);process.exit(1)});")
    res = subprocess.run([node, "-e", prog], capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout)


def test_apply_without_a_preview_checks_then_writes():
    out = _run("async function run(){return replaceGo(343,[[1,2]],null,show)}")
    assert out["LOG"] == ["check [[1,2]]", "apply [[1,2]]"]
    assert out["SHOWN"] == ["ok"]
    assert out["res"]["message"] == "done"


def test_apply_after_a_matching_preview_writes_without_checking_again():
    out = _run("async function run(){return replaceGo(343,[[1,2]],{key:'[[1,2]]',pv:{can_apply:true}},show)}")
    assert out["LOG"] == ["apply [[1,2]]"]


def test_picks_changed_since_the_preview_are_checked_again():
    out = _run("async function run(){return replaceGo(343,[[1,3]],{key:'[[1,2]]',pv:{can_apply:true}},show)}")
    assert out["LOG"] == ["check [[1,3]]", "apply [[1,3]]"]


def test_a_refused_change_is_shown_and_nothing_is_written():
    out = _run("async function run(){OK=false;return replaceGo(343,[[1,2]],null,show)}")
    assert out["LOG"] == ["check [[1,2]]"]
    assert out["SHOWN"] == ["not allowed"]
    assert out["res"] is None


def test_nothing_picked_says_so_without_calling_the_server():
    out = _run("async function run(){return replaceGo(343,[],null,show)}")
    assert out["LOG"] == []
    assert out["SHOWN"] == ["Pick a player to take off and one to put on."]
    assert out["res"] is None
