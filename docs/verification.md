# In-game verification checklist

Every release that can change a saved roster (a save write) must be checked in
NHL 27 (through the Faceoff launcher) before it is trusted. Run this checklist on a
**test slot — RC1 (`RosterCustom1`), never the Main slot (RC0)** — and record the result
in the [results log](#results-log) below. If an item fails, file a bug with the
slot, the tool commit and the game build and what you saw, and keep the item
open in the log until a later run proves it fixed.

Line behaviour and round-trip numbers referenced below come from
[lines-readability.md](lines-readability.md) (issue #51). The known open items
are listed in [ROADMAP.md](../ROADMAP.md).

## How to run

1. Pick a test slot (RC5 or RC6) and make sure it is disposable: **back it up
   first** (the tool backs up automatically before every save; the emulator
   also writes to the save when you play).
2. Apply the release's changes to that slot with the tool (`run_gui.bat`) and
   **Save**.
3. Load the same slot in NHL 27 and walk the checklist top to
   bottom.
4. Record each item's result in the results log: note the tool commit
   (`git rev-parse --short HEAD`) and the game build/version.

> In-game checks are manual — an automated agent cannot run the emulator. The
> log is filled in by the maintainer; an item left blank is not yet verified,
> not a pass.

## Checklist

### 1. Roster loads
- [ ] The slot loads in the emulator with **no crash and no corrupt-save
      warning**.
- [ ] All 32 NHL clubs (plus any other league you edited) are present and the
      roster counts look right on the team/roster screen.

### 2. New player appears with portrait placeholder
- [ ] A player **created with the tool** (no portrait uploaded) appears in his
      team's roster in game.
- [ ] He shows the **default/placeholder portrait** — not a blank/broken texture
      and not another player's face.
- [ ] His name, number and position read correctly.

### 3. Lines show after edit (NHL, AHL, one other league)
- [ ] **NHL** — edit one club's lines, save, load in game: the edited lines are
      shown in the lineup screen and the rest of the roster is untouched.
- [ ] **AHL** — the same check on one AHL club.
- [ ] **One other league** — the same check on a club from a third league you
      edited (e.g. ECHL or a European league).
- [ ] Teams whose lines you did **not** edit still show their original lines.
      A cross-held or re-dealt line here is a regression — see
      [lines-readability.md](lines-readability.md).

### 4. Moves persist after a game
- [ ] Trade / move a player from team A to team B and save.
- [ ] Play a game (the game re-simulates and re-saves).
- [ ] After the game the player is still on team B in game, his old team shows
      him gone, and **both** clubs' lines re-formed sensibly.

### 5. X-Factor edit takes effect
- [ ] Change a player's X-Factor via the tool (add, remove or replace a zone
      ability) and save.
- [ ] Load in game: the player shows the new X-Factor tag on the roster /
      compare screen.
- [ ] In a game the ability behaves as described (e.g. a gold "Wheels" skater is
      faster on a breakaway).

## Known open items

Real discrepancies already observed in game. Keep each one open in the results
log until a run proves it fixed — do not close one on a tool-only change.

| Item | What it is | Expected in game | Status |
|------|-----------|------------------|--------|
| Mitchell / Melanson affiliation | Parked on the NHL club's AHL affiliate by `roster_review`, but **NO ROOM** (no free row on the affiliate), so the affiliation is still wrong | On the affiliate, not the NHL club | OPEN |
| Texas AHL lines | `ahl_lines` skips Texas (one goalie row = too few goalies), so its lines were never set | Texas shows a valid 12F/6D/2G set | OPEN |
| Joe Fleming position | Shows RD in the game, real position RW | Matches the real position (RW) | OPEN |

## Per-league line writing (from #51)

The #51 spike measured which leagues' lines read and round-trip. Before enabling
line editing for a league beyond the NHL, run the #51 in-game checklist
(`docs/lines-readability.md`, "In-game verification checklist") for that
league's teams: write the readable lines, load in game, and confirm the written
lines show while the cross-held and scratch-slot teams are left untouched. The
no-op leagues (czech, swedish_2nd, top_prospects) round-trip byte-identically
and are the lowest risk to enable first.

## Results log

One row per release run. `P` = pass, `F` = fail (file a bug), `n-a` = not
applicable this run, blank = not yet checked.

| Date | Tool commit | Game build | Slot | Roster loads | New player + portrait | Lines (NHL/AHL/other) | Moves persist | X-Factor | Notes |
|------|-------------|------------|------|:------------:|:---------------------:|:---------------------:|:-------------:|:--------:|-------|
| _run 1_ | _`<short>`_ | _`<ver>`_ | RC5/6 | | | | | | |
| 2026-12-23 | `4907842` | | RC2 | P | n-a | n-a | n-a | n-a | Shot bias: McDavid 6 -> 9 in the editor, the game shows 9 |
| 2026-12-23 | `14d9f80` | | RC1 | P | n-a | P | P | n-a | Moves that take the roster spot along: Beck Laval -> MTL, Tavares TOR -> BOS, Matheson MTL -> Laval, Pastujov Laval -> Toronto (AHL); rosters and lines right in game. Slot restored afterwards |

<!-- Add a row per run. Keep the known open items above open until a run clears
     them. Never run this checklist against RC4 (Main). -->
