"""Tests for online AHL roster fetcher (tool/fetch_ahl.py).

Uses offline mocked fixtures for network calls (per AGENTS.md rule 7).
"""
import io
import json
import os
import urllib.request

import pytest

import fetch_ahl

BOOTSTRAP_FIXTURE = {
    'current_season_id': '94',
    'teams': [
        {'id': -1, 'name': 'All Teams'},
        {'id': '440', 'name': 'Abbotsford Canucks'},
        {'id': '402', 'name': 'Bakersfield Condors'},
    ],
}

ROSTER_440_FIXTURE = {
    'teamName': 'Abbotsford Canucks',
    'roster': [{
        'sections': [
            {
                'title': 'Forwards',
                'data': [{'row': {'name': 'Wouters, Chase', 'position': 'C', 'birthdate': '2000-02-08'}}],
            },
            {
                'title': 'Defenders',
                'data': [{'row': {'name': 'Arntsen, Joe', 'position': 'D', 'birthdate': '2003-05-22'}}],
            },
            {
                'title': 'Goalies',
                'data': [{'row': {'name': 'Tolopilo, Nikita', 'position': 'G', 'birthdate': '2000-04-06'}}],
            },
            {
                'title': 'Team Personnel',
                'data': [{'row': {'name': 'Seeley, Richard', 'position': None, 'birthdate': None}}],
            },
        ]
    }],
}

ROSTER_402_FIXTURE = {
    'teamName': 'Bakersfield Condors',
    'roster': [{
        'sections': [
            {
                'title': 'Forwards',
                'data': [{'row': {'name': 'Griffith, Seth', 'position': 'RW', 'birthdate': '1993-01-04'}}],
            },
        ]
    }],
}


class MockResponse:
    def __init__(self, data):
        self._data = ('( ' + json.dumps(data) + ' )').encode('utf-8')

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


def mock_opener(req, timeout=15):
    url = req.full_url if hasattr(req, 'full_url') else req
    if 'view=bootstrap' in url:
        return MockResponse(BOOTSTRAP_FIXTURE)
    if 'team_id=440' in url:
        return MockResponse(ROSTER_440_FIXTURE)
    if 'team_id=402' in url:
        return MockResponse(ROSTER_402_FIXTURE)
    raise ValueError('Unexpected URL in test: ' + url)


def test_map_club_name():
    assert fetch_ahl.map_club_name('Abbotsford Canucks') == 'Abbotsford'
    assert fetch_ahl.map_club_name('Grand Rapids Griffins') == 'Grand Rapids'
    assert fetch_ahl.map_club_name('Coachella Valley Firebirds') == 'Coachella Valley'
    assert fetch_ahl.map_club_name('Wilkes-Barre/Scranton Penguins') == 'Wilkes-Barre'
    assert fetch_ahl.map_club_name('Bridgeport Islanders') == 'Bridgeport'
    assert fetch_ahl.map_club_name('Hamilton Hammers') == 'Hamilton'
    assert fetch_ahl.map_club_name('Unknown Mascot') == 'Unknown'


def test_fetch_ahl_rosters_mocked(tmp_path):
    target = tmp_path / 'ahl_rosters.txt'
    res = fetch_ahl.fetch_ahl_rosters(output_path=str(target), opener=mock_opener)

    assert res['ok'] is True
    assert res['teams'] == 2
    assert res['players'] == 4  # 3 on Abbotsford, 1 on Bakersfield (personnel skipped)

    content = target.read_text(encoding='utf-8')
    assert '== Abbotsford' in content
    assert 'Chase Wouters|C|2000-02-08' in content
    assert 'Joe Arntsen|D|2003-05-22' in content
    assert 'Nikita Tolopilo|G|2000-04-06' in content
    assert 'Richard Seeley' not in content  # personnel excluded
    assert '== Bakersfield' in content
    assert 'Seth Griffith|RW|1993-01-04' in content


def test_fetch_keeps_the_previous_file_as_prev(tmp_path):
    target = tmp_path / 'ahl_rosters.txt'
    target.write_text('# my local file\n== Old\nSomebody|C|2001-01-01\n', encoding='utf-8')
    fetch_ahl.fetch_ahl_rosters(output_path=str(target), opener=mock_opener)
    prev = tmp_path / 'ahl_rosters.txt.prev'
    assert prev.read_text(encoding='utf-8') == '# my local file\n== Old\nSomebody|C|2001-01-01\n'
    assert 'Chase Wouters|C|2000-02-08' in target.read_text(encoding='utf-8')
    assert not (tmp_path / 'ahl_rosters.txt.tmp').exists()


def test_failed_fetch_leaves_the_existing_file_untouched(tmp_path):
    target = tmp_path / 'ahl_rosters.txt'
    target.write_text('# my local file\n', encoding='utf-8')

    def broken_opener(req, timeout=15):
        raise OSError('network down')

    with pytest.raises(OSError):
        fetch_ahl.fetch_ahl_rosters(output_path=str(target), opener=broken_opener)
    assert target.read_text(encoding='utf-8') == '# my local file\n'
    assert not (tmp_path / 'ahl_rosters.txt.prev').exists()


import threading
from http.server import ThreadingHTTPServer
import server as servermod

@pytest.fixture
def srv():
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), servermod.H)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        yield 'http://127.0.0.1:%d' % httpd.server_address[1]
    finally:
        httpd.shutdown()
        httpd.server_close()
        t.join(5)


def test_ahlsync_fetch_route(srv, monkeypatch):
    called = []
    def fake_fetch():
        called.append(True)
        return {'ok': True, 'teams': 32, 'players': 818, 'path': 'dummy'}

    monkeypatch.setattr('fetch_ahl.fetch_ahl_rosters', fake_fetch)
    req = urllib.request.Request(srv + '/api/ahlsync/fetch', data=b'{}',
                                 headers={'Content-Type': 'application/json', 'X-NHL27-Editor': '1'}, method='POST')   # issue #15
    with urllib.request.urlopen(req, timeout=5) as resp:
        assert resp.status == 200
        body = json.loads(resp.read().decode())
        assert body['ok'] is True
        assert body['teams'] == 32
        assert body['players'] == 818
    assert len(called) == 1


def test_get_ahl_file_info_present(tmp_path):
    target = tmp_path / 'ahl_rosters.txt'
    target.write_text('# AHL rosters (2026-11-09)\n== TeamA\nPlayer 1|C|2000-01-01\n== TeamB\nPlayer 2|D|2001-02-02\n', encoding='utf-8')
    info = fetch_ahl.get_ahl_file_info(output_path=str(target))
    assert info['present'] is True
    assert info['date'] == '2026-11-09'
    assert info['teams'] == 2
    assert info['players'] == 2


def test_get_ahl_file_info_missing(tmp_path):
    target = tmp_path / 'nonexistent.txt'
    info = fetch_ahl.get_ahl_file_info(output_path=str(target))
    assert info['present'] is False
    assert info['date'] == ''
    assert info['teams'] == 0
    assert info['players'] == 0


def test_ahlsync_info_route(srv, tmp_path, monkeypatch):
    target = tmp_path / 'ahl_rosters.txt'
    target.write_text('# AHL rosters (2026-11-09)\n== TeamA\nPlayer 1|C|2000-01-01\n', encoding='utf-8')
    monkeypatch.setattr('fetch_ahl.DEFAULT_OUTPUT', str(target))

    req = urllib.request.Request(srv + '/api/ahlsync/info')
    with urllib.request.urlopen(req, timeout=5) as resp:
        assert resp.status == 200
        body = json.loads(resp.read().decode())
        assert body['present'] is True
        assert body['date'] == '2026-11-09'
        assert body['teams'] == 1
        assert body['players'] == 1
