---
id: 17
title: Sync source interface and plugin structure
milestone: M3 League sync
labels: area:sync, area:backend, type:refactor
depends: 07
---

## Why
Sync today is NHL-specific (`dfosync.py`, `nhlapi.py`) and one AHL scrape (`ahl_apply.py`). We need one interface so adding a league is a small plugin.

## Scope
`tool/sources/base.py`:

```python
class Source:
    key: str; league: str; needs_network: bool
    def fetch_teams(self) -> list[SrcTeam]       # name, tri/slug, roster, optional lines, optional injuries
    def fetch_player(self, ref) -> SrcPlayer     # name, pos, shoots, age/dob, stats, optional ratings
```
Plus a **matcher** helper (name normalisation, accents, nicknames, team + position + age tie-breakers) shared by all sources, reusing `dfo_match.py`.
Move DFO to `tool/sources/dailyfaceoff.py` and wrap existing AHL code as a source without behaviour change.

## Acceptance criteria
- Existing DFO preview/apply works unchanged (regression test with recorded fixtures, no network in tests).
- Each source declares what it can sync: `rosters`, `lines`, `injuries`, `stats`.
- Sources never write to the save directly; they return a **change set** ({#20}).
