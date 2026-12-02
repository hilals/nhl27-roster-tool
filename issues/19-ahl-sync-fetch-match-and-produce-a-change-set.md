---
id: 19
title: AHL sync: fetch, match, and produce a change set
milestone: M3 League sync
labels: area:sync, area:leagues, type:feature
depends: 17, 18, 10
---

## Scope
Implement the chosen AHL `Source` ({#17}, {#18}):
- Rosters: add missing real players, move players between NHL/AHL/ECHL affiliations, mark free agents.
- Optional: lines (via {#10}) and injuries.
- Match with `dfo_match` logic; unmatched players are listed for manual action, never silently created.
- New players get **placeholder ratings** per policy {#21}.

## Acceptance criteria
- Dry-run prints a readable change set; a real run applies via the same backup + journal path as DFO apply.
- Re-running immediately yields an empty change set (idempotent).
- Recorded-fixture tests for the matcher (accents, suffixes like Jr., duplicate names, mid-season trades).
