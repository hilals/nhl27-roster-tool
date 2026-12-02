---
id: 09
title: Team roster view for any league team
milestone: M1 Multi-league core
labels: area:backend, area:frontend, type:feature
depends: 07, 08
---

## Scope
Generalise `model.team(tri)` and `ops` helpers that take a `tri` (NHL abbreviation) so they accept a team number. Add `GET /api/team?n=<number>`.
- Players sorted F/D/G, dressed first, as today.
- Show player league, age and position; clicking opens the existing player editor.

## Acceptance criteria
- Works for all leagues in {#07}; NHL tri-based URLs still work.
- No call site still depends on `sync.TRI_TEAM0` for non-NHL teams (grep in PR description).
