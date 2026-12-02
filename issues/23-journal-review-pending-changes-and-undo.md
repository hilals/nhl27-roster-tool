---
id: 23
title: Journal: review pending changes and undo
milestone: M4 Editing quality of life
labels: area:backend, area:frontend, type:feature
depends: 01
---

## Why
Edits write straight to the save. A change journal gives a diff view before saving, and undo/redo.

## Scope
- Record every edit (table, row, field, old, new, human description) in memory; `GET /api/pending`.
- UI "Review changes" drawer: grouped by player/team, revert individual items.
- Save writes the journal to `RosterBackups/<timestamp>.journal.json` (no EA data beyond the changed values) so a past save can be inspected or reverted.

## Acceptance criteria
- Undo/redo work for player edits, line edits and moves.
- Tests: apply N random edits, undo all, database bytes equal the original.
