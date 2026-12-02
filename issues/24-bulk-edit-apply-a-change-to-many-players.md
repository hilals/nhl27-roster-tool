---
id: 24
title: Bulk edit: apply a change to many players
milestone: M4 Editing quality of life
labels: area:frontend, area:backend, type:feature
depends: 34, 23
---

## Scope
From search results ({#34}) select rows and apply: set/add-to attribute, set ability, change contract field (when known), move team, set handedness, regenerate portrait placeholder. Preview count and sample before applying; journal entry per bulk edit.

## Acceptance criteria
- Cannot exceed attribute min/max; shows clamped count.
- Bulk edit of 500 players finishes under 5 seconds.
