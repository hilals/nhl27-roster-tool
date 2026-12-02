"""Save-dependent tests (plan item 01).

These only run when NHL27_TEST_SAVE points at a TEST slot (RosterCustom1 -
the real_save fixture refuses the Main slot RosterCustom0).
The fixture copies the slot into tmp_path, and everything here works on that
copy IN MEMORY ONLY: Roster.__init__ reads the files and rostermod.DB edits
the in-memory bytearray, but no Roster.save() is ever called, so nothing is
written back to disk - not even to the tmp copy. When the variable is unset
(as on CI) the tests are skipped.
"""
import nhlsave
import slotmap

import model
from rostermod import DB


def test_db_get_put_roundtrip_in_memory(real_save):
    """DB.put flips a bit field, DB.get reads it back, the original value is restored.

    Uses the same class the GUI model edits through (tool/gui/model.py does
    `from rostermod import DB`), and the same wBIz field lookup the whole
    tool relies on (player_get(i, 'wBIz')).
    """
    assert model.DB is DB
    r = nhlsave.Roster(real_save)
    d = DB(r.db)
    i, tag = 0, "wBIz"
    width = d.pf[tag][3]
    assert width >= 1
    v = d.get(d.P, d.pf, i, tag)
    v2 = (v + 1) % (1 << width)
    assert v2 != v
    d.put(d.P, d.pf, i, tag, v2)
    assert d.get(d.P, d.pf, i, tag) == v2
    d.put(d.P, d.pf, i, tag, v)
    assert d.get(d.P, d.pf, i, tag) == v


def test_slotmap_tags_resolve_in_real_save(real_save):
    """Every slotmap tag must exist in the real save's eGlu field map.

    Line edits read these columns with d.get(E, d.ef, row, tag), which does
    a plain fmap[tag] dict lookup; a tag missing here would raise on first
    click in the GUI.
    """
    d = DB(nhlsave.Roster(real_save).db)
    tags = [t for _, _, _, ts in slotmap.MODES for t in ts] + list(slotmap.G_TAGS) + list(slotmap.OTHER_TAGS)
    missing = [t for t in tags if t not in d.ef]
    assert not missing, f"slotmap tags missing from eGlu in this save: {missing}"
