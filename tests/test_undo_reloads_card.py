"""Undo / Redo / Revert in Review changes must reload the open player card (issue 20).

Before the fix the list refreshed but the card kept the value just taken back, so pressing
Apply wrote it again. This test runs the real reloadCard() and jAct() from ui.js under node
(skipped when node is not installed) with small stand-ins for the page; all data is synthetic.
"""
import json
import os
import re
import shutil
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
UI_JS = os.path.join(os.path.dirname(HERE), "tool", "gui", "static", "js", "ui.js")

STUBS = r"""
let SEL=null,CUR=null,LOG=[];
const DETAIL={innerHTML:'card'};
const $=s=>s==='#detail'?DETAIL:{};
const PLAYERS={7:{id:7,pot:'HIGH'}};
async function api(p,body){
  LOG.push(p);
  if(p.startsWith('/api/journal/'))return {pending:0,undone:'potential HIGH->MED'};
  const id=+p.split('/').pop();
  if(PLAYERS[id])return PLAYERS[id];
  throw new Error('no such player');
}
function setStatus(){} function say(t,k){LOG.push('say:'+(k||'ok'))}
async function jRefresh(){} function refresh(){}
function render(){LOG.push('render:'+CUR.pot)}
"""


def _run(scenario):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not found in PATH")
    src = open(UI_JS, encoding="utf8").read()
    parts = []
    for name in ("reloadCard", "jAct"):
        m = re.search(r"async function %s\(.*?\n}\r?\n" % name, src, re.S)
        assert m, "%s() not found in ui.js" % name
        parts.append(m.group(0))
    prog = STUBS + "\n".join(parts) + scenario + (
        "\nrun().then(()=>console.log(JSON.stringify({SEL,LOG,detail:DETAIL.innerHTML})))"
        ".catch(e=>{console.error(e);process.exit(1)});")
    res = subprocess.run([node, "-e", prog], capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout)


def test_undo_reloads_the_open_card():
    out = _run("async function run(){SEL=7;await jAct('/api/journal/undo',s=>'Undid');await new Promise(r=>setTimeout(r,0))}")
    assert "/api/player/7" in out["LOG"]
    assert "render:HIGH" in out["LOG"]
    assert out["SEL"] == 7


def test_no_card_open_loads_nothing():
    out = _run("async function run(){SEL=null;await jAct('/api/journal/undo',s=>'Undid');await new Promise(r=>setTimeout(r,0))}")
    assert not any(p.startswith("/api/player/") for p in out["LOG"])


def test_a_player_that_no_longer_loads_closes_the_card_quietly():
    out = _run("async function run(){SEL=99;await jAct('/api/journal/undo',s=>'Undid');await new Promise(r=>setTimeout(r,0))}")
    assert out["SEL"] is None
    assert out["detail"] == '<div class="hint">Select a player.</div>'
    assert "say:err" not in out["LOG"]
