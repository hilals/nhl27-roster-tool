---
id: 07
title: League registry module (tool/leagues.py)
milestone: M1 Multi-league core
labels: area:leagues, area:backend, type:feature
depends: 06
---

## Scope
Create `tool/leagues.py` exposing:

```python
LEAGUES: dict[str, League]   # key like "nhl", "ahl", "echl", "ohl", ...
League(key, name, team_numbers, tier, roster_rules)   # roster_rules: see {#12}
league_of(team_number) -> League | None
teams_in(league_key) -> list[TeamRef(number, name, tri|None)]
```
Use findings from {#06}. Leagues with no usable roster data are listed but flagged `playable=False`.

## Acceptance criteria
- Every team number 1..N is classified or explicitly "unknown".
- Existing NHL code keeps working; `sync.TRI_TEAM0` stays for backwards compatibility but new code uses the registry.
- Unit tests for `league_of` boundaries.

## Notes
`Team` in `tool/lineup.py` already accepts a team0 index (used for AHL), so lines code can be generalised without rewriting.
