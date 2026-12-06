"""Issue #15: the local API only answers the editor's own page.

Three refusals, each 403: a request whose Host is not the loopback address
(a DNS-rebinding attack), a /api POST without the X-NHL27-Editor header (a
form or fetch from another web page), and a /api POST whose Origin is another
page. The editor page and /static keep working, and loopback Hosts with or
without an explicit port are accepted.
"""
import http.client
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import server

HEADER = {'X-NHL27-Editor': '1'}
UNKNOWN = '/api/definitely-not-a-route'


def _start():
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.H)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def _get(port, path):
    try:
        with urllib.request.urlopen('http://127.0.0.1:%d%s' % (port, path), timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        e.read()
        return e.code


def _raw_get(port, path, host):
    """A GET with a Host header we choose (urllib would set its own)."""
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
    c.putrequest('GET', path, skip_host=True)
    c.putheader('Host', host)
    c.endheaders()
    r = c.getresponse()
    r.read()
    code = r.status
    c.close()
    return code


def _post(port, path, headers=None):
    req = urllib.request.Request('http://127.0.0.1:%d%s' % (port, path),
                                 data=json.dumps({}).encode(), method='POST',
                                 headers={'Content-Type': 'application/json', **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        e.read()
        return e.code


def test_page_and_static_keep_working():
    httpd, port = _start()
    try:
        assert _get(port, '/') == 200
        assert _get(port, '/static/js/api.js') == 200
        assert _get(port, '/api/meta') == 200
    finally:
        httpd.shutdown(); httpd.server_close()


def test_wrong_host_is_refused():
    httpd, port = _start()
    try:
        # a rebinding attack sends its own domain even though it lands on 127.0.0.1
        assert _raw_get(port, '/api/meta', 'evil.example.com') == 403
        assert _raw_get(port, '/', 'evil.example.com') == 403
        # the loopback names still work, with and without an explicit port
        assert _raw_get(port, '/api/meta', '127.0.0.1:%d' % port) == 200
        assert _raw_get(port, '/api/meta', 'localhost:%d' % port) == 200
    finally:
        httpd.shutdown(); httpd.server_close()


def test_api_post_needs_the_editor_header():
    httpd, port = _start()
    try:
        # no header: refused before the route runs (a form POST cannot set it)
        assert _post(port, UNKNOWN) == 403
        # with the header the request reaches the router (404 = it got through)
        assert _post(port, UNKNOWN, headers=HEADER) == 404
    finally:
        httpd.shutdown(); httpd.server_close()


def test_foreign_origin_is_refused():
    httpd, port = _start()
    try:
        assert _post(port, UNKNOWN, headers={**HEADER, 'Origin': 'http://evil.example.com'}) == 403
        # the editor's own origin passes the guard
        assert _post(port, UNKNOWN, headers={**HEADER, 'Origin': 'http://127.0.0.1:%d' % port}) == 404
    finally:
        httpd.shutdown(); httpd.server_close()