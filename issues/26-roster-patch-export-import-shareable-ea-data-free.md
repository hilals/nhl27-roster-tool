---
id: 26
title: Roster patch export/import (shareable, EA-data-free)
milestone: M4 Editing quality of life
labels: area:backend, area:sharing, type:feature
depends: 23, 05
---

## Why
`ops.export_package` bundles the tool. Users also want to share **their changes** (new players, line sets, moves) without sharing EA data.

## Scope
- Export a `.nhlpatch.json` containing only changes the user made (from the journal), identified by stable keys (name + dob + team) rather than raw database dumps.
- Import validates, previews via the sync diff UI ({#20}), then applies with backup.
- Also supports CSV import for leagues without a sync source.

## Acceptance criteria
- A patch made on one save applies cleanly to another save with the same players, and reports conflicts otherwise.
- Patch files contain no portraits or ratings copied from EA unless the user created them.
