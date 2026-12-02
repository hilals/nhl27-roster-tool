---
id: 12
title: Per-league roster rules config
milestone: M1 Multi-league core
labels: area:leagues, area:backend, type:feature
depends: 07
---

## Why
`_team_state` hard-codes NHL rules (18 skaters + 2 goalies dressed). Other leagues differ (roster maximums, dressed counts).

## Scope
- `roster_rules` per league in `tool/leagues.py` (dressed skaters/goalies, max roster, line structure) with sources noted in `docs/leagues.md` (verify against what the game actually enforces, by experiment).
- `_team_state(...)` takes rules; health messages mention the league rules.

## Acceptance criteria
- NHL output unchanged. Other leagues no longer report false problems.
- Unknown league falls back to "no rules, info only".
