---
id: 34
title: Global player search and filters across leagues
milestone: M1 Multi-league core
labels: area:frontend, area:backend, type:feature
depends: 07
---

## Scope
Search by name across all leagues with filters: league, team, position, age range, ovr range, handedness, X-Factor, free agents only. Sortable results table; click to open editor; "show in team" link.

## Acceptance criteria
- Search returns in under 300 ms for the full database (index built once per loaded save).
- Filters combine; results count shown; works for created players.
