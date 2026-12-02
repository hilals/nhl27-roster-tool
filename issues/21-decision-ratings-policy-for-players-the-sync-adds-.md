---
id: 21
title: Decision: ratings policy for players the sync adds or changes
milestone: M3 League sync
labels: decision, area:sync, area:data
depends: 
---

## Question
When a real prospect/AHL player is missing from the game, what overall/attribute values do we give them, without copying EA data?

## Options to evaluate
1. Template by age + position + league tier (our own formula, documented).
2. Derive from public stats (points/game, save %) with a transparent formula.
3. User-provided CSV only.
4. Mix: formula default, CSV override.

## Deliverable
`docs/ratings-policy.md` with the chosen option, formula, examples using made-up players, and a rule that **ratings of existing game players are never overwritten by sync** unless the user ticks it. Implement as `tool/ratings_policy.py` after approval.

## Acceptance criteria
Maintainer sign-off recorded in the issue before any code merges.
