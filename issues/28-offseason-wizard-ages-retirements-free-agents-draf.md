---
id: 28
title: Offseason wizard: ages, retirements, free agents, draft class
milestone: M4 Editing quality of life
labels: area:backend, area:frontend, type:feature
depends: 23, 12
---

## Scope
A guided multi-step flow with preview at each step: age everybody, retire players over a threshold, create/refresh a draft class, assign picks, move unsigned players to free agency, fill rosters to league rules ({#12}).

## Acceptance criteria
- Each step is optional and fully undoable ({#23}).
- Dry-run summary counts shown before commit.
- Documented what the game itself recalculates on load vs what we must change.
