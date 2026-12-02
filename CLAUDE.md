# NHL 27 Roster Tool: instructions for Claude Code

Read AGENTS.md first (hard rules), then ROADMAP.md, then the issue I assign.
AGENTS.md is the contract; follow it exactly.

## Project
Local Python web GUI (run_gui.bat) that edits NHL 27 custom-roster saves through tool/nhlsave.py.
Its code started from the NHL 24 editor (a separate tool and repo); some docs and UI texts still say NHL 24.
Repo: C:\Dev\nhl27-roster-tool  (GitHub: hilals/nhl27-roster-tool, private, remote `origin`)
Game: D:\Games\PS5\NHL 27, played through the Faceoff launcher (do not touch).
Saves: D:\Games\PS5\NHL 27\Faceoff-v0.40.0\_SaveData\PPSA34063\RosterCustomN
Slots: RC0 = Main (never use for tests), RC1 = Test.

## Rules that matter most
- Never write to the Main slot (RC0) in tests or experiments.
- Never commit EA data: saves, decoded .db files, .dds portraits, rating tables, scraped datasets.
  Run `python scripts/check_data_hygiene.py` before every commit.
- Back up before any save write; use the existing backup helper in tool/gui/model.py.
- Do not change the path/writable logic in tool/gui/model.py unless the issue says so.
- No new heavy dependencies; the frontend stays plain HTML/CSS/JS.
- Do not guess bit offsets, field tags or table layouts. If unknown, stop and ask me.
- Find tables and fields by tag, never by position (the table order changes between saves).
- One issue = one branch (issue-<id>-<slug>) = one PR. Show me a short plan first.
- Do not push; I review the branch first.
- Commit messages: no Claude/session attribution lines, no Co-Authored-By.

## Commands
- Start GUI:   run_gui.bat   (http://127.0.0.1:8765/)
- Hygiene:     python scripts/check_data_hygiene.py
- Tests:       python -m pytest
- Real-save tests: set NHL27_TEST_SAVE to the RC1 folder (the fixture works on a copy and refuses RC0)
- Lint:        ruff check --select F821,E9 tool scripts tests

## Testing habits
- After any change that touches the GUI or the save, run the GUI and click the feature on the test slot (RC1).
- Investigate saves on copies in a scratch folder, never in _SaveData.

## Status
History starts fresh on top of the GitHub LICENSE commit (no NHL 24 history; the NHL 24 tool is a separate repo).
Done and checked in game: NHL 27 saves open and save; X-Factors with levels (Specialist / All-Star / Elite).
Next: remove NHL 24 leftovers (issues/, ROADMAP/GUI_PLAN/FINDINGS, one-off NHL 24 scripts, "NHL 24" in the UI,
README and packaging). Known gaps: CSV import and bulk edit of X-Factors, sce_sys/param.bin, the 7 new tables,
line rewrites refused for ANA/OTT/UTA, portraits (Faceoff has no portrait override).
