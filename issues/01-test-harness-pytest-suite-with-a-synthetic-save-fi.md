---
id: 01
title: Test harness: pytest suite with a synthetic save fixture
milestone: M0 Foundations
labels: area:testing, type:chore, good-first-agent-task
depends: 
---

## Why
Nothing in the repo has automated tests. Every later issue (multi-league, sync, undo) edits bit-packed save data, so we need a safety net before refactoring.

## Scope
- Add `tests/` and a `pytest` setup (`requirements-dev.txt`).
- Build a **synthetic fixture**: a tiny generated save-like database made by the tool's own code paths (e.g. create a few teams/players through `tool/gui/ops.py` on an in-memory or temp copy of a save). **Do not commit any real EA save file or EA-derived data.**
- If a real save is needed locally, tests must read its path from env var `NHL24_TEST_SAVE` and `pytest.skip` when it is unset (CI will skip them).
- First tests: `DB.get/put` round-trip on a bit field, `model.configure()` path logic (temp dirs), `slotmap` decode/encode round-trip, `sync.TRI_TEAM0` has 32 unique entries, portrait placeholder creation (`model.ensure_portrait_placeholders`).

## Acceptance criteria
- `python -m pytest` passes on a clean checkout with no game files present (save-dependent tests skipped, not failed).
- At least 15 meaningful tests; README section "Running tests".
- No file under `tests/` contains EA data (player names/ratings from the game).

## Notes for implementers
Pure-logic modules (`slotmap.py`, path config in `gui/model.py`, `dfo_match.py`) are the easiest first targets. Keep tests fast (< 10 s total).

## Out of scope
Browser/UI tests (see {#04}).
