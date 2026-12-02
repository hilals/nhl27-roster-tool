# Roadmap: NHL 24 Roster Tool

Status: planning document, written 2026-11-04. Source of truth for *what* we build and *in what order*.
Each item below is also a GitHub issue (see `issues/` and `scripts/publish_issues.py`).

## 1. Where we are

The tool is a local Python web GUI (`run_gui.bat`) that edits the NHL 24 save through the `nhlsave` library.

Works today:
- Players: search/edit attributes, X-Factors, create players, portraits (empty placeholder files make created players show correctly on single-player screens).
- Teams: **NHL only** (`model.teams()` loops `range(32)`, `ops.lines_state` resolves teams through `sync.TRI_TEAM0`).
- Lines: NHL lines including power play / penalty kill slots (`tool/slotmap.py`).
- Sync: NHL lines/rosters from Daily Faceoff (`tool/sources/dailyfaceoff.py`), AHL rosters from a **static** scrape (`data/ahl_rosters.txt`, applied with `tool/ahl_apply.py`, `tool/ahl_lines.py`; both leagues are now source plugins in `tool/sources/`; not yet in the GUI).
- First-run game-folder picker, backups, share-export package (`ops.export_package`).

Known limits: no automated tests; `ops.py` and `index.html` are very large; no league concept beyond NHL/AHL; team-select screen shows grey silhouettes (decided: accepted).

Useful fact: `lineup.Team` already accepts a team0 index (it was written for AHL teams), so most "all leagues" work is generalising callers, not rewriting the lines engine.

## 2. Goals (from the maintainer)

1. Support **every league in the game** (teams, rosters, health checks).
2. **Change lines for all of them.**
3. **Sync other leagues**, starting with the AHL.
4. **Hover an X-Factor to read what it does.**
5. More quality-of-life features (journal/undo, bulk edit, compare, patches, portrait library, offseason wizard, packaging).

## 3. Principles

- **Safety first.** Every write makes a backup. Experiments only in test slots (RC5/RC6). Main slot (RC4) needs explicit confirmation.
- **No EA data in the repo or in anything shared.** Descriptions are written in our own words. See `DATA_POLICY.md` ([05]).
- **No big rewrites.** Keep the plain web UI (no React/Flutter, no build step). Split big files first ([03], [04]), then add features.
- **Data-driven leagues.** One registry ([07]) instead of `if league == "AHL"` scattered around.
- **Verify in game.** A change is done when it passes the checklist in `docs/verification.md` ([33]).
- **Spikes before features.** Unknown save fields and unknown data sources get a research issue with a written result before any build issue starts.
- **Legal check for every data source** ([18], [22]).

## 4. Milestones

| Milestone | Outcome | Items |
|---|---|---|
| M0 Foundations | Tests, CI, smaller files, clean data policy | [01] [02] [03] [04] [05] |
| M1 Multi-league core | All leagues browsable; lines editable everywhere | [06] [07] [08] [09] [10] [11] [12] [13] [34] |
| M2 X-Factor and info UX | Hover descriptions everywhere; goalie codes decoded | [14] [15] [16] |
| M3 League sync | Pluggable sources; AHL first; diff UI; ratings policy | [17] [18] [19] [20] [21] [22] |
| M4 Editing quality of life | Undo/journal, bulk edit, compare, patches, portraits, offseason | [23] [24] [25] [26] [27] [28] [29] [30] |
| M5 Packaging and release | Help, one-click Windows package, verification | [31] [32] [33] |

Milestones overlap in practice: M2 only depends on the UI split, so it can run in parallel with M1.

## 5. Dependency graph

```
01 tests ──► 02 CI ───────────────┐
   │                              ├──► 32 packaging
   ├──► 03 split ops              │
   ├──► 04 split html ──► 15 hover tooltip, 27 portraits, 30 backups, 31 help
   └──► 23 journal ──► 24 bulk, 26 patches, 28 offseason, 11 repair
05 data hygiene ──► 26, 32

06 spike leagues ──► 07 registry ──► 08 teams tab ──► 09 team view ──► 10 lines ──► 11 diagnostics
                          │                                  └──► 13 moves
                          ├──► 12 league rules ──► 28
                          ├──► 34 search ──► 24, 25
                          └──► 17 source interface ──► 19 AHL sync ──► 20 diff UI ──► 22 more leagues
18 AHL source spike ──► 19                      21 ratings policy ──► 19
14 xfactor data ──► 15            16 goalie codes ──► 14
```

## 6. Suggested order of work

1. [05] and [01] in parallel (no code conflicts), then [02].
2. [06] (research, can start immediately and needs only the game save).
3. [03], [04] refactors one at a time, merged before feature work touches the same files.
4. [07], [08], [09], [10]: the multi-league spine. [12] right after [07].
5. [14], [16] then [15]: quick user-visible win.
6. [18] spike (maintainer approves verdict), [17], [21], then [19], [20].
7. M4 items in order of the maintainer's appetite; [23] first since others use it.
8. [33] runs before every release; [32] and [31] last.

## 7. Working with AI agents (Antigravity, Qwen, Claude)

- Read `AGENTS.md` first; it is the contract.
- One issue = one branch = one pull request. Spikes produce docs, not app code.
- Good first tasks for weaker models are labelled `good-first-agent-task`. Anything touching save writes, bit offsets or legal questions should be done by a stronger model or by the maintainer, and always reviewed.
- The agent must stop and ask when: an offset/field is unknown, a source's terms are unclear, a task would touch the Main slot, or a change needs EA data to be committed.

## 8. Open decisions for the maintainer

- [21] ratings policy for players the sync adds.
- [18] verdict on the AHL data source and whether it may ship in the repo.
- Open vs closed source and donation/monetisation (discussed separately; affects [05] and [32]).

## 9. Out of scope (for now)

Rewriting the UI in React/Flutter; changes to the emulator; team-select portraits (diagnostics exist in the emulator fork, maintainer chose to stop); online features.
