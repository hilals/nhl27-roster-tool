"""The app says NHL 27 and nothing else, and the roster package installs into the
NHL 27 Faceoff save folder: <Faceoff>\\_SaveData\\PPSA34063\\RosterCustomN, keeping the target slot's own sce_sys."""
import io
import os
import re
import sys
import zipfile

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_ROOT, "tool"))
sys.path.insert(0, os.path.join(_ROOT, "tool", "gui"))

import model
import ops

OLD = re.compile(r"nhl[ -]?2" + "4|CUS" + "A3", re.I)   # split so this file does not match itself


_TEXT = (".py", ".html", ".js", ".css", ".md", ".txt", ".bat", ".ps1", ".yml", ".yaml", ".json", ".toml", ".cfg", ".ini")
_SKIP = {".git", "data", "__pycache__", ".pytest_cache", ".ruff_cache", "dist", "build", "python", "update"}


def test_the_repo_names_no_other_game():
    """Code, tests, docs, packaging and CI only speak of NHL 27 (data/ holds local, git-ignored files)."""
    hits = []
    for root, dirs, files in os.walk(_ROOT):
        dirs[:] = [d for d in dirs if d not in _SKIP or (root == _ROOT and d == "data")]
        for f in files:
            if not f.endswith(_TEXT) or f == "config.json":
                continue
            if os.path.basename(root) == "data" and f != "README.md":    # local data files, never committed
                continue
            p = os.path.join(root, f)
            with open(p, encoding="utf8", errors="replace") as fh:
                for n, line in enumerate(fh, 1):
                    if OLD.search(line):
                        hits.append("%s:%d" % (os.path.relpath(p, _ROOT), n))
    assert hits == []


def test_help_has_an_about_section():
    with open(os.path.join(_ROOT, "tool", "gui", "index.html"), encoding="utf8") as fh:
        html = fh.read()
    about = html[html.index("<h4>About</h4>"):html.index("<h4>Something goes wrong?</h4>")]
    assert "Hilal Shakarchi" in about
    assert 'href="mailto:hilal.shakarchi@gmail.com"' in about
    assert 'href="https://ko-fi.com/hishak"' in about


def test_the_roster_package_installs_into_the_faceoff_save_folder(tmp_path, monkeypatch):
    slot = tmp_path / "_SaveData" / model.TITLE_ID / "RosterCustom1"
    (slot / "sce_sys").mkdir(parents=True)
    for f, b in (("DATA", b"D"), ("INDEX", b"I RosterCustom1"), ("NAME", b"RosterCustom1")):
        (slot / f).write_bytes(b)
    (slot / "sce_sys" / "param.bin").write_bytes(b"Custom Roster 2")
    monkeypatch.setattr(model, "SAVES", str(slot.parent))

    class M:
        slot = "RosterCustom1"
        edited = set()

    name, data = ops.export_package(M(), title="Test")
    assert name.startswith("NHL27-Roster-") and name.endswith("-Test.zip")
    z = zipfile.ZipFile(io.BytesIO(data))
    top = name[:-4]
    assert sorted(n[len(top) + 1:] for n in z.namelist()) == [
        "INSTALL.txt", "install-roster.bat", "install-roster.ps1", "slot/DATA", "slot/INDEX", "slot/NAME"]
    ps1 = z.read(top + "/install-roster.ps1").decode("utf-8-sig")
    txt = z.read(top + "/INSTALL.txt").decode("utf8")
    assert "_SaveData\\PPSA34063" in ps1 and "sce_sys\\param.bin" in ps1        # only slots the game created
    assert ".Replace('RosterCustom1', \"RosterCustom$slot\")" in ps1              # INDEX/NAME follow the target slot
    assert "__" not in ps1.replace("__SRC__", "") and "__" not in txt                 # every placeholder filled
    assert "NHL 27" in txt and "_SaveData\\PPSA34063\\RosterCustomN" in txt and "sce_sys" in txt
