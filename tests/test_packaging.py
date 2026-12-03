"""Packaging tests (issue #32, plan item 32): the stage-hygiene walker used by
the build and the release workflow, plus light structural guards that the
build script pins the embedded interpreter, repairs the _pth file, and runs
the hygiene check before zipping, and that the README install fits in five
steps. No network, no build is actually run here (CI's release job does that
on a clean runner).
"""
import importlib.util
import os
import re
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_REPO, "tool"))
sys.path.insert(0, os.path.join(_REPO, "tool", "gui"))

spec = importlib.util.spec_from_file_location('check_stage', os.path.join(_REPO, 'packaging', 'check_stage.py'))
check_stage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_stage)


def _read(rel):
    return open(os.path.join(_REPO, rel), encoding='utf8').read()


# ------------------------------------------------------------- stage hygiene

def test_stage_hygiene_flags_every_denied_kind(tmp_path):
    (tmp_path / 'RosterCustom5').mkdir()
    (tmp_path / 'RosterCustom5' / 'DATA').write_text('x', encoding='utf8')
    (tmp_path / 'config.json').write_text('{"saves": "C:\\Users\\hilal"}', encoding='utf8')
    (tmp_path / 'shots').mkdir()
    (tmp_path / 'shots' / 'face.dds').write_bytes(b'\x00')
    (tmp_path / 'big.bin').write_bytes(b'0' * (6 * 1024 * 1024))
    v = dict((p, r) for p, r in check_stage.check_dir(str(tmp_path)))
    joined = ' | '.join('%s (%s)' % (p, r) for p, r in v.items())
    assert 'RosterCustom5/DATA' in v or 'RosterCustom5/data' in v     # an EA save slot
    assert 'config.json' in v                                          # user paths
    assert any(p.startswith('shots/') and p.endswith('.dds') for p in v)
    assert any('6.00 MB' in r for _p, r in v.items())              # the 5 MB cap
    assert v, joined


def test_stage_hygiene_passes_a_clean_tree(tmp_path):
    (tmp_path / 'tool').mkdir()
    (tmp_path / 'tool' / 'server.py').write_text('print(1)\n', encoding='utf8')
    (tmp_path / 'data').mkdir()
    (tmp_path / 'data' / 'xfactors.json').write_text('{}\n', encoding='utf8')
    (tmp_path / 'README.md').write_text('hi\n', encoding='utf8')
    assert check_stage.check_dir(str(tmp_path)) == []


def test_stage_hygiene_flags_user_dir_and_backups(tmp_path):
    """Directory-style denials (user/, RosterBackups/) are caught through the
    files they hold - the walker only ever sees file paths."""
    (tmp_path / 'user' / 'portrait_override').mkdir(parents=True)
    (tmp_path / 'user' / 'portrait_override' / 'x.png').write_bytes(b'')
    (tmp_path / 'RosterBackups' / 'RosterCustom5.bak').mkdir(parents=True)
    (tmp_path / 'RosterBackups' / 'RosterCustom5.bak' / 'DATA').write_text('x', encoding='utf8')
    paths = {p for p, _r in check_stage.check_dir(str(tmp_path))}
    assert any('user/' in p for p in paths)
    assert any('RosterBackups' in p for p in paths)


# ------------------------------------------------------------ the build script

def test_build_script_pins_the_embedded_python_and_repairs_the_pth():
    ps1 = _read(os.path.join('packaging', 'build_windows.ps1'))
    assert "[string]$PyEmbed = '3.11.9'" in ps1
    assert 'python.org/ftp/python' in ps1 and 'embed-amd64.zip' in ps1
    assert re.search(r"^\s*import site", ps1, re.M) or "'import site'" in ps1
    assert "Lib\\site-packages" in ps1
    assert re.search(r"pip install .*lz4 xxhash", ps1)


def test_stage_hygiene_exempts_the_bundled_interpreter_from_the_size_cap(tmp_path):
    # the build's waiver: the bundled interpreter's >5 MB DLLs are fine...
    (tmp_path / 'python').mkdir()
    (tmp_path / 'python' / 'python311.dll').write_bytes(b'0' * (6 * 1024 * 1024))
    assert check_stage.check_dir(str(tmp_path), size_exempt_prefixes=('python/',)) == []
    # ...but denylist patterns are never waived, and the cap still bites elsewhere
    (tmp_path / 'python' / 'config.json').write_text('{}', encoding='utf8')
    v = check_stage.check_dir(str(tmp_path), size_exempt_prefixes=('python/',))
    assert any(p.startswith('python/') and p.endswith('config.json') for p, _r in v)
    (tmp_path / 'big.bin').write_bytes(b'0' * (6 * 1024 * 1024))
    v = check_stage.check_dir(str(tmp_path), size_exempt_prefixes=('python/',))
    assert any('big.bin' in p for p, _r in v)


def test_build_script_stages_via_git_archive_and_checks_before_zip():
    ps1 = _read(os.path.join('packaging', 'build_windows.ps1'))
    assert 'git -C $root archive --format=zip' in ps1
    call = "check_stage.py') $stage python/"
    assert call in ps1, 'the hygiene check must run on the stage, waiving the size cap for python/ only'
    assert ps1.index(call) < ps1.index('Compress-Archive'), 'hygiene check must run before the zip'
    assert 'nhl27-roster-editor-v' in ps1
    # the version comes from the tool, not a hand-edited constant
    assert "tool\\gui\\version.py" in ps1


def test_release_workflow_builds_on_tag_and_attaches_the_zip():
    yml = _read(os.path.join('.github', 'workflows', 'release.yml'))
    assert re.search(r"tags:\s*\['v\*'\]", yml)
    assert 'windows-latest' in yml
    assert 'build_windows.ps1 -Smoke' in yml
    assert 'softprops/action-gh-release' in yml
    # only the editor zip: the build also downloads python-*-embed-amd64.zip into dist/, which must not be attached
    assert 'packaging/dist/nhl27-roster-editor-v*.zip' in yml
    # the updater verifies the download against this file, so the release must carry it
    assert 'Get-FileHash -Algorithm SHA256' in yml and 'packaging/dist/nhl27-roster-editor-v*.zip.sha256' in yml
    assert 'packaging/dist/*.zip' not in yml


def test_readme_install_is_under_five_steps():
    md = _read('README.md')
    m = re.search(r'^## Install.*?\n(.*?)(?=^## )', md, re.M | re.S)
    assert m, 'README must have an "## Install" section'
    steps = re.findall(r'^\d+\. ', m.group(1), re.M)
    assert 1 <= len(steps) <= 5, 'the install must fit in under 5 steps, found %d: %r' % (len(steps), steps)
