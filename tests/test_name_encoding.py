"""Player names are written as UTF-8, the way the game stores them.

EA's own accented names are UTF-8 in the save ("Norén" is b'Nor\\xc3\\xa9n'). set_pstr used to
encode latin1, so a created "Lafrenière" was stored as b'Lafreni\\xe8re', which is not
valid UTF-8 and would show wrong in the game. All data here is synthetic.
"""
import sync
from rostermod import DB
from synthetic_db import make_synthetic_db


def _db():
    return DB(make_synthetic_db())


def _raw(d, i, byte, n):
    off = d.P.rec0 + i * d.P.rs
    return bytes(d.db[off + byte:off + byte + n])


def test_accented_names_are_written_as_utf8_and_read_back():
    d = _db()
    d.set_names(0, 'Tommy', 'Lafrenière')
    assert _raw(d, 0, d.LAST, d.NAME_LEN).split(b'\0')[0] == 'Lafrenière'.encode('utf-8')
    assert sync.fixm(d.last(0)) == 'Lafrenière'            # how the editor reads names
    assert sync.fixm(d.first(0)) == 'Tommy'


def test_a_long_name_is_cut_on_a_whole_letter():
    d = _db()
    n = d.NAME_LEN
    name = 'a' * (n - 2) + 'é'                                # the é would need bytes n-2 and n-1
    d.set_names(0, 'X', name)
    raw = _raw(d, 0, d.LAST, n)
    assert raw[n - 1] == 0                                     # still terminated
    assert raw.split(b'\0')[0] == b'a' * (n - 2)               # the é is dropped, not split
    assert sync.fixm(d.last(0)) == 'a' * (n - 2)


def test_plain_names_are_unchanged():
    d = _db()
    d.set_names(0, 'Jack', 'Nesbitt')
    assert _raw(d, 0, d.LAST, d.NAME_LEN).split(b'\0')[0] == b'Nesbitt'
