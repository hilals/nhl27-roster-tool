"""Schema, table parity and fallback tests for the NHL 27 X-Factor table data/xfactors.json (issue #14)."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, 'scripts'))   # dump_xfactors: stdlib-only top level, safe to import

import dump_xfactors  # noqa: E402
import xfdata  # noqa: E402  (conftest puts tool/ on the path)
from check_data_hygiene import find_violations  # noqa: E402  (scripts/ is on the path via the insert above)

DATA = os.path.join(REPO, 'data', 'xfactors.json')

REQUIRED_KEYS = ('code', 'name', 'applies_to', 'description', 'source_note')


def _entries():
    return json.load(open(DATA, encoding='utf8'))


def test_file_is_a_list_of_entry_objects():
    entries = _entries()
    assert isinstance(entries, list) and entries
    for e in entries:
        assert isinstance(e, dict)
        for k in REQUIRED_KEYS:
            assert k in e, f'entry code {e.get("code")} lacks {k}'


def test_codes_unique_and_integer():
    codes = [e['code'] for e in _entries()]
    assert all(isinstance(c, int) for c in codes)
    assert len(codes) == len(set(codes)), 'duplicate codes in data/xfactors.json'


def test_applies_vocab():
    # NHL 27: no per-ability tier (the level belongs to the player); descriptions
    # are our own one-line summaries (DATA_POLICY.md), never EA's text
    for e in _entries():
        assert 'tier' not in e, e
        assert e['applies_to'] in ('skater', 'goalie'), e
        assert e['applies_to'] == ('goalie' if e['code'] >= 27 else 'skater'), e
        assert isinstance(e['name'], str) and e['name'].strip()
        assert isinstance(e['description'], str) and 20 <= len(e['description']) <= 140, f'code {e["code"]}: description missing or too long'
        assert isinstance(e['source_note'], str) and e['source_note'].strip()


def test_parities_with_model_catalog():
    """The editor's catalog (model.xf_catalog) is built from this table: same codes,
    names and applies_to, and nothing outside it."""
    import model
    cat = model.xf_catalog()
    by_code = {e['code']: e for e in _entries()}
    for kind, expected in cat.items():
        for code, name in expected.items():
            e = by_code.get(code)
            assert e, f'code {code} missing from data/xfactors.json'
            assert e['name'] == name, f'code {code}: name {e["name"]!r} != table name {name!r}'
            assert e['applies_to'] == kind, f'code {code}: applies_to {e["applies_to"]} != {kind}'
    table_codes = set(cat['skater']) | set(cat['goalie'])
    extra = set(by_code) - table_codes
    assert not extra, f'codes not in any in-repo table: {sorted(extra)}'


def test_unknown_code_falls_back_never_errors():
    e = xfdata.unknown(9999)
    assert e['name'] == 'Unknown ability (code 9999)'
    assert e['applies_to'] == 'unknown'
    assert len(e['description']) >= 20
    assert xfdata.entry(9999) == e
    known = xfdata.info(1)
    assert known and xfdata.entry(1) is known
    assert xfdata.info('not a code') is None and xfdata.info(None) is None


def test_meta_payload_shape():
    p = xfdata.meta_payload()
    assert set(p) == {str(c) for c in xfdata.catalog()}
    for k, v in p.items():
        assert set(v) == {'name', 'applies_to', 'description'}, k


def test_check_codes_cross_check():
    cat = xfdata.catalog()
    clean = {'skater': {'Elite': {1, 6}, 'Specialist': {2}}, 'goalie': {'Elite': {29}}}
    assert dump_xfactors.check_codes(clean, cat) == []
    miss = dump_xfactors.check_codes({'skater': {'Elite': {11}}, 'goalie': {}}, cat)
    assert miss == [('skater', 'Elite', 11)]
    # a goalie code sitting in the skater table is an applies_to mismatch
    bad = dump_xfactors.check_codes({'skater': {'All-Star': {29}}, 'goalie': {}}, cat)
    assert bad == [('skater', 'All-Star', 29)]


def test_xfactors_json_not_denylisted():
    # our own words: committable (DATA_POLICY.md "Original Descriptions & Research")
    assert find_violations(['data/xfactors.json'], repo_root=REPO) == []
