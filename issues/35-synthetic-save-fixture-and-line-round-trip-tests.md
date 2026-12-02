---
id: 35
title: Tests: synthetic save fixture and line round-trip
milestone: M0 Foundations
labels: area:testing, type:chore
depends: 01
---

## Why
Issue {#01} shipped the pytest suite but left out two items from its scope: a synthetic save-like database generated without any EA data, and a decode/encode round-trip for lines. Without them, the bit-field and line logic is only tested when a real test slot is available (`NHL24_TEST_SAVE`), so CI will skip it. Later refactors ({#03}) and the multi-league lines work need this safety net.

## Scope
Two phases. Phase 1 is a spike and ends with a document and a maintainer OK before any test code is written.

**Phase 1: spike.** Write `docs/synthetic-fixture-spike.md` (no app code, no tests) answering, with file and line references:
- Which tables and field tags `rostermod.DB.__init__` needs to construct, and which extra ones `lineup.Team`, `read_lines` and `set_all` need.
- Whether the container format (the `edb.py` directory of tag/offset entries, table headers and field lists) is fully determined by the code. List anything that is not (CRC fields, unexplained header bytes).
- A proposed builder API.

Key idea: `edb.Table` reads each table's field list (type, bit offset, tag, width) from the data itself, so a synthetic blob can choose its own made-up bit layout and `DB(blob)` will parse it. Only the container format and the table/field tags are taken from the code. Do not guess either.

**Phase 2: build** (only if Phase 1 finds nothing unknown):
- `tests/synthetic_db.py`: deterministic builder for a tiny database (a few players on two fake teams, fake ids 900001+, fake names).
- `tests/test_synthetic_db.py`: `DB.get/put` round-trip including a field that straddles a byte boundary and one at the maximum value for its width; neighbouring fields unchanged after a put; every slotmap tag resolves in the synthetic `eGlu` map; a line round-trip (read a team's lines, write them back, `eGlu` bytes identical).
- A short paragraph in the "Running tests" section of `GUI_README.md`.

## Acceptance criteria
- `python -m pytest` with no `NHL24_TEST_SAVE` set runs the new tests (they pass, they are not skipped) in under 10 s total.
- No EA data, real names or real ratings anywhere; no app code changed.
- If Phase 1 finds an unknown, the issue ends with the spike document and a question to the maintainer instead of Phase 2.

## Notes for implementers
The existing real-save tests (`tests/test_real_save.py`) stay as they are. Never write to a real save; the synthetic blob needs no files at all.

## Out of scope
Browser/UI tests (see {#04}). CI itself (see {#02}). Generating a full valid `.sfo` / `RosterCustomN` slot the game can load.
