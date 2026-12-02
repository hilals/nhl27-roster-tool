---
id: 11
title: Lines diagnostics and repair across leagues
milestone: M1 Multi-league core
labels: area:lines, type:feature
depends: 10
---

## Scope
A "Check all lines" tool: scans every team in a chosen league and lists teams with missing goalie, too few/many dressed players, players on lines who are no longer on the team, empty roster rows. One-click "repair" per team (auto-fill) with a preview.

## Acceptance criteria
- Report is exportable as text; repairs go through the journal from {#23} when available, otherwise create a backup first.
- Runs on a full league in under 10 seconds.
