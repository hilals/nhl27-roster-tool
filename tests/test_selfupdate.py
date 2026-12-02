"""One-click update (tool/gui/selfupdate.py). Everything runs on throwaway folders and in-memory "downloads":
no network, no real install folder, no roster saves. The Windows-only test runs the real batch helper on a fake install."""
import hashlib
import io
import os
import re
import subprocess
import sys
import zipfile

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_REPO, "tool"))
sys.path.insert(0, os.path.join(_REPO, "tool", "gui"))
sys.path.insert(0, _HERE)

import selfupdate  # noqa: E402
import server as servermod  # noqa: E402
import update_check  # noqa: E402
from test_move_to import req, srv  # noqa: E402,F401

PFX = selfupdate.DOWNLOAD_PREFIX
TOP = "nhl24-roster-editor-v2099.01"
ZIP = TOP + ".zip"


def make_zip(path, version="2099.01", top=TOP, extra=None, skip=()):
    files = {"tool/gui/version.py": "__version__ = '%s'\n" % version, "tool/gui/server.py": "print(1)\n",
             "run_gui.bat": "@echo off\r\n", "python/python.exe": "MZ", "data/xfactors.json": "{}\n"}
    files.update(extra or {})
    with zipfile.ZipFile(path, "w") as z:
        for n, c in files.items():
            if n not in skip:
                z.writestr(top + "/" + n if top else n, c)
    return path


def info(**kw):
    d = {"update": True, "latest": "v2099.01", "assets": [
        {"name": ZIP, "url": PFX + "v2099.01/" + ZIP, "size": 10},
        {"name": ZIP + ".sha256", "url": PFX + "v2099.01/" + ZIP + ".sha256", "size": 90}]}
    d.update(kw)
    return d


class Net:
    """Stands in for urlopen: serves bytes by URL."""
    def __init__(self, files):
        self.files, self.asked = files, []

    def __call__(self, request, timeout=None):
        self.asked.append(request.full_url)
        return io.BytesIO(self.files[request.full_url])


def net_for(tmp_path, version="2099.01", good_hash=True):
    z = make_zip(str(tmp_path / "rel.zip"), version=version)
    data = open(z, "rb").read()
    h = hashlib.sha256(data).hexdigest() if good_hash else "0" * 64
    return Net({PFX + "v2099.01/" + ZIP: data, PFX + "v2099.01/" + ZIP + ".sha256": ("%s  %s\r\n" % (h, ZIP)).encode()})


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = tmp_path / "install"
    (r / "python").mkdir(parents=True)
    (r / "python" / "python.exe").write_bytes(b"MZ")
    monkeypatch.setattr(selfupdate, "supported", lambda root=None: True)
    return r


# ------------------------------------------------------------------ asset choice and checksum

def test_pick_assets_needs_a_zip_and_its_checksum_from_this_repo():
    zip_a, sum_a = selfupdate.pick_assets(info()["assets"])
    assert zip_a["name"] == ZIP and sum_a["name"] == ZIP + ".sha256"
    assert selfupdate.pick_assets(info()["assets"][:1]) is None                     # no checksum published
    foreign = [dict(a, url=a["url"].replace("github.com/hilals", "github.com/evil")) for a in info()["assets"]]
    assert selfupdate.pick_assets(foreign) is None                                   # not this repository
    odd = [dict(a, name=a["name"].replace("nhl24-roster-editor", "something")) for a in info()["assets"]]
    assert selfupdate.pick_assets(odd) is None
    assert selfupdate.pick_assets([]) is None and selfupdate.pick_assets(None) is None


def test_parse_checksum():
    h = "ab" * 32
    assert selfupdate.parse_checksum("%s  %s\r\n" % (h.upper(), ZIP), ZIP) == h
    assert selfupdate.parse_checksum(h, ZIP) == h
    with pytest.raises(selfupdate.UpdateError):
        selfupdate.parse_checksum("%s  other.zip" % h, ZIP)
    with pytest.raises(selfupdate.UpdateError):
        selfupdate.parse_checksum("not a hash", ZIP)
    with pytest.raises(selfupdate.UpdateError):
        selfupdate.parse_checksum("", ZIP)


def test_can_update_only_when_supported_and_newer(root, monkeypatch):
    assert selfupdate.can_update(info()) is True
    assert selfupdate.can_update(info(update=False)) is False
    assert selfupdate.can_update(info(assets=[])) is False
    monkeypatch.setattr(selfupdate, "supported", lambda root=None: False)
    assert selfupdate.can_update(info()) is False


def test_supported_is_false_from_a_source_checkout(tmp_path):
    (tmp_path / "tool").mkdir()
    assert selfupdate.supported(str(tmp_path)) is False


# ------------------------------------------------------------------ unpacking

def test_safe_unpack_accepts_the_release_shape(tmp_path):
    z = make_zip(str(tmp_path / "ok.zip"))
    new_root = selfupdate.safe_unpack(z, str(tmp_path / "out"))
    assert os.path.isfile(os.path.join(new_root, "tool", "gui", "version.py"))
    assert selfupdate.read_version(new_root) == "2099.01"


@pytest.mark.parametrize("bad", ["../evil.txt", "..\\evil.txt", "C:/evil.txt", "/abs/evil.txt"])
def test_safe_unpack_refuses_paths_that_escape(tmp_path, bad):
    z = str(tmp_path / "bad.zip")
    make_zip(z)
    with zipfile.ZipFile(z, "a") as zf:
        zf.writestr(bad, "x")
    with pytest.raises(selfupdate.UpdateError):
        selfupdate.safe_unpack(z, str(tmp_path / "out"))
    assert not (tmp_path / "evil.txt").exists()


def test_safe_unpack_refuses_zips_that_are_not_the_tool(tmp_path):
    with pytest.raises(selfupdate.UpdateError):
        selfupdate.safe_unpack(make_zip(str(tmp_path / "a.zip"), skip=("python/python.exe",)), str(tmp_path / "o1"))
    with pytest.raises(selfupdate.UpdateError):
        selfupdate.safe_unpack(make_zip(str(tmp_path / "b.zip"), top=""), str(tmp_path / "o2"))      # no single program folder


# ------------------------------------------------------------------ prepare

def test_prepare_downloads_verifies_and_unpacks(root, tmp_path):
    net = net_for(tmp_path)
    r = selfupdate.prepare(info(), root=str(root), opener=net)
    assert r["version"] == "2099.01" and os.path.isfile(os.path.join(r["new_root"], "run_gui.bat"))
    assert os.path.normpath(r["new_root"]).startswith(os.path.normpath(str(root / "update")))
    assert net.asked == [PFX + "v2099.01/" + ZIP, PFX + "v2099.01/" + ZIP + ".sha256"]
    assert not (root / "update" / ZIP).exists(), "the downloaded zip is removed once unpacked"


def test_prepare_throws_away_a_download_that_fails_its_checksum(root, tmp_path):
    with pytest.raises(selfupdate.UpdateError) as e:
        selfupdate.prepare(info(), root=str(root), opener=net_for(tmp_path, good_hash=False))
    assert "checksum" in str(e.value)
    assert not (root / "update" / ZIP).exists() and not (root / "update" / "new").exists()


def test_prepare_refuses_a_zip_of_another_version(root, tmp_path):
    with pytest.raises(selfupdate.UpdateError) as e:
        selfupdate.prepare(info(), root=str(root), opener=net_for(tmp_path, version="2098.01"))
    assert "2098.01" in str(e.value)


def test_prepare_refuses_an_oversized_download(root, tmp_path, monkeypatch):
    monkeypatch.setattr(selfupdate, "MAX_ZIP", 10)
    with pytest.raises(selfupdate.UpdateError):
        selfupdate.prepare(info(), root=str(root), opener=net_for(tmp_path))


def test_prepare_refuses_when_nothing_to_do(root, tmp_path, monkeypatch):
    with pytest.raises(selfupdate.UpdateError):
        selfupdate.prepare(info(update=False), root=str(root), opener=net_for(tmp_path))
    with pytest.raises(selfupdate.UpdateError):
        selfupdate.prepare(info(assets=[]), root=str(root), opener=net_for(tmp_path))
    monkeypatch.setattr(selfupdate, "supported", lambda root=None: False)
    with pytest.raises(selfupdate.UpdateError):
        selfupdate.prepare(info(), root=str(root), opener=net_for(tmp_path))


# ------------------------------------------------------------------ the helper

def test_helper_script_keeps_settings_and_backs_up_first(tmp_path):
    s = selfupdate.helper_script(str(tmp_path / "app"), str(tmp_path / "app" / "update" / "new" / TOP), 4242)
    assert "4242" in s and "config.json slot_names.json" in s
    assert s.index("update\\previous") < s.index('robocopy.exe" "%NEW%"')           # back up before copying
    assert "/MIR" not in s and "/PURGE" not in s.upper()                           # nothing is ever deleted from the install
    assert s.count("\r\n") > 10 and "\n" not in s.replace("\r\n", "")


def test_apply_starts_the_helper_detached(root, tmp_path):
    new_root = selfupdate.safe_unpack(make_zip(str(tmp_path / "z.zip")), str(root / "update" / "new"))
    calls = []
    script = selfupdate.apply(new_root, root=str(root), pid=1234, popen=lambda *a, **k: calls.append((a, k)))
    assert os.path.isfile(script) and calls
    assert calls[0][0][0][:2] == ["cmd.exe", "/c"] and calls[0][1]["creationflags"] & 0x08000000
    with pytest.raises(selfupdate.UpdateError):
        selfupdate.apply(str(tmp_path / "nothing"), root=str(root), pid=1, popen=lambda *a, **k: None)


@pytest.mark.skipif(os.name != "nt", reason="the helper is a Windows batch file")
def test_helper_swaps_files_keeps_settings_and_backs_up(tmp_path):
    root = tmp_path / "app"
    for rel, text in {"tool/gui/version.py": "__version__ = '1'\n", "data/xfactors.json": "old", "data/mine.txt": "mine",
                      "config.json": '{"saves": "X"}', "slot_names.json": '{"a": 1}'}.items():
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf8")
    new_root = selfupdate.safe_unpack(make_zip(str(tmp_path / "z.zip"), version="2",
                                               extra={"config.json": "SHIPPED", "data/xfactors.json": "new", "docs/new.md": "n"}),
                                      str(root / "update" / "new"))
    script = selfupdate.helper_script(str(root), new_root, 999999)               # a pid that is not running: no waiting
    script = "\r\n".join(l for l in script.split("\r\n") if not l.startswith("start "))      # do not launch the fake editor
    path = root / "update" / "apply_update.cmd"
    path.write_text(script, encoding="ascii", newline="")
    subprocess.run(["cmd.exe", "/c", str(path)], check=True, timeout=60)
    read = lambda rel: (root / rel).read_text(encoding="utf8")                   # noqa: E731
    assert "'2'" in read("tool/gui/version.py") and read("data/xfactors.json") == "new" and read("docs/new.md") == "n"
    assert read("config.json") == '{"saves": "X"}' and read("slot_names.json") == '{"a": 1}'        # settings untouched
    assert read("data/mine.txt") == "mine"                                                           # nothing deleted
    assert "'1'" in read("update/previous/tool/gui/version.py")                            # the old version is kept
    assert "Updated." in read("update/update.log")
    assert not (root / "update" / "new").exists(), "the unpacked update is cleaned up after a good swap"


# ------------------------------------------------------------------ server routes and page wiring

def test_prepare_route_explains_when_this_copy_cannot_update(srv, monkeypatch):
    monkeypatch.setattr(update_check, "check", lambda **kw: info())
    code, r = req(srv, "/api/update/prepare", {})
    assert code == 400 and "cannot update itself" in r["error"]       # a source checkout: supported() is False here


def test_apply_route_needs_a_prepared_update_and_no_unsaved_edits(srv):
    servermod.STATE["upd"] = None
    code, r = req(srv, "/api/update/apply", {})
    assert code == 409 and "no prepared update" in r["error"]
    old = servermod.STATE["m"]
    try:
        servermod.STATE["m"] = type("M", (), {"edited": {1}})()
        servermod.STATE["upd"] = {"new_root": "x", "version": "9"}
        code, r = req(srv, "/api/update/apply", {})
        assert code == 409 and "unsaved" in r["error"]
    finally:
        servermod.STATE["m"], servermod.STATE["upd"] = old, None


def test_update_check_route_reports_can_update(srv, monkeypatch):
    monkeypatch.setattr(update_check, "check", lambda **kw: info())
    monkeypatch.setattr(selfupdate, "supported", lambda root=None: True)
    code, r = req(srv, "/api/update-check")
    assert r["can_update"] is True
    monkeypatch.setattr(selfupdate, "supported", lambda root=None: False)
    assert req(srv, "/api/update-check")[1]["can_update"] is False


def test_page_offers_update_now_only_when_the_server_says_so():
    ui = open(os.path.join(_REPO, "tool", "gui", "static", "js", "ui.js"), encoding="utf8").read()
    assert "r.can_update" in ui and "updNow" in ui
    assert "/api/update/prepare" in ui and "/api/update/apply" in ui
    assert re.search(r"st\.edited", ui), "the page refuses to update with unsaved edits"


@pytest.mark.skipif(os.name != "nt", reason="the helper is a Windows batch file")
def test_helper_waits_for_the_editor_to_exit_before_touching_files(tmp_path):
    import time
    root = tmp_path / "app"
    (root / "tool" / "gui").mkdir(parents=True)
    (root / "tool" / "gui" / "version.py").write_text("__version__ = '1'\n", encoding="utf8")
    new_root = selfupdate.safe_unpack(make_zip(str(tmp_path / "z.zip"), version="2"), str(root / "update" / "new"))
    editor = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"])          # stands in for the running editor
    script = selfupdate.helper_script(str(root), new_root, editor.pid)
    script = "\r\n".join(line for line in script.split("\r\n") if not line.startswith("start "))
    path = root / "update" / "apply_update.cmd"
    path.write_text(script, encoding="ascii", newline="")
    helper = subprocess.Popen(["cmd.exe", "/c", str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              creationflags=selfupdate_flags())
    try:
        time.sleep(2)
        assert helper.poll() is None, "the helper must still be waiting while the editor runs"
        assert "'1'" in (root / "tool" / "gui" / "version.py").read_text(encoding="utf8")
        editor.wait(timeout=20)
        helper.wait(timeout=60)
    finally:
        editor.kill()
        helper.kill()
    assert "'2'" in (root / "tool" / "gui" / "version.py").read_text(encoding="utf8")


def selfupdate_flags():
    return 0x00000200 | 0x08000000          # the same flags apply() starts the helper with (own hidden console)


def test_prepare_keeps_the_backup_of_the_last_update(root, tmp_path):
    (root / "update" / "previous").mkdir(parents=True)
    (root / "update" / "previous" / "keep.txt").write_text("old version", encoding="utf8")
    (root / "update" / "leftover.zip").write_bytes(b"x")
    selfupdate.prepare(info(), root=str(root), opener=net_for(tmp_path))
    assert (root / "update" / "previous" / "keep.txt").read_text(encoding="utf8") == "old version"
    assert not (root / "update" / "leftover.zip").exists()
