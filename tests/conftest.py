"""Shared pytest setup: put the tool's modules on sys.path and provide the optional real-save fixture.

Real-save tests only run when NHL27_TEST_SAVE points at a *test* slot folder
(RosterCustom1 - never the Main slot RosterCustom0). When the variable is
unset (as on CI) those tests are skipped. The fixture hands out a copy under
tmp_path so tests can never touch the original save.
"""
import os
import shutil
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO_ROOT, "tool"))
sys.path.insert(0, os.path.join(REPO_ROOT, "tool", "gui"))

REQUIRED_SLOT_FILES = ("DATA", "INDEX", "NAME")
MAIN_SLOT = "rostercustom0"


@pytest.fixture
def real_save(tmp_path):
    """Path to a copy of the save slot given in NHL27_TEST_SAVE (skipped when unset)."""
    raw = os.environ.get("NHL27_TEST_SAVE")
    if not raw:
        pytest.skip("NHL27_TEST_SAVE is not set (point it at a test slot, e.g. <Faceoff>\\_SaveData\\PPSA34063\\RosterCustom1)")
    slot = os.path.realpath(os.path.expanduser(raw.strip().strip('"').strip("'")))
    if os.path.basename(os.path.normpath(slot)).lower() == MAIN_SLOT:
        pytest.fail(
            f"refusing to run save tests on the Main slot: {slot} "
            "(use the test slot RosterCustom1)"
        )
    missing = [f for f in REQUIRED_SLOT_FILES if not os.path.isfile(os.path.join(slot, f))]
    if missing:
        pytest.fail(
            f"NHL27_TEST_SAVE must point at a RosterCustomN slot folder; missing: {', '.join(missing)} (got {slot})"
        )
    dest = tmp_path / "slot"
    shutil.copytree(slot, dest)
    return str(dest)
