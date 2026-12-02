---
id: 20
title: Sync diff UI: preview, select, apply, rollback
milestone: M3 League sync
labels: area:frontend, area:sync, type:feature
depends: 17
---

## Scope
One reusable "Sync" page for every source: pick league + source, **Preview** shows a grouped diff (added, moved, removed, line changes, injuries, unmatched) with checkboxes; **Apply** writes only the checked items; shows a summary and where the backup went. Replaces the DFO-specific preview where sensible.

## Acceptance criteria
- Nothing is written before Apply; Apply creates a backup first.
- Unmatched players have a "search and link" action that remembers the link (`data/links.json`, local only).
- Works for DFO (NHL) and AHL ({#19}) without sync-specific UI code.
