---
id: 14
title: X-Factor description data file (own wording)
milestone: M2 X-Factor and info UX
labels: area:data, area:xfactor, type:feature
depends: 
---

## Why
Hovering an X-Factor should explain what it does. No description data exists in the repo.

## Scope
- Create `data/xfactors.json`: for each X-Factor / Superstar ability code used by the game: `code`, `name`, `tier` (X-Factor vs Superstar), `applies_to` (skater / goalie / position), `description` (**our own words**, one or two sentences), `source_note`.
- Names of abilities may be taken from the game UI; **descriptions must be written by us**, not copied from EA text or wikis.
- Script `scripts/dump_xfactors.py` lists the codes actually present in a save, so we can detect any code missing from the JSON.

## Acceptance criteria
- Every code present in a real save has an entry (script reports 0 missing).
- File validated by a schema test.
- Unknown codes fall back to "Unknown ability (code N)" in the UI, never an error.

## Notes
Goalie codes 207/208/212/213 are not yet understood; see {#16}.
