---
id: 08
title: Teams tab: league selector and all teams
milestone: M1 Multi-league core
labels: area:frontend, area:leagues, type:feature
depends: 07, 04
---

## Why
`model.teams()` loops `range(32)` and the Teams tab shows NHL only.

## Scope
- API: `GET /api/leagues`, `GET /api/teams?league=<key>`; `model.teams(league)` built on {#07}.
- UI: league dropdown (remembered per session) above the team list; health badge per team (roster size, dressed counts, issues) using that league's rules from {#12}.
- Default stays NHL.

## Acceptance criteria
- Can browse AHL, ECHL, CHL leagues, SHL, Liiga, DEL etc. and see every team.
- Team health works for NHL exactly as today (no regression).
- Empty/unplayable leagues show a clear explanation instead of an error.
