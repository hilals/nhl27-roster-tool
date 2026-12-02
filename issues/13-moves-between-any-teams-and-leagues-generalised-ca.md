---
id: 13
title: Moves between any teams and leagues (generalised call-up/send-down)
milestone: M1 Multi-league core
labels: area:backend, area:frontend, type:feature
depends: 09
---

## Scope
Generalise the NHL/AHL move logic in `ops.py` (`dXSB`, owner club `dbBW`, roster rows `eGlu`, line slots) to any pair of teams, including free agents (0). Rules: keep the NHL owner club consistent when moving within an affiliate system; clear line slots on the old team; allocate/free roster rows.

## Acceptance criteria
- Drag/drop or "Move to..." dialog with league + team pickers.
- No orphaned roster rows and no player on two teams after a move (assert in tests).
- Moves are previewable and undoable ({#23}).
