"""Backups: listing, retention and trash in model.py, plus the server routes (issue #30).

Everything runs against dummy folders under tmp_path; the real RosterBackups and
the real config are never touched. The OS-trash call is exercised through a
recording stub, so no file is ever really moved to the Recycle Bin by the tests.
"""
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request

import pytest

# Add repo directories to sys.path (this module is imported first under `unittest discover`)
HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO_ROOT, "tool"))
sys.path.insert(0, os.path.join(REPO_ROOT, "tool", "gui"))

import model

_MISSING = object()

MODEL_GLOBALS = ("SAVES", "BACKUPS", "PORT_DIR", "WRITABLE", "PROTECTED", "PATH_INFO", "CONFIG", "GAME_DIR",
                 "MAIN_SLOT", "BACKUP_KEEP", "DEFAULT_BACKUP_KEEP")


@pytest.fixture
def model_state():
    """Save and restore every module global these tests may clobber."""
    saved = {name: getattr(model, name, _MISSING) for name in MODEL_GLOBALS}
    yield
    for name, value in saved.items():
        if value is _MISSING:
            if hasattr(model, name):
                delattr(model, name)
        else:
            setattr(model, name, value)


@pytest.fixture(autouse=True)
def plain_labels(monkeypatch):
    # this machine's slot_names.json carries nicknames; tests must not depend on them
    monkeypatch.setattr(model, "_nicknames", lambda: {})


@pytest.fixture
def bk_tree(tmp_path):
    """A game folder with two dummy slots and a RosterBackups folder to seed."""
    game = tmp_path / "game"
    saves = game / "user" / "home" / "1000" / "savedata" / "PPSA34063"
    for n in ("RosterCustom0", "RosterCustom5"):
        slot = saves / n
        slot.mkdir(parents=True)
        (slot / "DATA").write_bytes(b"")
    bks = game / "RosterBackups"
    bks.mkdir()

    def seed(name, slot, data_size, age):
        d = bks / name
        d.mkdir()
        (d / "DATA").write_bytes(b"x" * data_size)
        (d / "INDEX").write_bytes(b"i")
        (d / "NAME").write_bytes(slot.encode())
        t = time.time() - age
        os.utime(d, (t, t))

    return {"game": game, "saves": saves, "bks": bks, "seed": seed}


# ---- list_backups ----------------------------------------------------------

def test_list_backups_reports_size_kind_slot_and_old(model_state, bk_tree):
    seed = bk_tree["seed"]
    seed("before_gui_RosterCustom5_20260103_100000", "RosterCustom5", 300, 100)
    seed("before_copy_RosterCustom5_20260102_100000", "RosterCustom5", 200, 200)
    seed("before_gui_RosterCustom5_20260101_100000", "RosterCustom5", 100, 300)
    seed("mystery_thing", "", 10, 400)
    (bk_tree["bks"] / "notabackup").mkdir()      # no DATA/INDEX/NAME: not a backup
    model.SAVES = str(bk_tree["saves"]); model.BACKUPS = str(bk_tree["bks"])
    model.BACKUP_KEEP = 2
    bs = model.list_backups()
    assert [b["name"] for b in bs] == [
        "before_gui_RosterCustom5_20260103_100000",
        "before_copy_RosterCustom5_20260102_100000",
        "before_gui_RosterCustom5_20260101_100000",
        "mystery_thing",
    ]
    newest, middle, oldest, mystery = bs
    assert newest["kind"] == "before_gui" and newest["slot"] == "RosterCustom5"
    assert newest["from"] == "Custom Roster 6"      # RosterCustom5 is the game's "Custom Roster 6"
    assert newest["size"] == 300 + 1 + len("RosterCustom5")
    assert oldest["kind"] == "before_gui" and middle["kind"] == "before_copy"
    assert oldest["size"] == 100 + 1 + len("RosterCustom5")
    # keep 2 per slot: the oldest RC5 backup is marked old; the others are not
    assert [b["old"] for b in bs] == [False, False, True, False]
    assert mystery["slot"] == "" and mystery["kind"] == "" and mystery["size"] == 10 + 1
    assert "when" in newest

def test_list_backups_without_a_backups_folder_is_empty(model_state, tmp_path):
    model.BACKUPS = str(tmp_path / "does-not-exist")
    assert model.list_backups() == []

def test_backups_without_a_known_slot_are_never_auto_old(model_state, bk_tree):
    seed = bk_tree["seed"]
    for i in range(5):
        seed("orphan_%d" % i, "", 1, 100 - i * 10)
    model.BACKUPS = str(bk_tree["bks"]); model.BACKUP_KEEP = 1
    bs = model.list_backups()
    assert bs and all(b["old"] is False for b in bs)


# ---- main_slot / backup_keep -----------------------------------------------

def test_main_slot_points_at_rc0_when_it_exists(model_state, bk_tree):
    model.SAVES = str(bk_tree["saves"])
    assert model.main_slot() == "RosterCustom0"
    os.remove(str(bk_tree["saves"] / "RosterCustom0" / "DATA"))
    assert model.main_slot() is None
    model.SAVES = ""
    assert model.main_slot() is None

def test_set_backup_keep_persists_and_validates(model_state, tmp_path):
    model.CONFIG = str(tmp_path / "config.json")
    assert model.set_backup_keep(5) == 5
    assert model.BACKUP_KEEP == 5
    assert json.load(open(model.CONFIG, encoding="utf8"))["backup_keep"] == 5
    assert model.set_backup_keep("7") == 7          # numeric strings are fine
    assert model.set_backup_keep(1000) == 1000
    for bad in (0, 1001, "abc", None):
        with pytest.raises(ValueError):
            model.set_backup_keep(bad)

def test_configure_reads_backup_keep_from_config(model_state, bk_tree):
    cfg = bk_tree["game"] / "config.json"
    cfg.write_text(json.dumps({"saves": str(bk_tree["saves"]), "backup_keep": 3}), encoding="utf8")
    model.CONFIG = str(cfg)
    info = model.configure(str(bk_tree["saves"]))
    assert info["ok"] is True
    assert model.BACKUP_KEEP == 3

def test_configure_falls_back_to_default_on_bad_backup_keep(model_state, bk_tree, tmp_path):
    for bad in (0, 1001, "banana"):
        cfg = tmp_path / ("cfg%s.json" % bad)
        cfg.write_text(json.dumps({"saves": str(bk_tree["saves"]), "backup_keep": bad}), encoding="utf8")
        model.CONFIG = str(cfg)
        model.configure(str(bk_tree["saves"]))
        assert model.BACKUP_KEEP == model.DEFAULT_BACKUP_KEEP


# ---- trash_backups ----------------------------------------------------------

def test_trash_backups_sends_only_real_folders_inside_backups(model_state, bk_tree, monkeypatch):
    d = bk_tree["bks"] / "before_gui_RosterCustom5_20260101_100000"
    d.mkdir()
    model.BACKUPS = str(bk_tree["bks"])
    seen = []
    monkeypatch.setattr(model, "_os_trash", lambda paths: seen.extend(paths))
    paths = model.trash_backups(["before_gui_RosterCustom5_20260101_100000"])
    assert paths == [str(d)] and seen == [str(d)]
    with pytest.raises(ValueError, match="no such backup"):
        model.trash_backups(["never_made_here"])
    # a traversal-ish name is reduced to its basename and rejected outside RosterBackups
    with pytest.raises(ValueError):
        model.trash_backups(["../saves/RosterCustom0"])
    assert seen == [str(d)]      # nothing extra was ever sent to the trash

def test_trash_backups_refuses_names_that_reduce_to_the_backups_folder_itself(model_state, bk_tree, monkeypatch):
    # '../../..' reduces to '' by basename; before the fix that resolved to RosterBackups itself and the
    # whole backups folder was sent to the trash
    (bk_tree["bks"] / "before_gui_RosterCustom5_20260101_100000").mkdir()
    model.BACKUPS = str(bk_tree["bks"])
    seen = []
    monkeypatch.setattr(model, "_os_trash", lambda paths: seen.extend(paths))
    for evil in ("", ".", "..", "../../..", "..\\..\\..", "x/..", "/", "\\"):
        with pytest.raises(ValueError):
            model.trash_backups([evil])
    with pytest.raises(ValueError):       # one good name must not smuggle a bad one through
        model.trash_backups(["before_gui_RosterCustom5_20260101_100000", ""])
    assert seen == []                     # nothing was sent to the trash at all
    assert bk_tree["bks"].is_dir()


def test_trash_backups_never_deletes_when_the_os_trash_refuses(model_state, bk_tree, monkeypatch):
    d = bk_tree["bks"] / "before_gui_RosterCustom5_20260101_100000"
    d.mkdir()
    model.BACKUPS = str(bk_tree["bks"])

    def refuse(paths): raise OSError("the OS trash refused")
    monkeypatch.setattr(model, "_os_trash", refuse)
    with pytest.raises(OSError):
        model.trash_backups(["before_gui_RosterCustom5_20260101_100000"])
    assert d.is_dir()            # it stayed exactly where it was

def test_trash_backups_without_a_backups_folder_is_rejected(model_state, tmp_path):
    model.BACKUPS = str(tmp_path / "does-not-exist")
    with pytest.raises(ValueError, match="no backups folder"):
        model.trash_backups(["anything"])

def test_os_trash_is_refused_off_windows(model_state, tmp_path, monkeypatch):
    monkeypatch.setattr(os, "name", "posix")
    with pytest.raises(ValueError, match="Windows"):
        model._os_trash([str(tmp_path / "whatever")])


# ---- server routes ----------------------------------------------------------

@pytest.fixture
def api(model_state, bk_tree, monkeypatch):
    """The real HTTP server on an ephemeral 127.0.0.1 port, pointed at the tmp tree."""
    import server
    model.SAVES = str(bk_tree["saves"]); model.BACKUPS = str(bk_tree["bks"])
    model.WRITABLE = ["RosterCustom0", "RosterCustom5"]
    model.CONFIG = str(bk_tree["game"] / "config.json")
    model.BACKUP_KEEP = model.DEFAULT_BACKUP_KEEP
    server.STATE["m"] = None
    s = server.Srv(("127.0.0.1", 0), server.H)
    th = threading.Thread(target=s.serve_forever, daemon=True)
    th.start()

    def call(method, path, body=None):
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (s.server_address[1], path),
                                     method=method, data=(json.dumps(body).encode() if body is not None else None),
                                     headers={'X-NHL27-Editor': '1'})   # issue #15: the API only answers the editor page
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    yield call, server, bk_tree
    s.shutdown(); s.server_close(); th.join(timeout=5)

def test_meta_reports_main_slot_and_backup_keep(api):
    call, server_mod, tree = api
    st, body = call("GET", "/api/meta")
    assert st == 200
    assert body["main_slot"] == "RosterCustom0"
    assert body["backup_keep"] == model.DEFAULT_BACKUP_KEEP
    os.remove(str(tree["saves"] / "RosterCustom0" / "DATA"))
    st, body = call("GET", "/api/meta")
    assert st == 200 and body["main_slot"] is None

def test_backup_keep_route_persists_and_validates(api):
    call, server_mod, tree = api
    st, body = call("POST", "/api/backup-keep", {"n": 7})
    assert st == 200 and body["backup_keep"] == 7
    assert json.load(open(str(tree["game"] / "config.json"), encoding="utf8"))["backup_keep"] == 7
    assert model.BACKUP_KEEP == 7
    for bad in ({"n": 0}, {"n": 1001}, {"n": "nope"}):
        st, body = call("POST", "/api/backup-keep", bad)
        assert st == 400 and "error" in body

def test_backups_are_listed_with_the_new_fields(api):
    call, server_mod, tree = api
    tree["seed"]("before_gui_RosterCustom5_20260101_100000", "RosterCustom5", 500, 100)
    st, body = call("GET", "/api/backups")
    assert st == 200
    b = body["backups"][0]
    assert b["name"] == "before_gui_RosterCustom5_20260101_100000"
    assert b["kind"] == "before_gui" and b["slot"] == "RosterCustom5"
    assert b["size"] == 500 + 1 + len("RosterCustom5")
    assert b["old"] is False and "when" in b and b["from"] == "Custom Roster 6"

def test_backups_trash_route_moves_only_existing_backups(api, monkeypatch):
    call, server_mod, tree = api
    d = tree["bks"] / "before_gui_RosterCustom5_20260101_100000"
    d.mkdir()
    seen = []
    monkeypatch.setattr(model, "_os_trash", lambda paths: seen.extend(paths))
    st, body = call("POST", "/api/backups/trash", {"names": ["before_gui_RosterCustom5_20260101_100000"]})
    assert st == 200 and body["trashed"] == ["before_gui_RosterCustom5_20260101_100000"]
    assert seen == [str(d)]
    st, body = call("POST", "/api/backups/trash", {"names": ["never_made_here"]})
    assert st == 400 and "no such backup" in body["error"]

def test_copy_into_the_main_slot_needs_explicit_confirm(api, monkeypatch):
    call, server_mod, tree = api
    calls = []
    monkeypatch.setattr(model, "copy_roster",
                        lambda source, target: calls.append((source, target)) or
                        {"target": target, "saved_label": "X", "backup": None, "crc_bad": [], "placeholders": 0})
    # without confirm_main the request is refused before any copy happens
    st, body = call("POST", "/api/copy", {"source": "RosterCustom5", "target": "RosterCustom0"})
    assert st == 409 and "main roster" in body["error"]
    assert calls == []
    # with it, the copy goes ahead
    st, body = call("POST", "/api/copy", {"source": "RosterCustom5", "target": "RosterCustom0", "confirm_main": True})
    assert st == 200 and calls == [("RosterCustom5", "RosterCustom0")]
    # any other writable slot never needs the extra confirmation
    st, body = call("POST", "/api/copy", {"source": "RosterCustom0", "target": "RosterCustom5"})
    assert st == 200 and calls[-1] == ("RosterCustom0", "RosterCustom5")

def test_save_into_the_main_slot_needs_explicit_confirm(api, monkeypatch):
    call, server_mod, tree = api
    saved = []

    class Stub:
        def save(self, target):
            saved.append(target)
            return {"target": target, "saved_label": "X", "backup": None, "crc_bad": [],
                    "players_edited": 0, "placeholders": 0}

    monkeypatch.setattr(server_mod, "need", lambda: Stub())
    st, body = call("POST", "/api/save", {"target": "RosterCustom0"})
    assert st == 409 and "main roster" in body["error"] and saved == []
    st, body = call("POST", "/api/save", {"target": "RosterCustom0", "confirm_main": True})
    assert st == 200 and saved == ["RosterCustom0"]
    st, body = call("POST", "/api/save", {"target": "RosterCustom5"})
    assert st == 200 and saved[-1] == "RosterCustom5"


def test_list_backups_reads_a_padded_name_file(model_state, bk_tree):
    """A backup of a slot whose NAME file has padding (a trailing newline or NUL bytes, as another platform writes it)
    lost its slot: the raw text does not start with RosterCustom, so the list showed no source slot and the keep-N
    retention did not count it. NAME is read the way nhlsave.Roster reads it (#131)."""
    seed = bk_tree["seed"]
    seed("before_gui_RosterCustom5_20260103_100000", "RosterCustom5", 300, 100)
    d = bk_tree["bks"] / "before_gui_RosterCustom5_20260103_100000"
    (d / "NAME").write_bytes(b"\0RosterCustom5\r\n\0\0")
    model.SAVES = str(bk_tree["saves"]); model.BACKUPS = str(bk_tree["bks"])
    (b,) = model.list_backups()
    assert b["slot"] == "RosterCustom5" and b["from"] == "Custom Roster 6"
