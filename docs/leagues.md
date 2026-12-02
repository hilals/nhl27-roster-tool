# League / team-number map (verified from a save)

Plan item 06, GitHub issue #6. Measured 2026-11-05 from **read-only copies of test slots RC5 and RC6**
(`scripts/dump_leagues.py`, which refuses RosterCustom4 and never calls `save()`).
Team names and aggregate counts only — no player names or ratings (DATA_POLICY.md).

**RC5 vs RC6:** the league/team structure is **identical** in both slots — same 577 `kOtt` records,
same names, same roster-row counts, same player/owner counts per team (a full diff of both dumps
found zero differences). The only difference: the order of the 52-table directory in the DB file
differs between the two saves; per-tag content is identical. RC5 is used as the reference below.

## How the numbers are produced

- Team numbers: `dXSB` on `ubPc` (players) = team index + 1. `dXSB` on `eGlu` (roster rows) = team index,
  and `toWX > 0` marks a real row (same rule as `lineup.Team.rows`). `dXSB` is 10 bits (max 1023);
  this save has 577 `kOtt` records, so team numbers run 0–577.
- Owner club: `ubPc.dbBW` is 6 bits (max value 63) and holds the owning NHL club's team number
  (0 = free agent); it can only represent teams 1–63, so the owner column is meaningless above that.
  Used the same way in `rostermod.swap_players` / `sync.apply` (owner = parent NHL club).
- Names: first printable (latin1, ≥3 char) run in the `kOtt` record — the same extraction as
  `sync.Sync.__init__`. **Limitation:** the regex splits on every non-ASCII byte, so names with
  accented characters come out as fragments (e.g. dXSB 167 stores "Södertälje SK" and the first run
  is `dert`; the full record dump in the script output shows all fragments: `dert`, `lje`, `SSK`).
  Affected mostly in the Swedish/SHL/DEL/Czech bands. See "Full kOtt record dumps" in the script output.

Save totals: 13,300 players (`ubPc`), 19,030 roster rows (`eGlu`), 577 team records (`kOtt`),
4,881 free agents (`dXSB = 0`).

## Verified league table

All team counts / player stats / row counts are **measured in the save**; the ranges are the issue #6
baseline claims, each checked and marked VERIFIED (data matches), CONTRADICTED (data disagrees in a
specific, stated way) or UNCHECKABLE (no data in this save to check against).

| League (baseline label) | dXSB range | Status | Teams | Players/team min–avg–max | Roster rows | Notes |
|---|---|---|---|---|---|---|
| NHL | 1–32 | VERIFIED | 32 | 20 / 24.8 / 29 | present in all 32 (795) | all names match NHL clubs |
| AHL | 37–68 | VERIFIED | 32 | 23 / 26.8 / 31 | all 32 (859) | |
| ECHL | 69–96 | VERIFIED | 28 | 21 / 23.6 / 27 | all 28 (660) | |
| OHL | 99–116 | CONTRADICTED (range) | 18 | 24 / 25.1 / 27 | all 18 (450) | the true OHL block is **97–116**: dXSB 97 Barrie and 98 Erie are OHL clubs sitting *below* the stated range (both empty shells, 0 players, 0 rows) |
| QMJHL | 117–134 | VERIFIED | 18 | 23 / 24.9 / 27 | all 18 (449) | |
| WHL | 135–156 | VERIFIED | 22 | 22 / 25.5 / 32 | all 22 (561) | |
| Top Prospects | 157–158 | VERIFIED | 2 | 25 / 26.5 / 28 | both (53) | Red / White |
| Swedish 2nd tier | 163–172 | CONTRADICTED (range) | 10 | 24 / 26.7 / 30 | all 10 (267) | the true block is **159–172**: dXSB 159 AIK, 160 Almtuna, 161 Bjorkloven, 162 Djurg sit just below the stated range (159/160 have 22/21 rows but no players; 161/162 are shells) |
| SHL | 173–186 | VERIFIED | 14 | 25 / 27.5 / 31 | all 14 (385) | |
| Liiga | 187–201 | VERIFIED | 15 | 26 / 29.8 / 34 | all 15 (447) | |
| DEL | 202–215 | VERIFIED | 14 | 26 / 29.2 / 35 (13 active) | 13 of 14 (380) | dXSB 206 (Ingolstadt) is an empty shell |
| Czech | 216–229 | VERIFIED | 14 | 24 / 28.6 / 33 | all 14 (401) | |
| Swiss NL | 230–243 | VERIFIED | 14 | 26 / 30.2 / 36 | all 14 (423) | |
| "Austrian/other" (mixed) | 244–268 | CONTRADICTED (label) | 25 | 22 / 28.5 / 33 (23 active) | 23 of 25 (655) | not mostly Austrian: Austrian clubs (Black Wings, Vorarlberg, Graz, KAC, Salzburg, Vienna, VSV) mixed with Italian (Bolzano, Pustertal, Asiago), Hungarian (Fehervar), Swiss (Davos), French (Rouen), Norwegian (Stavanger), Slovak (HC Ko), N. Irish (Belfast), Czech (Pardubice), Swedish, Finnish (Kalpa); plus odd entries: 263 Canada (shell), 268 Anaheim (shell with an NHL name) |
| classic/legends/all-time | 271–304 | VERIFIED | 34 | 1 / 19.7 / 38 (29 active) | 32 of 34 (1081) | 27 current-club names + Hartford + Minnesota (2nd entry) + Quebec + All-Time East/West/All-Star/Grit; many teams have rows but 0–3 players (partially filled legacy rosters); the five current-club names absent from the 27: ANA, BOS, SEA, UTA, VGK (269–270 are Arizona/Boston shells just below the band) |
| national teams | 305–379 | VERIFIED (with mislabel) | 75 | 1 / 12.9 / 25 (53 active) | 73 of 75 (1847) | four stacked blocks of national teams (305–328, 329–354, 355–364, 365–378 — same countries repeated, probably different tournaments); **dXSB 379 is "Mascots East", not a national team** |
| misc 382 (CHEL) | 382 | CONTRADICTED (range) | 1 | 1 | 24 rows | the real block is **382–393**: 382 "World of CHEL Tier 1" (CHEL1, 1 player), 383–385 CHEL2–4, 386–393 Circuit 1 Team 1–8 |
| misc 394–396 (Circuit 1) | 394–396 | CONTRADICTED (range) | 3 | 7 / 12.3 / 16 | 41 rows | Circuit 1 continues as **397–405** (Team 12–20) and **406–425** (Circuit 2 Team 1–20; the stored list is scrambled: "Team 19" appears twice, at positions 414 and 424) |
| misc 501–502 | 501–502 | VERIFIED | 2 | 22 / 22.0 / 22 | **none** (0 rows) | "Circuit 9 Team 11/12": players exist but cannot take roster rows; also the kOtt record holds *two different names* ("Circuit 9 Team 11" and "Circuit 8 - Bruins") — recorded as seen, meaning unknown |
| misc 603+ | 603+ | UNCHECKABLE | 0 | — | — | this save has no team numbers ≥ 603 (`kOtt` ends at 577); the baseline claim cannot be confirmed or refuted from this save |

## Teams outside every baseline range (measured, with names)

The baseline "misc" list (382, 394–396, 501–502, 603+) does not cover most of the upper half of the
save. What is actually there:

| dXSB | Names (as extracted) | Players | Rows | Assessment |
|---|---|---|---|---|
| 33–36 | Atlantic, Central, Metropolitan, Pacific | 0 | 20 each | **NHL division names.** UNCONFIRMED what they are — no players, but each holds a full 20-row roster block; most plausibly a playoff division-bracket template. Not treated as a league |
| 97–98 | Barrie, Erie | 0 | 0 | OHL clubs (see OHL row above); empty shells |
| 159–162 | AIK, Almtuna, Bjorkloven, Djurg | 0 | 22 / 21 / 0 / 0 | Swedish 2nd-tier clubs (see above); shells |
| 269–270 | Arizona, Boston | 0 | 0 | shells carrying NHL-club names, sitting between the mixed European band and the classics |
| 277, 278 | Dallas, Detroit | 0 | 0 | classic-club shells inside the 271–304 band (rows: 0) |
| 263 | Canada | 0 | 0 | shell inside the mixed band |
| 316, 317 | Kazakstan, Latvia | 0 | 0 | national-team shells |
| 380–381 | Mascots West, Fridge Raiders | 0 | 0 | mascot/celebrity teams directly after the national block |
| 383–393, 397–425 | CHEL2–4, Circuit 1 Team 9–20, Circuit 2 Team 1–20 | 0 (mostly) | 0–25 | "World of CHEL" + Circuit 1/2 mode teams; only 394–396 were in the baseline list |
| 426–445 | Czech, Russia, Finland, Slovakia, USA, Canada, Sweden (repeated) | 0 | 0 | a second set of national-team shells |
| 446–465 | NHL club names (Anaheim … Vancouver) | 0 | 0 | NHL-club-name shells |
| 466–506 | Circuit 5/8/9 teams, Uprise Challengers, Team Uprising/Holiday/Yeti/Nutcracker/Snoop/Conklin, Cinco De Mayo, Cover Staal, Stevie Y, Forsberg, Sakic, Superheroes, Evil Cyborgs CPU, Tarasenko, Blues, Blackhawks, Cover All-Stars CPU, Team 20 Pro, Team 21 CPU, "ProAm NHL23 Patch 1" | 0 | 0 | 3-on-3 "Circuit" mode + celebrity/CPU teams |
| 507–524 | `$PACIFIC`, `$BURNABY` ×17 | 0 except **512 = 232 players** | 0 | `$`-prefixed names look like user-created private teams; dXSB 512 is an oversized 232-player team with no rows (RC5 is a test slot — this is user data, not EA data) |
| 525–531 | NHL HUT GWC, ACES, EASHL, Hockey Canada, HUT, EASHL Drop In, EAS | 0 | 0 | shells of varying kinds |
| 532–577 | (no readable name) | 0 | 0 | 46 nameless empty records — the tail of the `kOtt` table |

Named empty shells inside the verified bands (players = 0 and rows = 0): 206 (DEL, Ingolstadt),
249 (Innsbruck), 263 (Canada), 277/278 (Dallas, Detroit), 316/317 (Kazakstan, Latvia).
Teams with rows but no players: 33–36 (divisions), 159/160 (AIK/Almtuna), 271–276 + several classic
teams (partially filled), 318–323 (Norway, Poland, Russia, Slovakia, Sweden, Switzerland).

## Table-list findings (52 tables)

Full list: tag, record count, record size, field count (the complete field tags are in the script
output; only candidates are expanded here). Tables carrying a `dXSB` field: `ubPc` (players),
`eGlu` (roster rows), `eGsL`, `KdqM`, `oEDN`, `hHbv`, `yUAn`, `wcSL`.

Candidate league-related tables — **all UNCONFIRMED; do not build on these**:

- `kOtt` (577 records, 472 B, 188 fields) — the team table (names + `vfEq` key). First fields
  `xuCA:24 DgMA:25 DSuA:2 qWuA:9 gHjB:24 UFnC:24 SYuC:9 bhQD:240 …`; the name fields are the 24/25-bit
  ones interleaved with short fields. No league/conference/division enum field is visible in the layout.
- `EeYo` (577 records, 64 B, 183 fields) — record count matches `kOtt` exactly; same kind of per-team
  companion data, layout not decoded. UNCONFIRMED.
- `SvDE` (112 records, 472 B) — **identical field layout to `kOtt`** but only 112 records; `IEZE`
  (112 records, 64 B) mirrors `EeYo`. So the save carries a second, smaller team-like set whose
  meaning is unknown. UNCONFIRMED.
- `eGsL` (2,308 records) — same field layout as `eGlu` (a parallel roster-row table, probably another
  mode); `yUAn` (2,129 records) is similar but carries its own `dXSB:10` + `toWX:14`. UNCONFIRMED.
- `wcSL` (1,112 records, fields `dXSB:10 JFiY:7`) — a team-number + 7-bit-value table; meaning unknown.
  UNCONFIRMED.
- A family of small tables (`QQBR` 480, `CBrn`/`ccEK` 47, `hxjN`/`vlni`/`WQzR`/`yvJR`/`TemL` 394,
  `Smhi`/`qHav` 1344, `BNEz` 95, `pGMV` 1072, `mYII` 23, `qiwI` 1462, `DZTk` 792, `jEiu` 720,
  `fFlH` 133, `cfSy` 648, `PuTc` 336, `Teix` 32) share a `KWpX:3 Kswi:5 JKLp:4 vfEq…` layout;
  several have exactly 394 records (coincidence with team number 394 not established). UNCONFIRMED.

**Bottom line: the save contains no explicit league/conference/division table.** League membership is
only recoverable from (a) team-number ranges and (b) team names in `kOtt`. The only league-ish
structure stored is the four division *teams* at dXSB 33–36 (UNCONFIRMED purpose).

## Recommendation (input to issue #07 registry)

**Use hard-coded ranges — verified by this measurement — plus name-based sanity checks; do not look
for a league field in the save, because none exists.**

Reasoning:
1. There is no data-driven source to look up: no league table, no enum field (above). A "data-driven
   lookup" would mean re-reading `kOtt` names at runtime and classifying by name, which is brittle
   (accent-fragmented names, 46 nameless records, duplicate club names across bands, e.g. Davos at
   235 and 262, Kalpa at 193 and 266, Pardubice at 225 and 264) and gains nothing over ranges.
2. The ranges are game constants, not user data: both test slots agree exactly, and every verified
   band is a contiguous block whose names match the baseline label. Hard-coding *verified* ranges is
   the same as what `sync.TRI_TEAM0` already does for NHL.
3. The registry should therefore be a table of (range, league, notes) built from this document, with
   the corrections found here: OHL 97–116, Swedish 2nd tier 159–172, CHEL/Circuit-1 block 382–405,
   the 379 mascot mislabel, and 33–36 treated as a special (non-league) range. Teams outside all
   ranges (269–270, 380–381, 406–531, 532–577) should fall into an explicit `special/unknown`
   bucket rather than a league, so the registry degrades visibly instead of misclassifying.
4. Keep `scripts/dump_leagues.py` as the verification tool: issue 07 (and any future game version)
   re-runs it on a test slot to confirm the ranges still hold before trusting the registry.

Still unknown (needs game testing or a deeper decode, out of scope for this spike):
- purpose of the division rows at dXSB 33–36; the `SvDE`/`IEZE` 112-record team-like set;
  the `eGsL`/`yUAn` parallel row tables; the `misc 603+` baseline claim (no such teams in this save);
- whether the scrambled "Circuit 2" numbering (duplicate Team 19) is in the base data or was written
  by a tool; confirmation of the 501/502 dual-name records.

## Registry (plan item 07)

The corrected ranges above are hard-coded in `tool/leagues.py` (plan item 07, issue #7):
`LEAGUES` maps a key to a `League` (team-number bands, `playable` flag, notes), and the module
provides `league_of(team_number)`, `teams_in(league_key, names=None)` and the `team0_of`/`number_of`
helpers for the dXSB ↔ team0 off-by-one (team number = `dXSB` = team index + 1). Team numbers
outside every band — 33–36, 269–270, 379–381, 426–500, 503–577, plus 0 (free agent), negatives
and numbers above 577 — classify as the explicit `unknown` entry rather than a league. Before
trusting the registry on a new game version, re-run `scripts/dump_leagues.py` on a test slot.

## Roster rules (issue #12)

`tool/leagues.py` additionally carries the per-league roster rules the team health checks use
(a `RosterRules` per league on `League.roster_rules`; `NHL_ROSTER_RULES` is the NHL's legacy
18 skaters + 2 goalies, byte-identical after issue #12). One registry, no `if league == ...`
scattered through the code:

- **Measured: 18 dressed skaters + 2 dressed goalies** — `nhl, ahl, echl, ohl, qmjhl, whl,
  top_prospects, swedish_2nd, shl, liiga, del, czech, swiss_nl, mixed_europe` (the 14 leagues
  with own-held save data). Source: the issue #51 lines-readability spike
  (`docs/lines-readability.md`, "teams with rows == d=20" column, measured read-only on test
  slots RC5/RC6): every team of these leagues that has roster rows has exactly 20 dressed rows,
  and with the uniform 20-slot line layout (12 forward + 6 defence + 2 goalie slots,
  `tool/slotmap.py` — measured identical across all leagues, which is why the line structure is
  deliberately NOT a per-league field) 20 dressed rows = 18 skaters + 2 goalies. The issue asks
  to "verify against what the game actually enforces, by experiment": the save data does not
  confirm the issue's premise that "other leagues differ" — every measured league shows the same
  18+2, so no per-league difference exists in the data.
- **Rule-less (`roster_rules = None`; health checks off, listings stay info-only and never
  report a problem):** `classic` and `national` (both blocks are cross-held — the rows are held
  by other teams' players — so measured dressed counts say nothing about a team's own lineup,
  and the block semantics are unconfirmed), `chel` / `circuit` / `circuit_9` (unplayable;
  circuit_9 has no rows at all) and `unknown` (not a league).
- **`max_roster` is `None` for every league.** The game's per-league roster caps are not
  measurable from a save (a save shows what the user dressed/rostered, not the cap the game
  enforces), and the issue forbids guessing offsets/limits. To close this: fill a team on a
  test slot (RC5/RC6) until the game refuses another dressed player and record the count per
  league (in-game experiment, open question).

**Line writes are restricted to the 14 `roster_rules` leagues (issue #10).** The lines editor
(`tool/gui/ops/lines.py`, `resolve_team`) only opens and saves lines for leagues that carry
`roster_rules`: the cross-held `classic`/`national` blocks hold roster rows that belong to
other teams' players (the tool must not re-deal them — the same reason they are rule-less
above), and the unplayable `chel`/`circuit`/`circuit_9` leagues have no usable roster. All
other league/team numbers are rejected with a named error before anything is written (both
opening the editor and saving), and the UI shows the reason instead of an **Edit lines**
button. There is no per-league slot difference to document: the #51 spike measured the 20-slot
layout identical across every line-editable league, so one column map (`tool/slotmap.py`)
drives them all.

Edge cases: an "empty roster row" is a team row on which no own player sits (on the team page:
no player of that team; in the league listing: no player of that league — so a cross-held row
counts as empty for the listing). On the base saves this only affects `swedish_2nd` numbers
159/160, whose rows are cross-held with zero own players: their page shows 0/0 dressed and
reports it against the rules, exactly the way the NHL page treats an empty team. Shells (rows
but no players, e.g. OHL 97/98) likewise report the 0/0 issue set.
