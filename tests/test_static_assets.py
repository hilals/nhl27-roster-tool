"""Tests for the /static/ route and the moved page assets (issue #4 / plan item 04).

No game data needed. The traversal tests exercise the pure path helper, so
they pass even before the static files exist; the asset-consistency tests
(below) cover index.html once its CSS/JS have been moved out of it.
"""
import os
import re
import shutil
import subprocess

import pytest

import server

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
GUI = os.path.join(REPO_ROOT, "tool", "gui")
INDEX = os.path.join(GUI, "index.html")
STATIC = os.path.join(GUI, "static")

LINK_REFS = re.compile(r'<link[^>]+href="([^"]+)"')
SCRIPT_REFS = re.compile(r'<script[^>]+src="([^"]+)"')
# A <script> tag without a src attribute is an inline script body - none may
# remain once the JS has moved to static/js/ (issue #4).
INLINE_SCRIPT = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>")

# The classic scripts must load in this order: each file may reference
# identifiers from the files above it, never from the ones below it.
EXPECTED_SCRIPT_ORDER = [
    "static/js/api.js",
    "static/js/ui.js",
    "static/js/xfinfo.js",   # shared X-Factor tooltip (issue #15); the placement scripts below use XF
    "static/js/players.js",
    "static/js/teams.js",
    "static/js/portraits.js",
    "static/js/lines.js",
    "static/js/tools.js",
"static/js/compare.js",
    "static/js/portraitlib.js",

]

# Path portions of a /static/<path> request that must never resolve to a file
# outside tool/gui/static (or to anything at all).
TRAVERSAL = [
    "..",
    "../server.py",
    "app.css/../../server.py",
    "js/../../../../server.py",
    "js/..",
    "%2e%2e/server.py",         # encoded ..
    "%2e%2e%2fserver.py",      # encoded ../
    "js%2f..%2fserver.py",     # encoded /../
    "..%5c..%5cserver.py",     # encoded Windows backslashes
    "..\\..\\server.py",       # plain Windows backslashes
    "static\\..\\server.py",
    "/etc/passwd",
    "//server.py",
    "C:/Windows/system32/cmd.exe",  # drive-letter absolute
    "D:/x",
    "app\x00.css",              # NUL byte
    "%00",
    "js/api.js\x00",
]


@pytest.mark.parametrize("rel", TRAVERSAL)
def test_static_traversal_rejected(rel):
    assert server.static_path(rel) is None


def test_static_rejects_empty_and_missing():
    assert server.static_path("") is None
    assert server.static_path("missing-file.css") is None  # safe, but not on disk


# --- asset consistency (CSS portion; the JS portion lands with the JS move) ---

def _index_refs(pattern):
    with open(INDEX, encoding="utf-8") as f:
        return pattern.findall(f.read())


def test_link_refs_exist_on_disk():
    refs = _index_refs(LINK_REFS)
    assert refs, "index.html should reference a stylesheet"
    for ref in refs:
        assert ref.startswith("static/"), "stylesheet must live under static/: %r" % ref
        assert os.path.isfile(os.path.join(GUI, ref)), "missing stylesheet %r" % ref


def test_no_inline_style_left():
    with open(INDEX, encoding="utf-8") as f:
        html = f.read()
    assert "<style" not in html, "inline <style> body should have moved to static/app.css"
    assert "</style>" not in html


def test_no_orphan_css_files():
    referenced = {os.path.basename(r) for r in _index_refs(LINK_REFS)}
    on_disk = set()
    for dirpath, _dirs, files in os.walk(STATIC):
        on_disk |= {f for f in files if f.endswith(".css")}
    assert on_disk == referenced, "css on disk %r vs referenced %r" % (sorted(on_disk), sorted(referenced))


def test_script_refs_exist_on_disk_and_in_order():
    refs = _index_refs(SCRIPT_REFS)
    assert refs == EXPECTED_SCRIPT_ORDER, (
        "script tags must reference static/js/ in load order; got %r" % refs)
    for ref in refs:
        assert os.path.isfile(os.path.join(GUI, ref)), "missing script %r" % ref


def test_no_inline_script_left():
    with open(INDEX, encoding="utf-8") as f:
        html = f.read()
    m = INLINE_SCRIPT.search(html)
    assert m is None, "inline <script> body should have moved to static/js/: %r" % html[m.start():m.start() + 60]


def test_no_orphan_js_files():
    referenced = {os.path.basename(r) for r in _index_refs(SCRIPT_REFS)}
    on_disk = set()
    for dirpath, _dirs, files in os.walk(STATIC):
        on_disk |= {f for f in files if f.endswith(".js")}
    assert on_disk == referenced, "js on disk %r vs referenced %r" % (sorted(on_disk), sorted(referenced))


def test_all_js_syntax_valid():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not found in PATH")
    js_dir = os.path.join(STATIC, "js")
    for f in sorted(os.listdir(js_dir)):
        if f.endswith(".js"):
            fp = os.path.join(js_dir, f)
            res = subprocess.run([node, "-c", fp], capture_output=True, text=True)
            assert res.returncode == 0, f"Syntax error in {f}: {res.stderr}"


def test_top_level_dom_listeners_exist_in_html():
    with open(INDEX, "r", encoding="utf-8") as f:
        html = f.read()
    html_ids = set(re.findall(r'id=["\']([a-zA-Z0-9_\-]+)["\']', html))
    js_dir = os.path.join(STATIC, "js")
    for f in sorted(os.listdir(js_dir)):
        if not f.endswith(".js"):
            continue
        fp = os.path.join(js_dir, f)
        with open(fp, "r", encoding="utf-8") as jf:
            for line_no, line in enumerate(jf, 1):
                m = re.match(r'^\$\(["\']#([a-zA-Z0-9_\-]+)["\']\)\.(onclick|onchange|addEventListener)', line)
                if m:
                    el_id = m.group(1)
                    assert el_id in html_ids, f"Top-level listener on #{el_id} in {f}:{line_no} does not exist in index.html"
