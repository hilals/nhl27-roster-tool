---
id: 10
title: Lines editor for any team in any league
milestone: M1 Multi-league core
labels: area:lines, area:frontend, area:backend, type:feature
depends: 07, 09
---

## Why
The user wants to change lines for every league, not only the NHL. `ops.lines_state` currently resolves a team through `sync.TRI_TEAM0[tri]`.

## Scope
- `lines_state(team_number)` / `lines_apply(team_number, spec)` using `lineup.Team(m, team0_index)`; PP/PK slots are already decoded in `tool/slotmap.py`.
- UI: the lines tab gets the same league + team selectors as {#08}.
- Auto-fill lines by ovr/position for a team (button), for any league.
- Keep existing NHL behaviour and the save-safety rules (writes only to allowed slots).

## Acceptance criteria
- AHL, ECHL and CHL teams can be opened, edited and saved; game shows the lines (verify using {#33} checklist for at least AHL + one other league).
- Illegal states (duplicate player in a slot, wrong position count) are flagged before save.
- Tests with the synthetic fixture where possible.

## Risks
Slot columns may differ per league. If so document the differences in `docs/leagues.md` and drive the UI from {#12}.
