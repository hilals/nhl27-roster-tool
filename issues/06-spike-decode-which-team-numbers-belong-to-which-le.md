---
id: 06
title: Spike: decode which team numbers belong to which league
milestone: M1 Multi-league core
labels: spike, area:leagues, type:research
depends: 
---

## Goal
Produce a verified table of `dXSB` team numbers to leagues so a registry ({#07}) can be built from data, not guesses.

## Known baseline (verify, do not trust)
`dXSB = index+1`; 0 free agent; NHL 1-32; AHL 37-68; ECHL 69-96; OHL 99-116; QMJHL 117-134; WHL 135-156; Top Prospects 157-158; Swedish 2nd tier 163-172; SHL 173-186; Liiga 187-201; DEL 202-215; Czech 216-229; Swiss NL 230-243; Austrian/other 244-268; classic/legends/all-time 271-304; national teams 305-379; misc 382, 394-396, 501-502, 603+.

## Tasks
1. Dump team names from table `kOtt` (via `sync.Sync.tname`) for every index and check each range above; list gaps and mislabelled entries.
2. For every team, count players with that `dXSB` and roster rows (`eGlu`) to see which teams are real, playable rosters vs empty shells.
3. Check whether the database has an explicit league/conference/division table we can read instead of hard-coded ranges (look through table list in `nhlsave`).
4. Document findings in `docs/leagues.md` (a table; **team names are fine, no ratings**).

## Acceptance criteria
- `docs/leagues.md` with league, team-number range, team count, players per team (min/avg/max), roster rows present (yes/no), and notes.
- Script `scripts/dump_leagues.py` that regenerates the table from a save.
- A clear recommendation: data-driven lookup vs hard-coded ranges.
