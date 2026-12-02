# AGENTS.md: rules for AI coding agents (Antigravity, Qwen, Claude, Codex...)

You are helping build a **local NHL 27 roster editor** (PS5 saves, played on PC through the Faceoff launcher). Its code started from the NHL 24 editor, which is a separate tool and repo; some names and docs still say NHL 24. Read this file, then `ROADMAP.md`, then your assigned issue. Follow the steps in order.

## 0. Hard rules (never break these)

1. **Never touch the user's Main roster slot (RC0 = `RosterCustom0`)** in tests or experiments. Use the test slot RC1 (`RosterCustom1`) only, or temp copies.
2. **Never commit EA data**: no save files, no `.dds` portraits, no player ratings/names dumped from the game, no scraped datasets without an explicit OK in the issue. Check `DATA_POLICY.md` (05).
3. **Never write to the save without a backup first.** All write paths must go through the existing backup helper in `tool/gui/model.py`.
4. **Do not change the path/writable logic** (`model.configure`, `LEGACY_WRITABLE/PROTECTED`) unless the issue says so.
5. **Do not modify the emulator or its launcher** (Faceoff, `D:\Games\PS5\NHL 27\Faceoff-v0.40.0`) in this repo's issues.
6. **No new heavy dependencies.** Python stdlib plus what `run_gui.bat` already installs (`lz4`, `xxhash`). Frontend: plain HTML/CSS/ES modules. No npm, no CDN, no framework.
7. **No network calls in tests.** Use recorded fixtures.
8. **Do not guess bit offsets, field tags or table layouts.** If unknown, stop and say what you need (see section 5).
9. Do not rewrite git history, force-push, or delete branches that are not yours.
10. **Find tables and fields by tag, never by position.** NHL 27 stores the table directory in a different order from
    save to save, the table count comes from the save header (`edb.table_count`), and records changed size between
    NHL 24 and NHL 27. Player names come from the `HdeP` / `QbMR` field entries (`rostermod.name_layout`).

## 1. Project map

```
run_gui.bat                 start the GUI (installs lz4, xxhash)
tool/gui/server.py          HTTP API (routes, LOCK)
tool/gui/model.py           save access, paths/config, teams(), team(), detail(), summaries
tool/gui/ops.py             edit operations: players, portraits, transfers, lines, DFO sync, export_package
tool/gui/index.html         the whole UI (being split, see issue 04)
tool/lineup.py              Team class: roster rows, dressed flags, line slots; accepts team0 index
tool/slotmap.py             decoded line slots incl. power play / penalty kill
tool/sync.py                NHL tri <-> team index (TRI_TEAM0, TEAM_NAME), Sync.tname
tool/sources/               sync source plugins (issue 17): base.py (contract), dailyfaceoff.py (DFO, moved from tool/dfosync.py), ahl.py (static file)
tool/dfo_match.py, dfo_*.py name matching shared by all sources + DFO apply script
tool/ahl_*.py               AHL apply script + AhlMatcher (DOB tie-break used by the ahl source)
tool/nhlapi.py              NHL public API client
data/                       data files (audit in issue 05)
GUI_PLAN.md, GUI_README.md  design notes and user manual
```

NHL 27 differences (found 2026-12): 59 tables instead of 52. The NHL 24 X-Factor columns (`JGFa` + the silver slots) are gone and the new ones are not decoded, so X-Factor reads return nothing and edits are refused (`Model.has_xf`). PS5 saves have `sce_sys/param.bin` (not decoded) instead of `param.sfo`, so a save can only be written back to its own slot. Saves live in `<Faceoff>\_SaveData\PPSA34063\RosterCustomN`.

Key save concepts: players are `ubPc` rows (`wBIz` game id, `dXSB` team number = index+1, `dbBW` owner NHL club); roster rows are `eGlu`; team names in `kOtt`; field access via `DB.get/put`. Team numbers: 0 free agent, NHL 1-32, AHL 37-68, ECHL 69-96, then CHL/European/national ranges (verify in `docs/leagues.md` once issue 06 is done).

## 2. How to work an issue

1. Read the issue fully, including **Acceptance criteria** and **Out of scope**. Read every issue it depends on.
2. Create a branch `issue-<plan id>-<short-slug>` from `main`.
3. Write a short plan (5-10 lines) in the first commit message body or the PR draft **before coding**.
4. Make small commits (one logical change each). Keep the diff minimal; no drive-by reformatting.
5. Add or update tests (`python -m pytest` once issue 01 lands). Bug fixes need a regression test.
6. Run the app and exercise the feature (`run_gui.bat`, use a test slot). Include what you clicked and the result in the PR.
7. Update docs: `GUI_README.md` for user-visible changes, `GUI_PLAN.md` status log for decisions.
8. Open a PR titled `[<plan id>] <issue title>`; description uses the template in section 4.

## 3. Code style

- Python 3.11+, type hints where cheap, f-strings, no global state besides what already exists (`LOCK` in server).
- Keep functions short; one responsibility. New code goes in the module named in the issue.
- UI: no inline event handlers in new code, use `addEventListener`; keep text in one place for later translation; every interactive element reachable by keyboard.
- Error messages are for humans: say what happened and what to do.
- Comments explain *why*, especially anything about game quirks. Link the issue number.
- **Adaptive Thinking / Efficiency:** Scale thinking depth to task complexity. On routine operations (moving/renaming files, reading directories, simple git queries), keep thinking minimal (<100 tokens) and invoke tools immediately. Reserve deep deliberation for architecture, refactoring, and debugging.

## 4. Pull request template

```
## What
<one paragraph>

## Issue
Closes #<number>  (plan item <id>)

## How I tested
- [ ] pytest passes
- [ ] ran the GUI, steps: ...
- [ ] verified in game (if save writes changed): ran the checklist in
      `docs/verification.md` on the test slot (RC1, never RC0); slot used,
      result per item, and open failures filed as bugs

## Risk
<what could corrupt a save or regress NHL behaviour>

## Data check
- [ ] no EA data or portraits committed
```

## 5. When to stop and ask

Stop, write down the question in the issue/PR, and do not continue guessing, if:
- a field, offset or table is unknown or the data does not match what the issue says;
- the work would need committing game data or third-party scraped data;
- a data source's terms of use are unclear or forbid the use;
- the change would modify the Main slot or the path/writable rules;
- tests fail in code you did not touch;
- the task is bigger than the issue describes (propose splitting it).

## 6. Task difficulty guide

- `good-first-agent-task`: self-contained, no save writes. Suitable for smaller models.
- Anything touching bit-packed fields, line slots, moves between teams, or sync apply: needs careful review; use the strongest model available and require a game check.
- `spike` and `decision` issues produce documents; do **not** change app code in them.

## 7. Commit and PR hygiene

- Commit messages: imperative, <= 72 char subject, body explains why. Reference `plan item <id>`.
- Do not add tool-generated trailers or session links unless the maintainer asked for them.
- Never commit `.bak*` files, `RosterBackups`, or anything under `user/`.
