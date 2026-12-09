# Roadmap: NHL 27 Roster Tool

Status: written 2026-12-02. What we build next and in what order. One item = one branch (`issue-<id>-<slug>`) = one pull request.

## 1. Where we are

The tool is a local Python web GUI (`run_gui.bat`) that edits NHL 27 custom-roster saves (PS5 saves, played on PC through
the Faceoff launcher, in `<Faceoff>\_SaveData\PPSA34063\RosterCustomN`) through the `nhlsave` library.

Done and checked in game:
- NHL 27 saves open and save.
- X-Factors with levels (Specialist / All-Star / Elite) in the player editor (`docs/xfactors-nhl27.md`).

Built, still to check in game:
- Copy a roster into another existing slot (keeps the target's own `sce_sys`, `docs/ps5-save-slots.md`).
- Real-roster check and send-downs to the farm team.
- Daily Faceoff lines for picked teams only, and from the lines window.
- Readable lines report, Repair line spots, Give a roster spot.

## 2. Known gaps

- CSV import and bulk edit of X-Factors (NHL 27 abilities carry a level).
- `sce_sys/param.bin` is read but never written: a slot's title cannot be changed, and a slot the game has not created
  yet cannot be written.
- The 7 tables NHL 27 added (59 instead of 52) are not decoded.
- Line rewrites are refused for teams whose line spots are mixed up in the roster until Repair line spots has run.
- Roster rows with `toWX` 0: EA's roster has one in use (Granlund's Anaheim row) and about 310 spare ones in team
  block 0 that are never dressed. The editor counts the one by a rule (rostermod.DB.zero_rows), not by knowing what the
  game reads; what `toWX` means is still open.
- Portraits: Faceoff has no portrait override, so custom pictures do not show in game.
- Records past a table's record count:
  - **Players (ubPc): answered (issue 21).** On a test slot, 4355 records sit past the count. 4109 of them have no
    name, and the rest are broken fragments (a control character before the first name, an empty last name). None is
    on an NHL team, every player the tool creates lands below the count, and the save's table CRC covers only counted
    records. The editor now treats only counted records as players.
  - **Roster rows (eGlu): still unknown** whether the game reads rows past the count (ask before changing row counts).

## 3. Principles

- **Safety first.** Every write makes a backup. Experiments only in the test slot (`RosterCustom1`) or on copies. The
  Main slot (`RosterCustom0`) is never used in tests and asks twice in the editor.
- **No EA data in the repo or in anything shared.** Descriptions are written in our own words. See `DATA_POLICY.md`.
- **No big rewrites.** Keep the plain web UI (no framework, no build step).
- **Find tables and fields by tag, never by position.** Unknown offsets or layouts get a research note before any code.
- **Verify in game.** A change is done when it passes the checklist in `docs/verification.md`.
- **Legal check for every data source** before a fetcher ships.

## 4. Next

1. Merge the open branches after review (`issue-04` to `issue-09`).
2. CSV import and bulk edit of X-Factors with levels.
3. Decode the new NHL 27 tables that matter for rosters (spike first, written result before code).
4. Fresh screenshots for the README from a synthetic roster.

## 5. Open decisions for the maintainer

- Data sources whose terms are unclear (`docs/sync-sources.md`): the maintainer approves each verdict.
- Open vs closed source and donations.

## 6. Out of scope (for now)

Rewriting the UI in a framework; changes to the Faceoff launcher; online features.
