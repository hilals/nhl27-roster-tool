"""Tests for the diagnostics bundle (issue #31, plan item 31).

No game or save needed: small fakes stand in for the loaded model (the same
approach as tests/test_team_by_number.py). The redaction tests force a
user-name-bearing path configuration with monkeypatch, so they hold on any
machine (including CI, where the user name may be empty and the tests skip
that specific assertion). The acceptance check of the issue is
test_bundle_never_contains_the_user_name: the Windows user name is grepped
out of every byte of the bundle.
"""
import getpass
import io
import os
import platform
import tempfile
import threading
import zipfile
from http.server import ThreadingHTTPServer
from urllib.request import urlopen

import pytest

import diagnostics
import model


class FakeRows:
    def __init__(self, rows):
        self.n = len(rows)
        self.rows = rows
        self.fields = [('dXSB', 0, 8, 3), ('toWX', 8, 8, 3)]


class FakeDB:
    """Players are (dXSB, row indices) pairs; only P.n and dXSB are needed here."""

    def __init__(self, players):
        self.P = type('P', (), {'n': len(players)})()
        self.players = players


def make_model(players, last_names):
    m = model.Model.__new__(model.Model)
    m.d = FakeDB(players)
    m.slot = 'RosterCustom5'
    m.edited = set()
    m.club_name = lambda t: 'Team %d' % t

    def summary(i):
        return {'id': i, 'first': 'Zzz', 'last': last_names[i], 'team': '', 'age': 30,
                'pos': 'C', 'kind': 'S', 'edited': False, 'ovr': 80,
                'role': 0, 'pot': 'LOW', 'role_name': 'Unknown'}
    m.summary = summary
    return m


# distinctive names: if any save data leaked into the bundle, these would show up
def fake_model():
    return make_model([(1, [0]), (1, [1]), (2, [])], ['Zzzyxth', 'Qqqwxyz', 'Jjkklmn'])


def home_path(*parts):
    return os.path.join(os.path.expanduser('~'), *parts)


def test_redact_removes_user_name():
    user = getpass.getuser()
    out = diagnostics.redact(home_path('Documents', 'NHL 27'))
    assert '<user>' in out
    if user:
        assert user not in out
        # a Users\<name> segment away from the home dir: both separators, any case
        for seg in ('Users\\' + user, 'users\\' + user, 'Users/' + user, 'users/' + user.lower()):
            assert user.lower() not in diagnostics.redact('D:\\x\\' + seg + '\\save').lower()


def test_redact_leaves_plain_paths_alone():
    assert diagnostics.redact('D:\\Games\\NHL 27') == 'D:\\Games\\NHL 27'
    assert diagnostics.redact('') == ''
    assert diagnostics.redact(None) is None


def test_collect_entries_in_order_and_manifest():
    log = ['line one', 'line two']
    entries = diagnostics.collect(None, log)
    assert [fn for fn, _ in entries] == ['versions.txt', 'config.txt', 'server_log.txt', 'selftest.txt', 'MANIFEST.txt']
    by = dict(entries)
    assert platform.python_version() in by['versions.txt']
    assert 'Tool version' in by['versions.txt']
    assert by['server_log.txt'] == 'line one\nline two'
    assert 'no requests logged' in dict(diagnostics.collect(None, []))['server_log.txt']
    man = by['MANIFEST.txt']
    for fn in ('versions.txt', 'config.txt', 'server_log.txt', 'selftest.txt'):
        assert fn in man
    assert 'no save data' in man.lower()


def test_versions_lists_lz4_and_xxhash():
    txt = diagnostics.collect(None)[0][1]
    assert 'lz4:' in txt and 'xxhash:' in txt


def test_bundle_never_contains_the_user_name(monkeypatch, tmp_path):
    """Acceptance check of the issue: grep the whole bundle for the user name."""
    user = getpass.getuser()
    if not user:
        pytest.skip('no user name on this machine')
    home = os.path.expanduser('~')
    monkeypatch.setattr(model, 'PATH_INFO', {
        'ok': True, 'source': 'chosen',
        'saves': home_path('NHL 27', 'user', 'home', '1000', 'savedata', 'PPSA34063'),
        'game': home_path('NHL 27'),
        'backups': home_path('NHL 27', 'RosterBackups'),
        'portraits': home_path('NHL 27', 'user', 'portrait_override'),
        'writable': ['RosterCustom5'], 'slots': 3,
    })
    cfg = tmp_path / 'config.json'
    cfg.write_text('{\n "saves": "%s"\n}\n' % home_path('NHL 27'), encoding='utf8')
    monkeypatch.setattr(model, 'CONFIG', str(cfg))
    # pin SAVES to a folder that is never on disk, so the CRC check reports
    # 'could not run' and the tests stay off any real save (tmp_path would work
    # too, but its pytest-of-<user> directory would leak the user name)
    monkeypatch.setattr(model, 'SAVES', os.path.join(tempfile.gettempdir(), 'fake-saves'))
    entries = diagnostics.collect(fake_model(), ['GET /api/status 200'])
    blob = '\n'.join(text for _, text in entries)
    assert user not in blob
    assert '<user>' in dict(entries)['config.txt']


def test_bundle_has_no_save_data(monkeypatch, tmp_path):
    """No player name from the loaded roster may appear anywhere in the bundle."""
    monkeypatch.setattr(model, 'PATH_INFO', {
        'ok': True, 'source': 'auto', 'saves': 'D:\\Games\\NHL 27\\user\\home\\1000\\savedata\\PPSA34063',
        'game': 'D:\\Games\\NHL 27', 'backups': 'D:\\Games\\NHL 27\\RosterBackups',
        'portraits': 'D:\\Games\\NHL 27\\user\\portrait_override',
        'writable': ['RosterCustom5'], 'slots': 3,
    })
    monkeypatch.setattr(model, 'CONFIG', str(tmp_path / 'no-such-config.json'))
    # same pin as the redaction test: never let the CRC check read a real save
    monkeypatch.setattr(model, 'SAVES', os.path.join(tempfile.gettempdir(), 'fake-saves'))
    m = fake_model()
    blob = '\n'.join(text for _, text in diagnostics.collect(m))
    for name in ('Zzzyxth', 'Qqqwxyz', 'Jjkklmn'):
        assert name not in blob
    st = dict(diagnostics.collect(m))['selftest.txt']
    assert 'RosterCustom5' in st
    assert 'Unsaved edits: 0' in st
    assert 'could not run' in st    # the fake slot is not on disk


def test_build_zip_roundtrip():
    entries = diagnostics.collect(None, ['a', 'b'])
    fn, data = diagnostics.build_zip(entries)
    assert fn.startswith('NHL27-Diagnostics-') and fn.endswith('.zip')
    root = fn[:-4] + '/'
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        assert len(names) == 5
        assert all(n.startswith(root) for n in names)
        man = z.read(root + 'MANIFEST.txt').decode('utf8')
        assert 'versions.txt' in man and 'selftest.txt' in man
        # every entry's bytes survive the zip
        for name, text in entries:
            assert z.read(root + name).decode('utf8') == text


def test_api_diagnostics_route_end_to_end(monkeypatch):
    """The real handler on an ephemeral loopback port (the pattern from
    tests/test_team_by_number.py): the zip is served with and without a
    loaded roster, and the request log catches up on the next fetch."""
    import server
    from urllib.error import HTTPError

    monkeypatch.setattr(model, 'SAVES', os.path.join(tempfile.gettempdir(), 'fake-saves'))
    server.LOG.clear()
    server.STATE['m'] = None
    srv = ThreadingHTTPServer(('127.0.0.1', 0), server.H)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def fetch():
        try:
            with urlopen('http://127.0.0.1:%d/api/diagnostics' % port) as r:
                return r.status, r.headers.get('Content-Type'), r.headers.get('Content-Disposition'), r.read()
        except HTTPError as e:
            return e.code, None, None, None

    def files(data, root):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return {n[len(root):]: z.read(n).decode('utf8') for n in z.namelist()}

    try:
        code, ct, cd, data = fetch()
        assert code == 200 and ct == 'application/zip'
        fn = cd.split('filename="')[1].rstrip('"')
        assert fn.startswith('NHL27-Diagnostics-') and fn.endswith('.zip')
        got = files(data, fn[:-4] + '/')
        assert set(got) == {'versions.txt', 'config.txt', 'server_log.txt', 'selftest.txt', 'MANIFEST.txt'}
        assert 'Roster loaded: none' in got['selftest.txt']
        assert got['server_log.txt'] == '(no requests logged since the server started)'
        assert 'no save data' in got['MANIFEST.txt'].lower()

        server.STATE['m'] = fake_model()
        code, ct, cd, data = fetch()
        assert code == 200
        got = files(data, fn[:-4] + '/')
        assert 'RosterCustom5' in got['selftest.txt'] and 'could not run' in got['selftest.txt']
        # the first fetch's request line is now in the shipped log
        assert 'GET /api/diagnostics' in got['server_log.txt']
    finally:
        srv.shutdown()
        srv.server_close()
        server.STATE['m'] = None


def test_the_bundle_shows_how_the_slots_name_and_index_look(tmp_path):
    """A Save failed on another platform's slot over its NAME file; the bundle must show those bytes (slot name only)."""
    slot = tmp_path / "RosterCustom0"
    slot.mkdir()
    (slot / "NAME").write_bytes(b"RosterCustom0\r\n")
    (slot / "INDEX").write_bytes(b"RosterCustom0".ljust(32, b"\0") + b"\x01" * 300)
    text = "\n".join(diagnostics._slot_files_text(str(slot)))
    assert "NAME file:     15 bytes" in text and "RosterCustom0\\r\\n" in text
    assert "INDEX:         332 bytes" in text and "RosterCustom0\\x00" in text
    assert "\\x01" not in text       # only the first 32 bytes of INDEX, no more
    assert "could not be read" in "\n".join(diagnostics._slot_files_text(str(tmp_path / "nope")))


def test_versions_and_manifest_say_which_build_this_is(tmp_path, monkeypatch):
    """A packaged build can write "<version>+<commit>" into BUILD_ID; the bundle must say it, so a bundle shows
    whether it came from the build that has a given fix."""
    f = tmp_path / 'BUILD_ID'
    f.write_text('2026.12.4+9a69dfa\n', encoding='utf8')
    monkeypatch.setattr(diagnostics, 'BUILD_ID_PATH', str(f))
    by = dict(diagnostics.collect())
    assert 'Build:         2026.12.4+9a69dfa' in by['versions.txt']
    assert 'Build: 2026.12.4+9a69dfa' in by['MANIFEST.txt']


def test_a_missing_or_odd_build_id_is_not_recorded(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostics, 'BUILD_ID_PATH', str(tmp_path / 'nope'))
    assert 'Build:         (not recorded)' in dict(diagnostics.collect())['versions.txt']
    f = tmp_path / 'BUILD_ID'
    f.write_text('C:\\Users\\someone\\secret path', encoding='utf8')          # anything but a short version+commit token is dropped
    monkeypatch.setattr(diagnostics, 'BUILD_ID_PATH', str(f))
    by = dict(diagnostics.collect())
    assert 'Build:         (not recorded)' in by['versions.txt'] and 'someone' not in by['versions.txt'] + by['MANIFEST.txt']
