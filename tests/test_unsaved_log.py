"""The footer's "Unsaved changes" list (Model.log) is emptied by a save.

It used to survive a save: edited and the undo snapshots were reset but the list kept drawing
what was already written. Needs NHL27_TEST_SAVE (a test slot); works on a tmp copy only, with
the backups folder redirected into tmp too.
"""
import os
import shutil

import model


def test_the_unsaved_changes_log_is_emptied_by_a_save(real_save, tmp_path, monkeypatch):
    # a save keeps the slot name inside the files, so the copy gets a real slot name
    slot = "RosterCustom1"
    saves = tmp_path / "saves"
    shutil.copytree(real_save, saves / slot)
    monkeypatch.setattr(model, "SAVES", str(saves))
    monkeypatch.setattr(model, "BACKUPS", str(tmp_path / "backups"))
    monkeypatch.setattr(model, "PORT_DIR", "")
    monkeypatch.setattr(model, "WRITABLE", [slot])
    m = model.Model(slot)

    def edit_someone(start):
        for i in range(start, m.d.P.n):
            if m.names[i][1] and m.rows(i)[0]:
                ovr = m.summary(i)["ovr"]
                assert m.edit(i, {"ovr": ovr + 1 if ovr < 99 else ovr - 1}), "the edit changed nothing"
                return i

    first = edit_someone(0)
    assert m.log and m.edited == {first}
    m.save(slot)
    assert m.log == [] and m.edited == set()           # nothing is unsaved any more
    second = edit_someone(first + 1)
    assert [e[0] for e in m.log] == [second]           # only the edit made after the save is listed
    assert os.path.isdir(tmp_path / "backups")         # the save made its backup in tmp, not in the real folder
