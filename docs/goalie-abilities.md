# Goalie X-Factor codes 207/208/212/213 — decode spike

Plan item 16, GitHub issue #16 ("Spike: decode goalie X-Factor codes (207/208/212/213) and verify
the rest"). Measured **2026-11-07** from **read-only copies of test slots RC3, RC5 and RC6**
(`C:\Dev\nhl24-agent-runs\issue-16\saves\`) plus a string scan of the installed game binary
(`D:\Games\NHL 24\game\eboot.bin`). The save copies were made with `robocopy`; no slot was opened
for write and the Main slot (RC4) was never touched. Player names and X-Factor codes only — no
ratings or EA dumps (DATA_POLICY.md). The four unknown *names* (Butterfly Effect, No-Timer, Extra
Padding, Adventurer) are already present in the repo (`data/xfactors.json` placeholders,
`tool/eaattr.py` comment), so citing them is fine; no EA text was added here.

## TL;DR

- The **set** of four undecoded names is confirmed (already in the repo): codes
  **207 / 208 / 212 / 213** are, in *some* order, **Butterfly Effect, No-Timer, Extra Padding,
  Adventurer**.
- The **14 known** goalie codes (200, 201, 202, 206, 209, 211, 216, 217, 218, 219, 220, 222, 223,
  224) are **consistent** across the save data and the installed game binary — no contradiction
  found.
- The **code→name order** for the four unknowns **cannot be pinned down offline**. No offline
  artifact in the repo or on this machine carries a code→name mapping, and the EA NHL 27 data file
  contains **none** of the four names. Resolving the order requires a one-minute **in-game card read
  on a test slot** (recipe below) or extraction of the packed X-Factor table (open question OQ-1).

## How goalie X-Factors are stored

Goalies live in table `mHuy` keyed by `wBIz` (the same DB wrapper the tool uses). X-Factor codes are
stored in the same slot layout as skaters:

- **Gold** ability: single column `JGFa` (one code, or 0).
- **Silver** abilities: five columns `RRDb, ndGk, uSTl, sWCm, tPzs`. The in-game card shows **all
  five** (corrected 2026-12-01). An earlier note said `tPzs` was hidden ("Dobes test"); that is wrong.
  The cards checked on 2026-12-01 each list the `tPzs` ability: Fuhr 201 Dialed In, Swayman 202 Post
  To Post, Shesterkin 200 Last Stand, Brodeur 209 Tip Jar. No record of the original Dobes test
  survives in the repo (the only trace is a code comment from the first commit), so it could not be
  re-examined. The tool now reads, shows and writes all five goalie silver slots.

Goalie codes run **200–224** and are distinct from the skater code list (`tool/eaattr.py`
`GK_CODES` / `XF_CODES`). Team of a goalie = `dXSB` (index+1); the player-class band (current NHL
1–32 vs classic/legends 271–304 vs other leagues) is the issue #6 map (`docs/leagues.md`).

The known table (`GK_CODES`, previously read from in-game goalie cards) covers 14 of the 18 codes;
the four gaps are 207, 208, 212, 213.

## Evidence A — who holds each unknown code (base roster, RC3)

Aggregated from `gk_xf_codes.json` (full code→player map for all goalies in RC3/RC5/RC6). The three
slots are **identical** for these codes (RC5/RC6 add only the EA-apply and prospect deltas noted in
the repo status log). Tier = which slot holds the code (GOLD = `JGFa`, SILn = nth silver column).
Class: **NHL** = current (dXSB 1–32), **LEG** = classic/legend (dXSB 271–304), **W** = women's/dev.

| code | holders (name — tier — class) | notes |
|---|---|---|
| **207** | Bill Ranford — SIL4 — LEG; Grant Fuhr — SIL2 — LEG; Jacques Plante — SIL4 — LEG; Patrick Roy — SIL2 — LEG | **4 goalies, all classic/legend** |
| **208** | Igor Shesterkin — SIL2 — NHL; Jeremy Swayman — SIL2 — NHL; Juuse Saros — SIL1 — NHL; Mike Richter — SIL2 — LEG | **3 current + 1 legend** |
| **212** | Martin Brodeur — GOLD — LEG; Eddie Giacomin — SIL5 — LEG; Ron Hextall — SIL5 — LEG; Jacques Plante — SIL1 — LEG | **4 goalies, all classic/legend** |
| **213** | Igor Shesterkin — GOLD — NHL; Jake Oettinger — SIL2 — NHL; Sergei Bobrovsky — SIL4 — NHL; Roberto Luongo — SIL1 — LEG; Frederik Andersen — SIL5 — NHL; Ryan Miller — GOLD — LEG; Glenn Hall — GOLD — LEG; Patrick Roy — GOLD — LEG; Ed Belfour — SIL2 — LEG; Jean-Sebastien Giguere — SIL5 — LEG; Nicole Hensley — SIL5 — W | **widest spread: 11 goalies, current + legend + W** |

Structural observations (useful but **not** a decoder — they don't isolate a name per code):

- **207 and 212 appear only on classic/legend goalies** in the base roster.
- **208 and 213 appear on both current and classic goalies.**
- **213 is by far the most common** of the four (11 holders, incl. three gold: Shesterkin, Miller,
  Hall) — consistent with it being a "common" high-tier ability.

None of this maps a code to a specific name; the four names remain interchangeable across the four
codes from the save data alone.

## Evidence B — the 14 known codes (cross-check)

The known `GK_CODES` names were originally read from in-game goalie cards. Two independent
consistency checks, both clean:

1. **Save vs EA-apply:** for goalies whose X-Factors survived the EA NHL 27 apply, the surviving
   codes match the EA file's names (e.g. Dialed In, Post To Post, Sponge, Show Stopper). No known
   code showed a name the EA file contradicts.
2. **Game binary:** `eboot.bin` carries internal gameplay-variable names for the known abilities
   (see Evidence C), each matching the in-game name — e.g. `gGoaliePostToPost*` (Post To Post),
   `...Sponge...` (Sponge), `gGoalieShowStopper*` (Show Stopper), `gGoalieInstincts*` (Instincts),
   `gXFactorStaminaBoostSkatersEnergizer*` (Energizer).

No contradiction found; the 14 are taken as correct.

## Evidence C — installed game binary (`eboot.bin`)

A printable-ASCII string scan of `eboot.bin` (187 MB) confirms the X-Factor system is **data-driven**:
the engine references the tables `XFactorAbilitiesCsv`, `XFactorAbilityCategoriesCsv`,
`XFactorBoostsCsv`, `XFactorTopFiftyCsv` and `XFactorsPlayersInfo` (with `mGameplay` / `LeaguePlayer`
/ `Player` / `RosterLocalStorage`). So the authoritative code→name mapping lives in a **data table
(loaded from local storage / packed assets)**, not hardcoded in the executable.

Internal (name→mechanic) references found in the binary, with what each does in-game:

| in-game name | internal references (abridged) | mechanic |
|---|---|---|
| **Butterfly Effect** | `Butterfly Effect - Enabled for AI goalies choosing butterfly saves`; `... - Max current puck height`; `... - Superstar/Zone - precision/readiness multiplier` | biases AI toward butterfly saves; precision/readiness multipliers |
| **No-Timer** | one occurrence: `%s State: %s Prev: %s %s NoTimer` | a state string — **weak/unconfirmed** as an X-Factor ref (see OQ-2) |
| **Sponge** | `gGoalieCapabilityControlledSaveReachFeetToChanceFactorSponge...`; `...LateralSpeed...Sponge...`; `gCapturePuckNetDist...LungeSponge` | controlled-save reach, lateral speed, puck capture |
| **Instincts** | `gGoalieInstinctsSuperstar/Zone Precision/Readiness Multiplier` | precision & readiness multipliers |
| **Show Stopper** | `gGoalieShowStopperSuperstar/Zone Precision/Readiness Multiplier` | precision & readiness multipliers |
| **Post To Post** | `gGoaliePostToPost*` (time-scale, hug left/right, VH offsets) | post-hug / vertical-hold positioning |
| **Energizer** | `gXFactorStaminaBoostSkatersEnergizerSuperstar/Zone` | stamina boost (appears on the skater side too) |

**Not found in `eboot.bin` (0 hits):** "Extra Padding" / "ExtraPadding" and "Adventurer" /
"Adventur" / "Adventure". The absence is expected if those two abilities are pure attribute/flavor
X-Factors with no special-case gameplay code — the binary only names abilities that have dedicated
gameplay handling. It does **not** prove they don't exist.

The `.toc` bundles under `game\Data\Gen4b\` (`globalsfull.toc`, `globals.toc`, `ui.toc`, …) contain
**no readable X-Factor table**; the table sits in the packed `.cas` assets. Decoding those is a
separate, deeper reverse-engineering effort (out of scope for this spike) — see OQ-1.

## Why the order is undecidable offline

Three offline sources were exhausted, none carries code→name:

1. **Save data (RC3/5/6):** gives code→*player*, not code→*name*. (Evidence A.)
2. **EA NHL 27 data file** (`data/ea.txt`, `D:\Games\NHL 24\ea_nhl27_full.txt`): uses NHL 27 ability
   names and covers only current top players; **none of the four names** (Butterfly Effect, No-Timer,
   Extra Padding, Adventurer) appears anywhere in it, and its goalie rows only ever carry the already-
   known codes. It can rename or drop abilities but cannot name these four.
3. **Game binary:** carries name→mechanic, not code→name; the code→name table is in packed assets.

The four names exist in the repo **only as placeholders** (`data/xfactors.json`, `tool/eaattr.py`
comment) — they were established as a *set* earlier, not ordered. There is no offline evidence to
order them.

## RESOLVED (2026-11-29): in-game reads

Read from three cards on a test slot (screenshots kept outside the repo):

| code | name | how it was established |
|---|---|---|
| **208** | **No-Timer** | Swayman's four silver abilities are Post To Post, Light Work, Tip Jar, Show Stopper and one other, which the card shows as No-Timer; Shesterkin's silver row also lists No-Timer, and both hold 208. |
| **213** | **Butterfly Effect** | Shesterkin's gold (zone) ability. |
| **212** | **Adventurer** | Brodeur's gold (zone) ability. |
| **207** | **Extra Padding** | Grant Fuhr's card (read 2026-12-01): his silver list shows X-Ray, Light Work, Dialed In and Extra Padding; the save has 218, 206, 201 and 207, so 207 is Extra Padding. Matches the elimination from the first three reads. |

All four are now read from cards. OQ-4 answered: Butterfly Effect and Adventurer are shown as zone
(gold) abilities, No-Timer and Extra Padding as superstar (silver) abilities. `tool/eaattr.py` `GK_CODES`
and `data/xfactors.json` carry the names; the `GK_UNNAMED` placeholders are removed.

The sections below are the original pre-read analysis and are kept for the record.

## Per-code verdict

| code | verdict |
|---|---|
| **207** | **Undecidable offline.** Is one of {Butterfly Effect, No-Timer, Extra Padding, Adventurer}. Base roster: legend-only (Ranford, Fuhr, Plante, Roy). Needs in-game read. |
| **208** | **Undecidable offline.** Is one of the same four. Base roster: Shesterkin/Saros/Swayman (silver, current) + Richter (legend). Needs in-game read. |
| **212** | **Undecidable offline.** Is one of the same four. Base roster: legend-only (Brodeur gold, Giacomin, Hextall, Plante). Needs in-game read. |
| **213** | **Undecidable offline.** Is one of the same four. Base roster: widest spread (Shesterkin gold, Oettinger, Bobrovsky, Luongo, Andersen, Miller/Hall/Roy gold, Belfour, Giguere, Hensley). Needs in-game read. |

Once four in-game reads are done, the remaining permutation is forced: read any three of the four
codes and the fourth falls out by elimination.

## In-game verification recipe (for the maintainer, test slot RC5/RC6)

**Option A — deterministic single-code read (preferred).** On a copy of RC5 or RC6 (never RC4):

1. Pick a test goalie. For each `C` in {207, 208, 212, 213}, in turn:
   1. Set that goalie's **gold** X-Factor (`JGFa`) = `C`, and **clear all five silver columns** to 0
      (GUI X-Factor editor). The card will then show exactly **one** ability.
   2. Save (the GUI backs up first).
   3. Launch the emulated NHL 24, load that roster, open the goalie's player card.
   4. Read the single X-Factor name shown. Record `C → name`.
   5. Reset the goalie and repeat for the next code.
2. After four reads you have the full code→name table; the fifth (if you only did three) is forced.

Using the **gold** slot (rather than a silver column) keeps the one ability prominent and avoids the
card's silver list (the note about only four silver slots shown was wrong, see above).

**Option B — read existing cards, no edits (quick wins).** Some base-roster goalies already hold a
single unknown code cleanly:

- **213 →** open **Ryan Miller** (gold = 213, all silver = 0): the card shows exactly one ability —
  that is the name of 213.
- **212 →** open **Martin Brodeur** (gold = 212; his silver slots are all *known* codes), read the
  **gold** ability name = name of 212.
- **208 / 207** have no clean single-code card; use Option A, or read the specific silver slot on
  e.g. Mike Richter / Jeremy Swayman (208, silver-2) and Grant Fuhr / Patrick Roy (207, silver-2).

After the reads: fill the four `data/xfactors.json` placeholder entries with the resolved
`code → name` (this is the issue #14 data update, a follow-up to this spike — this doc is
docs-only and changes no data/app files).

## Open questions for the maintainer

- **OQ-1 (can it be done offline?):** can the code→name table be pulled from the packed X-Factor
  assets instead of an in-game read — i.e. locate and decode `XFactorAbilitiesCsv` / the
  `XFactorsPlayersInfo` local-storage table inside the `Data/Gen4b` `.cas` bundles? If so, which
  bundle/file, and is the `.cas` container format already understood anywhere in the tooling? This
  would make the decode reproducible without launching the game.
  **Answer (2026-11-28): not with what the repo or this PC has; stopped at the container.** A
  read-only scan of every file under `game/Data` (36 `.cas` data files, 9 `.toc` index files,
  `initfs_Gen4b`, `chunkmanifest`; 33 GB, 138 s) for the four names (ASCII and UTF-16, with and
  without spaces) and for `XFactorAbilit*` / `XFactorsPlayersInfo` / `XFactorBoosts` /
  `XFactorTopFifty` found **zero hits** in any file, so the assets are compressed and/or
  obfuscated, not plain text. The `.toc` files start with `00 D1 CE 01`, the header of the
  engine's signed/obfuscated index format. Reading the table would mean decoding that index and
  decompressing the `.cas` payloads, and nothing in this repo, the emulator source or this PC
  does either (no decompression library or container tooling found). That is a separate
  reverse-engineering project, and it would need key or library material taken from the game
  binary, so it was **not attempted** (AGENTS.md section 5: unknown layout, stop and ask). The
  in-game recipe above remains the way to finish #16; three card reads suffice.
- **OQ-2:** is the single `NoTimer` string in `eboot.bin` (`%s State: %s Prev: %s %s NoTimer`) a
  reference to the **No-Timer** X-Factor, or an unrelated state-machine state name? If it is the
  X-Factor, that is a (weak) hint that "No-Timer" exists with a timer-state mechanic; it still does
  not say which of 207/208/212/213 it is.
- **OQ-3:** do **Extra Padding** and **Adventurer** have any gameplay effect at all (their absence
  from the binary suggests they may be attribute/flavor-only X-Factors)? Worth a one-line note in the
  resolved `xfactors.json` entries.
- **OQ-4:** are 207/208/212/213 confirmed to be *goalie-only* codes (vs shared with the skater
  range)? The save evidence shows them only in goalie (`mHuy`) slots; the in-game read should confirm
  the card labels them as goalie X-Factors.

## Artifacts (outside the repo — never committed)

- `C:\Dev\nhl24-agent-runs\issue-16\evidence\gk_xf_codes.json` — full code→player map for all
  goalies in RC3/RC5/RC6 (the raw basis for Evidence A).
- `C:\Dev\nhl24-agent-runs\issue-16\scan_gk_xf.py` — read-only goalie X-Factor scanner.
- `C:\Dev\nhl24-agent-runs\issue-16\scan_tokens.py`, `context_tokens.py`,
  `extract_xfactor_strings.py`, `scan_binary_strings.py` — binary string scanners (Evidence C).
- `C:\Dev\nhl24-agent-runs\issue-16\saves\RosterCustom{3,5,6}\` — the read-only slot copies.

No app code, no `data/` file, and no EA data were modified; this is docs-only.
