"""A JS string written with UTF-8 bytes as hex escapes shows as mojibake in the page.

In JavaScript a hex escape such as backslash-x-e-2 is the single character U+00E2, not one byte of a
UTF-8 sequence, so a sort arrow written as three such escapes renders as three junk characters.
Non-ASCII characters must be written as unicode escapes (backslash-u plus four hex digits) or literally.
All data here is the repo's own front-end source.
"""
import glob
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
GUI = os.path.join(os.path.dirname(HERE), "tool", "gui")

# a literal backslash, then x, then a hex byte of 0x80 or above
HIGH_HEX_ESCAPE = re.compile(r"\\x[89a-fA-F][0-9a-fA-F]")


def test_no_utf8_bytes_spelled_as_js_hex_escapes():
    files = glob.glob(os.path.join(GUI, "static", "js", "*.js")) + [os.path.join(GUI, "index.html")]
    assert len(files) > 1
    bad = []
    for path in files:
        text = open(path, encoding="utf8").read()
        for n, line in enumerate(text.splitlines(), 1):
            if HIGH_HEX_ESCAPE.search(line):
                bad.append("%s:%d" % (os.path.relpath(path, GUI), n))
    assert not bad, "use unicode escapes instead of hex escapes for non-ASCII characters in: " + ", ".join(bad)
