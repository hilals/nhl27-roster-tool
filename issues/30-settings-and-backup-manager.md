---
id: 30
title: Settings and backup manager
milestone: M4 Editing quality of life
labels: area:frontend, area:backend, type:feature
depends: 04
---

## Scope
UI to list backups (`RosterBackups`), see size/date/slot, restore into a chosen test slot, delete old ones beyond a retention setting (uses delete via OS trash, never permanent delete on behalf of the user without confirmation), and show current paths/writable slots (existing `/api/paths`).

## Acceptance criteria
- Restore always makes a fresh backup of the target first.
- The Main slot cannot be overwritten without an explicit second confirmation.
