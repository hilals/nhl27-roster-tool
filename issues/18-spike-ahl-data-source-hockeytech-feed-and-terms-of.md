---
id: 18
title: Spike: AHL data source (HockeyTech feed) and terms-of-use review
milestone: M3 League sync
labels: spike, area:sync, type:research, legal
depends: 
---

## Goal
Decide where live AHL rosters (and ideally lines/injuries) can come from legally and reliably.

## Candidates
- AHL's own site/feed (HockeyTech "LeagueStat"-style JSON endpoints used by theahl.com).
- NHL club prospect pages / `api-web.nhle.com` prospects data for affiliations.
- Third-party sites (StatsCrew scrape = current static data; DailyFaceoff has no AHL).

## Tasks
1. For each candidate: URL pattern, fields available (roster, positions, shoots, birthdate, jersey, injuries, lines), update frequency, auth/keys required.
2. **Read and quote the terms of use / robots.txt** (short excerpt, link) and give a clear verdict: allowed for a personal local tool? allowed to ship in an open repo? If unclear, say so; do not assume.
3. Prototype one fetch for 3 teams; record sample response shape (structure only, no bulk data committed).
4. Recommendation with fallback (manual CSV import if no source is acceptable).

## Acceptance criteria
`docs/sync-sources.md` with the comparison table, verdicts, and a recommended source. No keys or private endpoints committed. The maintainer approves the verdict before {#19} starts.
