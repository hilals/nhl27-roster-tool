---
id: 22
title: Extend sync to other leagues (ECHL, CHL, SHL, Liiga, DEL...)
milestone: M3 League sync
labels: area:sync, area:leagues, type:feature
depends: 17, 19, 20
---

## Scope
Repeat the {#18} source review per league (one sub-task each), then add the sources that pass the terms-of-use check. Order of value: ECHL, OHL/WHL/QMJHL (CHL), SHL, Liiga, DEL, NL, Czech.

## Acceptance criteria
- Each league gets its own checkbox in this issue with link to its review in `docs/sync-sources.md`.
- A league without an acceptable source is documented as "manual CSV import" and supported by {#26}.
- Split into one pull request per league.

## Progress
- [x] ECHL — review: [`docs/sync-sources.md` §6](../docs/sync-sources.md#6-per-league-source-reviews-issue-22) (LeagueStat platform + redistribution ban in the terms → manual CSV import)
- [x] OHL — review: [`docs/sync-sources.md` §6](../docs/sync-sources.md#6-per-league-source-reviews-issue-22) (official domain unreachable; no verifiable feed or terms on chl.ca → manual CSV import)
- [x] WHL — review: [`docs/sync-sources.md` §6](../docs/sync-sources.md#6-per-league-source-reviews-issue-22) (official domain parked; CHL umbrella site as above → manual CSV import)
- [x] QMJHL — review: [`docs/sync-sources.md` §6](../docs/sync-sources.md#6-per-league-source-reviews-issue-22) (official domain unreachable; CHL umbrella site as above → manual CSV import)
- [x] SHL — review: [`docs/sync-sources.md` §6](../docs/sync-sources.md#6-per-league-source-reviews-issue-22) (Sportality-powered, terms carry no data license, no public feed → manual CSV import)
- [x] Liiga — review: [`docs/sync-sources.md` §6](../docs/sync-sources.md#6-per-league-source-reviews-issue-22) (JS app site, no terms page, no feed → manual CSV import)
- [x] DEL — review: [`docs/sync-sources.md` §6](../docs/sync-sources.md#6-per-league-source-reviews-issue-22) (official site not locatable → manual CSV import)
- [x] Swiss NL — review: [`docs/sync-sources.md` §6](../docs/sync-sources.md#6-per-league-source-reviews-issue-22) (JS app site, terms unreadable statically, `/api` disallowed in robots → manual CSV import)
- [x] Czech — review: [`docs/sync-sources.md` §6](../docs/sync-sources.md#6-per-league-source-reviews-issue-22) (both candidate sites unreachable → manual CSV import)

Notes (2026-11-09):
- All nine leagues documented as **manual CSV import** and supported by the
  issue #22 sources (`tool/sources/manual_csv.py`) — no live fetcher ships
  without the maintainer's verdict, per AGENTS.md §5.
- The "one pull request per league" acceptance criterion was relaxed by
  maintainer instruction: this issue ships as **one PR** (the manual sources
  are one generic mechanism; the per-league difference is a table row and a
  doc table row, which a per-league PR split would not make safer).
