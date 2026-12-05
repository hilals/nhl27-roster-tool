"""Tests for the portrait library operations (tool/gui/ops.py, issue #27).

No game or save is needed: a fake DB (player_get + P.n, like test_portraits.py)
plus a real model.Model shell (model.Model.__new__) provides team_tri /
club_name. Portrait directories are temp paths; model.PORT_DIR is saved and
restored by the fixture. One test spins the real HTTP handler up on an
ephemeral loopback port, as test_team_by_number.py does for /api/team.
"""
import base64
import json
import os
import struct
import threading
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

import model
import ops


def fake_dds():
    """A byte layout that passes ops._validate_portrait_dds (not a real DXT5, just the checks)."""
    d = bytearray(233392)
    d[0:4] = b'DDS '
    struct.pack_into('<II', d, 12, 340, 512)
    struct.pack_into('<I', d, 28, 10)
    d[84:88] = b'DXT5'
    return bytes(d)


class FakeDB:
    """Enough of rostermod.DB for the portrait library code: player_get by tag, P.n."""

    def __init__(self, players):
        self._p = {i: p for i, p in enumerate(players)}
        self.P = type('P', (), {'n': len(players), 'rec_cnt': len(players)})()

    def player_get(self, i, tag):
        p = self._p[int(i)]
        return p.get(tag, 0)


def make_model(players, names=None, clubs=None):
    m = model.Model.__new__(model.Model)
    m.d = FakeDB(players)
    m.names = names or [('First%d' % i, 'Last%d' % i) for i in range(len(players))]
    m._tn = clubs or {}          # club_name() falls back to '' without this
    return m


@pytest.fixture
def port_dir(tmp_path):
    original = model.PORT_DIR
    model.PORT_DIR = str(tmp_path / 'portraits')
    os.makedirs(model.PORT_DIR, exist_ok=True)
    yield model.PORT_DIR
    model.PORT_DIR = original


def write(port, name, data):
    p = os.path.join(port, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as f:
        f.write(data)


def fixture_model():
    """Five players: two created with real portraits, one created placeholder,
    one created without a file (missing), one native with a real portrait.
    Plus an orphan file (id 99999) that no player of the save has."""
    players = [
        {'wBIz': 56000, 'dXSB': 1, 'gkKW': 1, 'fwFd': 1},    # 0: created, real portrait + preview (C)
        {'wBIz': 56001, 'dXSB': 0, 'gkKW': 2, 'fwFd': 1},    # 1: created, placeholder only (LW)
        {'wBIz': 70000, 'dXSB': 1, 'gkKW': 1, 'fwFd': 1},    # 2: created, no file -> missing (C)
        {'wBIz': 56002, 'dXSB': 0, 'gkKW': 3, 'fwFd': 1},    # 3: created, real portrait (RW)
        {'wBIz': 12345, 'dXSB': 3, 'gkKW': 6, 'fwFd': 1},    # 4: native, real portrait (G)
    ]
    names = [('Connor', 'McDavid'), ('Nathan', 'MacKinnon'), ('New', 'Player'), ('Old', 'Guy'), ('Real', 'Star')]
    return make_model(players, names)


def setup_files(port, orphan=True):
    write(port, '56000.dds', fake_dds())
    write(port, os.path.join('src', '56000.png'), b'PNG56000')
    write(port, '56001.dds', b'')
    write(port, '56002.dds', fake_dds())
    write(port, os.path.join('src', '56002.png'), b'PNG56002')
    write(port, '12345.dds', fake_dds())
    write(port, os.path.join('src', '12345.png'), b'PNG12345')
    if orphan:
        write(port, '99999.dds', fake_dds())
        write(port, os.path.join('src', '99999.png'), b'PNG99999')


def backup_files(port, ext):
    b = os.path.join(port, 'backup')
    return sorted(os.listdir(b)) if os.path.isdir(b) else []


def test_library_listing_shapes(port_dir):
    setup_files(port_dir)
    r = ops.portrait_library(fixture_model())
    assert r['dir_ok'] is True
    assert [f['id'] for f in r['files']] == [12345, 56000, 56001, 56002, 99999]
    by = {f['id']: f for f in r['files']}
    assert by[56000] == {'id': 56000, 'size': len(fake_dds()), 'real': True, 'preview': True,
                         'player': {'id': 0, 'name': 'Connor McDavid', 'team': 'ANA'}}
    assert by[56001]['real'] is False and by[56001]['preview'] is False
    assert by[56001]['player']['team'] == 'Free agent'
    assert by[12345]['player']['team'] == 'BOS'
    assert by[99999]['player'] is None          # orphan: no player of the save has this id
    assert r['missing'] == [{'id': 2, 'name': 'New Player', 'pos': 'C', 'team': 'ANA'}]


def test_library_without_dir(port_dir, tmp_path):
    model.PORT_DIR = str(tmp_path / 'nope')
    r = ops.portrait_library(fixture_model())
    assert r['dir_ok'] is False and r['files'] == [] and len(r['missing']) == 4    # the four created players


def test_relink_player_to_player(port_dir):
    setup_files(port_dir)
    m = fixture_model()
    msg = ops.portrait_relink(m, 0, 3)
    assert 'moved to Old Guy' in msg
    assert open(os.path.join(port_dir, '56002.dds'), 'rb').read() == fake_dds()
    assert open(os.path.join(port_dir, 'src', '56002.png'), 'rb').read() == b'PNG56000'
    assert not os.path.exists(os.path.join(port_dir, 'src', '56000.png'))
    assert os.path.getsize(os.path.join(port_dir, '56000.dds')) == 0    # placeholder left behind
    # both sides had real files: both were backed up; the target's preview was backed up too
    assert [f.split('_')[0] for f in backup_files(port_dir, '.dds') if f.endswith('.dds')] == ['56000', '56002']
    assert [f.split('_')[0] for f in backup_files(port_dir, '.png') if f.endswith('.png')] == ['56002']


def test_relink_to_player_with_own_portrait(port_dir):
    setup_files(port_dir)
    m = fixture_model()
    ops.portrait_relink(m, 4, 0)      # native Real Star (12345) onto Connor McDavid (56000)
    assert open(os.path.join(port_dir, '56000.dds'), 'rb').read() == fake_dds()
    assert open(os.path.join(port_dir, 'src', '56000.png'), 'rb').read() == b'PNG12345'
    assert os.path.getsize(os.path.join(port_dir, '12345.dds')) == 0    # placeholder at the source
    assert not os.path.exists(os.path.join(port_dir, 'src', '12345.png'))
    ds = backup_files(port_dir, '.dds')
    assert [f.split('_')[0] for f in ds if f.endswith('.dds')] == ['12345', '56000']   # both real files backed up
    ps = [f for f in backup_files(port_dir, '.png') if f.endswith('.png')]
    assert [f.split('_')[0] for f in ps] == ['56000']      # the target preview was backed up


def test_relink_orphan_file(port_dir):
    setup_files(port_dir)
    m = fixture_model()
    msg = ops.portrait_relink(m, 99999, 1, orphan=True)
    assert 'moved to Nathan MacKinnon' in msg
    assert open(os.path.join(port_dir, '56001.dds'), 'rb').read() == fake_dds()
    assert open(os.path.join(port_dir, 'src', '56001.png'), 'rb').read() == b'PNG99999'
    assert not os.path.exists(os.path.join(port_dir, '99999.dds'))      # orphan source is deleted
    assert not os.path.exists(os.path.join(port_dir, 'src', '99999.png'))
    ds = backup_files(port_dir, '.dds')
    assert [f.split('_')[0] for f in ds if f.endswith('.dds')] == ['99999']


def test_relink_errors(port_dir):
    setup_files(port_dir)
    m = fixture_model()
    with pytest.raises(ValueError, match='different player'):
        ops.portrait_relink(m, 0, 0)
    with pytest.raises(ValueError, match='only a placeholder'):
        ops.portrait_relink(m, 1, 3)          # 56001 is only a placeholder -> nothing to move
    with pytest.raises(ValueError, match='no portrait file'):
        ops.portrait_relink(m, 42424, 3, orphan=True)    # no file with this id at all
    with pytest.raises(ValueError, match='no such player'):
        ops.portrait_relink(m, 99, 3)
    with pytest.raises(ValueError, match='no such player'):
        ops.portrait_relink(m, 0, 42)


def test_remove_player_keeps_placeholder(port_dir):
    setup_files(port_dir)
    m = fixture_model()
    ops.portrait_lib_remove(m, 0)
    assert os.path.getsize(os.path.join(port_dir, '56000.dds')) == 0
    assert [f.split('_')[0] for f in backup_files(port_dir, '.dds') if f.endswith('.dds')] == ['56000']
    assert os.path.exists(os.path.join(port_dir, 'src', '56000.png'))    # preview is untouched, like the player page
    with pytest.raises(ValueError, match='no custom portrait'):
        ops.portrait_lib_remove(m, 0)             # second remove: placeholder only


def test_remove_orphan_deletes_file(port_dir):
    setup_files(port_dir)
    m = fixture_model()
    ops.portrait_lib_remove(m, 99999, orphan=True)
    assert not os.path.exists(os.path.join(port_dir, '99999.dds'))
    assert not os.path.exists(os.path.join(port_dir, 'src', '99999.png'))
    b = os.path.join(port_dir, 'backup')
    assert [f for f in sorted(os.listdir(b)) if f.startswith('99999_')] and \
        any(f.endswith('.dds') for f in os.listdir(b)) and any(f.endswith('.png') for f in os.listdir(b))
    with pytest.raises(ValueError, match='no portrait file'):
        ops.portrait_lib_remove(m, 99999, orphan=True)


def test_set_orphan_valid_and_invalid(port_dir):
    setup_files(port_dir, orphan=False)
    m = fixture_model()
    ops.portrait_set_file(m, 88888, base64.b64encode(fake_dds()).decode())
    assert open(os.path.join(port_dir, '88888.dds'), 'rb').read() == fake_dds()
    with pytest.raises(ValueError, match='512x340 DXT5'):
        ops.portrait_set_file(m, 88888, base64.b64encode(b'too small').decode())


def test_set_known_player_writes_file_and_preview(port_dir):
    setup_files(port_dir, orphan=False)
    m = fixture_model()
    msg = ops.portrait_set(m, 1, base64.b64encode(fake_dds()).decode(), base64.b64encode(b'PNGNEW').decode())
    assert 'Portrait saved for Nathan MacKinnon' in msg
    assert open(os.path.join(port_dir, '56001.dds'), 'rb').read() == fake_dds()
    assert open(os.path.join(port_dir, 'src', '56001.png'), 'rb').read() == b'PNGNEW'


def test_match_names(port_dir):
    setup_files(port_dir, orphan=False)
    m = fixture_model()
    r = ops.portrait_match(m, ['Connor McDavid.png', 'McDavid, Connor.jpg', 'nathan mackinnon.JPG', 'Nobody Here.png'])
    assert r['Connor McDavid.png']['id'] == 0
    assert r['McDavid, Connor.jpg']['id'] == 0          # "Last, First" form
    assert r['nathan mackinnon.JPG']['id'] == 1         # case / extension insensitive
    assert r['Nobody Here.png'] is None
    # a name with a trailing jersey number still matches
    assert ops.portrait_match(m, ['Connor McDavid 97.png'])['Connor McDavid 97.png']['id'] == 0


def test_placeholder_creation(port_dir):
    setup_files(port_dir, orphan=False)
    m = fixture_model()
    msg = ops.portrait_placeholder(m, 2)
    assert 'Created the placeholder file for New Player' in msg
    assert os.path.getsize(os.path.join(port_dir, '70000.dds')) == 0
    assert ops.portrait_placeholder(m, 2) == 'New Player already has a file (id 70000).'


# ---- real HTTP handler on an ephemeral loopback port -------------------------

def post(port, path, body):
    req = Request('http://127.0.0.1:%d%s' % (port, path),
                  data=json.dumps(body).encode(),
                  headers={'Content-Type': 'application/json', 'X-NHL27-Editor': '1'})   # issue #15
    try:
        with urlopen(req) as r:
            return r.status, json.loads(r.read())
    except HTTPError as e:
        return e.code, json.loads(e.read())


def test_api_portraits_routes(port_dir):
    import server

    setup_files(port_dir)
    m = fixture_model()
    server.STATE['m'] = m
    srv = ThreadingHTTPServer(('127.0.0.1', 0), server.H)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def get(path):
        try:
            with urlopen('http://127.0.0.1:%d%s' % (port, path)) as r:
                return r.status, r.headers.get('Content-Type'), r.read()
        except HTTPError as e:
            return e.code, e.headers.get('Content-Type'), e.read()

    try:
        code, ct, body = get('/api/portraits')
        lib = json.loads(body)
        assert code == 200 and [f['id'] for f in lib['files']] == [12345, 56000, 56001, 56002, 99999]
        code, ct, body = get('/api/portraits/99999.png')
        assert code == 200 and ct == 'image/png' and body == b'PNG99999'
        code, ct, body = get('/api/portraits/70000.png')
        assert code == 404
        code, j = post(port, '/api/portraits', {'op': 'match', 'names': ['Nathan MacKinnon.png', 'Ghost.png']})
        assert code == 200 and j['matches']['Nathan MacKinnon.png']['id'] == 1 and j['matches']['Ghost.png'] is None
        code, j = post(port, '/api/portraits', {'op': 'set', 'id': 88888, 'orphan': True,
                                                'dds': base64.b64encode(fake_dds()).decode()})
        assert code == 200 and 'Portrait file saved for id 88888' in j['message']
        assert any(f['id'] == 88888 for f in j['files'])
        code, j = post(port, '/api/portraits', {'op': 'set', 'id': 88888, 'orphan': True, 'dds': base64.b64encode(b'x').decode()})
        assert code == 400 and 'DXT5' in j['error']
        code, j = post(port, '/api/portraits', {'op': 'set', 'id': 88888, 'orphan': True})
        assert code == 400 and 'dds' in j['error']
        code, j = post(port, '/api/portraits', {'op': 'remove', 'id': 3})
        assert code == 200 and 'Portrait removed for Old Guy' in j['message']
        assert os.path.getsize(os.path.join(port_dir, '56002.dds')) == 0
        code, j = post(port, '/api/portraits', {'op': 'relink', 'id': 12345, 'to': 0, 'orphan': True})
        assert code == 200 and 'moved to Connor McDavid' in j['message']
        assert open(os.path.join(port_dir, '56000.dds'), 'rb').read() == fake_dds()
        code, j = post(port, '/api/portraits', {'op': 'relink', 'id': 0})
        assert code == 400 and 'target' in j['error']
        code, j = post(port, '/api/portraits', {'op': 'placeholder', 'id': 2})
        assert code == 200 and 'Created the placeholder file for New Player' in j['message']
        assert os.path.getsize(os.path.join(port_dir, '70000.dds')) == 0
        code, j = post(port, '/api/portraits', {'op': 'bogus', 'id': 0})
        assert code == 400 and 'unknown operation' in j['error']
        code, j = post(port, '/api/portraits', {'op': 'remove'})
        assert code == 400 and 'missing player id' in j['error']
    finally:
        srv.shutdown()
        srv.server_close()
        server.STATE['m'] = None
