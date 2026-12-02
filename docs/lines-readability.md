# Lines readability outside the NHL — spike (issue #51, plan item 51)

Measured **2026-11-06** on slots **RosterCustom5 (RC5)** and **RosterCustom6 (RC6)**, both
treated as read-only: the script copies each slot to a temp folder, never writes back,
and never calls `Roster.save()`. **RC4 (Main) was not touched.**

All round-trip numbers below are from the **corrected harness**: the first run's dry-run
DB was built over immutable `bytes`, so `set_all`'s first in-place write raised
`TypeError` on *every* team and the whole round-trip column of that run was wrong
(harness bug found in review, fixed and pinned by regression tests; see the Method
section). The readable/not-readable numbers were never affected by the bug.

Question answered for issue #10 (which *writes* lines to saves): *how many of the
game's ~577 teams does the existing line reader accept as valid lines, what breaks in
the rest, and is it safe to write lines per league?* All numbers below were measured,
not assumed.

## Method

- `python scripts/dump_lines_readability.py <slot folder> [--teams] [--json out.json]`
  (see script for the JSON schema). It refuses any path containing `RosterCustom4`,
  copies the slot to a temp folder, and deletes the copy on exit.
- A team **reads as lines** when the unmodified `tool/lineup.py` reader (`read_lines`)
  returns an assignment: every EVF/EVD/G slot column (12 EVF + 6 EVD + 2 G = 20 slots)
  must be held by one of the team's own players. Any slot held by another team's player
  — or by nobody — makes the team unreadable.
- **Round-trip dry run** (in memory only, on a second fresh copy of the temp slot): for
  every team that reads as real lines, `lineup.set_all` is called with exactly the lines
  `read_lines` returned, against a stub model whose `summary()` raises
  (`AssertionError`) — the same stub as the synthetic-fixture tests. The `eGlu` bytes
  before/after are compared: `identical` (set_all rewrote the same bytes), `changed`,
  `raised` (the write path needed a real `summary()` — special-role re-dealing), or
  `skipped` (team has no lines). **No save is ever written.** The dry-run DB is built
  over a **bytearray** (asserted in code): `set_all` writes the blob in place, so an
  immutable `bytes` blob would raise `TypeError` on the first write and report every
  team as `raised` — exactly the harness bug that invalidated the first run's
  round-trip column (a regression test pins both directions: the fixture round-trips
  `identical`, and a bytes-backed DB surfaces as `raised`/`TypeError`).
- **`wBIz=0` shim (in-script only, `lineup.py` untouched):** 3,420 players share the
  empty game id `wBIz=0`, and ~3,233 `ZBac` records have no player on either end
  (`ykFq=0`; 4,069 rows sit on player-less keys across 1,024 team blocks). Without the
  shim, `DB.roster_row()` for a `w==0` key walks the full cross product of empty
  records — ~3.9 s per such player, ≈220 min (≈3.5 h) for a full scan over the
  3,420 such players. The script
  precomputes the zero-key row lists once (O(total rows)) and monkeypatches
  `roster_row` on the *temp copy's* DB only. See also the recommendation for #11.
- `POS = {1:'C', 2:'LW', 3:'RW', 4:'LD', 5:'RD', 6:'G'}` is copied **verbatim from
  `tool/gui/model.py:133`** (comment in the script names file + line). A drift test
  (`tests/test_dump_lines_readability.py::TestPosConstant`) re-reads that source line
  and asserts the copy still matches, so a future model.py change fails CI. The test
  file never imports `model.py` (keeps the suite game-free, like the CI).
- `posx%` = share of the 20 slot holders whose `gkKW` position code exactly matches
  the slot's expected position (LW slot → LW); `posg%` = share matching the group
  (forward/defence/goalie). `ownheld%` = share of the team's `toWX>0` rows whose
  occupant(s) are the team's own players (`wBIz` → `dXSB`), with player-less (`no
  occupant`) and shared (`2+ occupants`) rows counted separately.

Both slots carry 13,300 `ubPc` players, 19,030 `eGlu` rows, 577 `kOtt` team names;
10,183 rows counted (toWX>0, team 1..577), 7,626 of them dressed.

## Headline

- **271 of 577 teams read as valid lines**; 306 do not.
- All 255 readable teams of the NHL / minors / European leagues read, plus exactly
  **one classic team (n=279 Edmonton)**, **14 national teams** (n=329, 341, 356,
  368–378) and **n=379 Mascots East** (the only readable team in the registry's
  "unknown" bucket).
- CHEL (382–385), Circuit (386–425) and Circuit 9 (501–502) have **zero** readable
  teams.
- The failure is almost never a decode problem: nearly every unreadable team fails
  because one or more of its 20 line slots are **held by another team's players**
  (or, for Circuit 396–400, the rows carry **no slot bits at all**).
- Round-trip dry run (corrected harness): **RC5 204 identical / 67 raised, RC6 213
  identical / 58 raised** (0 `changed`, 0 `none` in both). `identical` teams are true
  no-ops: writing the lines back as read leaves the save byte-for-byte unchanged.
  `raised` splits into two causes (see 'Teams that still raise'): scratch players
  holding special-team slots (47 teams in each slot, the same set) and duplicate
  line-slot holders (RC5: 20 teams, RC6: 11), where `set_all` refuses to write and
  changes nothing.
- The two slots differ only in player-attribute / save-state-driven numbers (see
  RC5-vs-RC6): NHL slot position codes and the 9 NHL duplicate-line teams present in
  RC5 but not RC6.

## Per-league table (RC5; RC6 differs only in the nhl row: posx 58.6 → 71.6, rt 23/9 → 32/0)

`readok` = teams `read_lines` accepts. `d=20` = teams with exactly 20 dressed rows.
`ownheld%` over all counted rows of the league; `posx/posg` over the slot holders of
the readable teams. `rt` = round-trip of the readable teams as `identical/raised`
(`changed` and `none` were zero in both slots; see 'Teams that still raise').

| league          | teams | with rows | readok | d=20 | ownheld% | posx% | posg% | typical failure | rt |
|-----------------|------:|----------:|-------:|-----:|---------:|------:|------:|-----------------|---:|
| nhl             | 32 | 32 | 32 | 32 | 100.0 | 58.6 | 100.0 | — | 23/9 |
| ahl             | 32 | 32 | 32 | 32 | 99.4 | 62.8 | 99.7 | — | 23/9 |
| echl            | 28 | 28 | 28 | 28 | 99.8 | 64.8 | 96.8 | — | 25/3 |
| ohl             | 20 | 18 | 18 | 18 | 100.0 | 55.3 | 96.7 | 97/98 have no rows | 14/4 |
| qmjhl           | 18 | 18 | 18 | 18 | 100.0 | 58.1 | 99.2 | — | 10/8 |
| whl             | 22 | 22 | 22 | 22 | 100.0 | 51.1 | 95.7 | — | 21/1 |
| top_prospects   | 2  | 2  | 2  | 2  | 100.0 | 65.0 | 100.0 | — | 2/0 |
| swedish_2nd     | 14 | 12 | 10 | 12 | 85.8 | 57.5 | 99.5 | 159/160: rows held by other teams' players, 0 own players; 161/162 no rows | 10/0 |
| shl             | 14 | 14 | 14 | 14 | 100.0 | 60.7 | 98.6 | — | 7/7 |
| liiga           | 15 | 15 | 15 | 15 | 99.8 | 68.3 | 99.3 | — | 6/9 |
| del             | 14 | 13 | 13 | 13 | 99.5 | 65.8 | 100.0 | 206 has no rows | 10/3 |
| czech           | 14 | 14 | 14 | 14 | 99.8 | 62.9 | 99.6 | — | 14/0 |
| swiss_nl        | 14 | 14 | 14 | 14 | 99.8 | 63.2 | 98.2 | — | 10/4 |
| mixed_europe    | 25 | 23 | 23 | 23 | 99.8 | 60.2 | 99.3 | 249/263 have no rows | 18/5 |
| classic         | 34 | 32 | 1  | 32 | 52.7 | 85.0 | 100.0 | rows cross-held by other classic teams (1–20 slots each); 277/278 no rows | 0/1 |
| national        | 74 | 72 | 14 | 72 | 36.3 | 82.1 | 100.0 | rows cross-held (only 36.3% own); 316/317 no rows | 10/4 |
| chel            | 4  | 4  | 0  | 4  | 1.1 | — | — | every row held by national-team players | 0 |
| circuit         | 40 | 15 | 0  | 8  | 14.6 | — | — | 386–395 rows cross-held (mostly national); 396–400 rows have no slot bits at all; 394–395 mostly own-held | 0 |
| circuit_9       | 2  | 0  | 0  | 0  | — | — | — | no rows at all (22 players each, all row-less) | 0 |
| unknown         | 159 | 5 | 1 | 5 | 22.3 | 75.0 | 95.0 | 33–36 division rows held by NHL players; rest have no rows (shells) | 1/0 |

Readable teams per league: nhl 32/32, ahl 32/32, echl 28/28, ohl 18/20 (not 97, 98),
qmjhl 18/18, whl 22/22, top_prospects 2/2 (157/158), swedish_2nd 10/14 (163–172),
shl 14/14, liiga 15/15, del 13/14 (not 206), czech 14/14, swiss_nl 14/14,
mixed_europe 23/25 (not 249, 263), classic **1/34 = n=279 Edmonton** (35 rows / 35
players, all own-held), national **14/72** = n=329, 341, 356, 368, 369, 370, 371,
372, 373, 374, 375, 376, 377, 378 (all own-held), chel 0/4, circuit 0/40,
circuit_9 0/2, unknown **1/159 = n=379 Mascots East**.

The `<1` ownheld% leaks in otherwise-clean leagues (AHL 99.4, ECHL 99.8, Liiga 99.8,
…) are the scattered `2+ occupants` rows (shared `wBIz` ids, below) — a handful of
rows per league, not a league-wide pattern.

## Teams that still raise (round-trip)

Two distinct causes, both measured on both slots (a one-off probe classifying
the occupant of every slot column of every readable team; probe kept out of
the repo per DATA_POLICY):

### Cause 1 — scratch players hold special-team slots (47 teams, same set on both slots)

`set_all` re-deals every non-line tag a row still holds (power-play,
penalty-kill and hidden role columns): when the player who held such a tag is
not among the new 20 line-slot players, the writer asks the model for that
player's `summary()` to re-deal the role to the best-OVR candidate of the same
position group. In the dry run the stub's `summary()` raises `AssertionError`,
so those teams report `raised`.

**Hypothesis confirmed from the data** (it was the suspected cause before
re-measuring): in both slots, *every* slot column that triggers the fallback
(57 per slot) is held by a **scratch player** — a player of the team itself,
not among the 20 line-slot players, whose row is not dressed. No column is
triggered by an empty row, a cross-team occupant, or an unresolvable
occupant. In these teams the game has simply assigned PP/PK/hidden roles to
players who sit out of the lines.

Teams (both slots): minors 77, 83, 95, 101, 106, 108, 113, 120, 121, 123,
124, 125, 128, 129, 130; SHL/Liiga/DEL 178, 180, 181, 182, 184, 185, 186,
189, 190, 191, 192, 194, 195, 197, 198, 201, 202, 204, 205; swiss_nl /
mixed_europe 236, 237, 238, 239, 244, 246, 247, 252; classic 279 (Edmonton);
national 369 (France), 371 (Germany), 375 (Switzerland), 377 (China).

**What a write with the real model does** (dry run where a stub stand-in
returns a placeholder rating instead of raising: exactly those 47 teams come
out `changed`, the rest `identical`, zero mismatches): the even-strength
lines are written exactly as read; the PP/PK/hidden roles held by the scratch
players are re-dealt to the line-slot players (best OVR of the same position
group), so the save's bytes change on those 47 teams. That is the documented
`set_all` behaviour — the same re-dealing that happens today when editing NHL
lines — not corruption.

### Cause 2 — duplicate line-slot holders (RC5: 20 teams, RC6: 11)

One roster row holds **two** line tags, so the 20 line slots do not hold 20
distinct players. `set_all` refuses *before* writing anything: `ValueError`
("pick 12 different forwards, 6 defencemen and 2 goalies"). The save is left
untouched — a safe failure, but no lines can be written for these teams until
the anomaly (a row holding two tags) is fixed.

- RC5: nhl 4, 11, 15, 21, 22, 24, 26, 30, 31; ahl 37, 39, 41, 44, 45, 52,
  57, 62, 66; whl 141; mixed_europe 248.
- RC6: the same 11 non-NHL teams. The 9 NHL teams are a save-state property
  of RC5 only (they round-trip byte-identically on RC6).

**How old the RC5 duplicates are** (measured on read-only copies of RC5's own backups,
2026-11-06): 8 of the 9 NHL duplicate-line teams are already present in the oldest RC5
backup (`before_copy_RosterCustom5_20261020_012236`, taken before the first GUI write to
RC5), so they are old save state and not caused by the tool's recent edits; the backup
taken just before the 2026-11-05 save has the same 23/9 round-trip split as the live slot.
The ninth appears between the 2026-10-20 05:06 and 05:12 backups, when one previously
unreadable NHL team became readable (readable NHL teams 31 -> 32); that is consistent
with a lines repair made on RC5 that morning, but which operation did it is not known.
For #10/#11: a repair that leaves a row holding two line tags is possible, so a write or
repair path should check for duplicate holders before and after.

### Leagues where EVERY readable team round-trips byte-identically on both slots

Enable these first (no-op writes): **czech (14/14)**, **swedish_2nd
(10/10)**, **top_prospects (2/2)**, plus n=379 Mascots East (unknown bucket,
cosmetic). Mixed leagues, `identical`/readable: nhl and ahl — all readable
teams except the duplicate-line ones; echl 25/28, ohl 14/18, qmjhl 10/18,
whl 21/22, shl 7/14, liiga 6/15, del 10/13, swiss_nl 10/14, mixed_europe
18/23, classic 0/1 (279 raises), national 10/14 (369, 371, 375, 377 raise).

## Special blocks

### Classic 271–304 (34 teams: NHL-club names + All-Time East/West/All-Star/Grit)

32 of 34 have rows (all 20 dressed); only **n=279 Edmonton** is own-held and reads.
The other 31 fail with **1–20 of their 20 EVF/EVD/G slots held by players who belong
to other classic teams** (e.g. n=271 Buffalo: 30 rows, 1 own player, 28 held by
swiss_nl players; n=293 Tampa Bay: 15 cross slots; n=304 All-Time Grit: 15). A few
rows are also held by players from nhl/other European leagues. The rows are
structurally normal (dressed, slot columns set); only *who holds them* is foreign.
**UNCONFIRMED:** whether the game displays these lines under the classic team or
under the player's home team, and whether it re-deals/normalizes cross-held rows on
load.

### National 305–378 (74 teams, 72 with rows)

14 read (the n=329–378 tail minus a few: 329 Norway, 341 Czechia, 356 Czechia,
368 Czechia, 369 France, 370 Finland, 371 Germany, 372 Hungary, 373 Japan,
374 Sweden, 375 Switzerland, 376 USA, 377 China, 378 Denmark). **Only 36.3% of the
1,824 block rows are held by the national team's own players.** Of the 1,824:
662 own-held, 0 unheld, 1 held by 2+ players (shared `wBIz` id, on the n=313
Great Britain block), and the remaining 1,161 held by players of *other* teams,
per bucket (the `national` bucket = rows held by *other* national teams):

| bucket | rows | bucket | rows | bucket | rows |
|--------|-----:|--------|-----:|--------|-----:|
| nhl | 263 | swiss_nl | 93 | whl | 11 |
| classic | 250 | ahl | 75 | qmjhl | 10 |
| mixed_europe | 128 | del | 64 | echl | 9 |
| national (other natl teams) | 75 | czech | 52 | top_prospects | 3 |
| liiga | 35 | shl | 34 | free agent | 29 |
| swedish_2nd | 17 | ohl | 12 | unknown | 1 |

Typical unreadable team (n=320 Russia: 29 rows, 28 held by nhl players; n=335
Slovakia: 30 rows all nhl). For the readable tail teams the own rows cover all 20
line slots, while their cross-held rows happen to sit outside the line slots.
**UNCONFIRMED:** the meaning of this block — who is supposed to hold national-team
rows and whether the game shows cross-held national lines at all.

### CHEL 382–385 (4 teams)

0/4 readable. All 93 block rows are held by **national-team players** (23 per team);
CHEL1 has 1 own player, the others none. **UNCONFIRMED:** what CHEL is in-game
and whether these teams are playable in this title (registry marks it non-playable).

### Circuit 386–425 (40 teams)

0/40 readable. Two patterns:
- **386–395** — 21–25 rows, mostly 20 dressed, rows held by national-team players
  (394/395 mostly own-held: 14/16 of 16/18 rows; the rest national/nhl/ahl).
- **396–400** — 7 rows each, all dressed, but **zero slot columns set**: 55 (396) or
  65 (397–400) visible `eGlu` bit columns are all 0 on every row. 397–400's rows are
  held by circuit players; 396's 7 rows are own-held. This is a *data property* (the
  columns exist in the table and are populated on every other league's rows), not a
  decode gap. **UNCONFIRMED:** how the game treats rows with no slot bits, and
  whether Circuit teams are playable here.
- 401–425: no rows at all (empty shells).

### Circuit 9 501–502

**22 players each, zero roster rows** — the players exist but nothing links them to
the team. No lines exist to read or write. **UNCONFIRMED** whether these teams are
playable in-game.

### Division rows 33–36 (unknown bucket)

Atlantic / Central / Metropolitan / Pacific: 20 rows each, all dressed, **0 players**,
every row held by NHL players. Presumably display rows for the team-select/division
screen. **UNCONFIRMED** — never verified in game. The rest of the unknown bucket
(269–270, 379–381, 426–500, 503–577) is empty shells, except n=379 **Mascots East**
(23 rows, all own-held — the one readable unknown-bucket team; presumably cosmetic)
and n=512 `$BURNABY` (232 players, no rows; it holds all 227 of the rostered
`wBIz=0` players).

## Anomalies (aggregate only — no player names in this repo)

- `ZBac` key held by 2+ rows: **0 keys** (invariant holds in both slots).
- `wBIz` used by 2+ players: **2 ids, 5 players** (buckets: ahl 1, swedish_2nd 1,
  unknown 3) — these surface as the scattered `2+ occupants` rows on ~14 teams.
- Player holding 2+ real rows on one team: **0** (invariant holds).
- Players with empty game id `wBIz=0`: **3,420** (227 of them rostered, all on
  team 512); 4,069 rows sit on player-less `ZBac` keys (ykFq=0) across 1,024 team
  blocks. This is the pathology behind the shim in the Method section.

## Teams-tab cross-check (one sample team per league)

`ours` = raw counts from this spike; `list` = `leagueteams.league_teams` output (what
the Teams tab shows): players (dXSB), roster_rows (eGlu block, toWX>0), dressed
(one-bit index 66) — same predicates, so **players/rows/dressed agree exactly in all
19 samples**. `list-roster` = own players who hold a row (what the roster page,
issue #9, renders); `cross-held` = rows in the block held by players of other teams.

| league | team (n) | players o/l | rows o/l | list-roster | cross-held | unheld |
|--------|----------|------------:|---------:|------------:|-----------:|-------:|
| nhl | Toronto (28) | 29/29 | 29/29 | 29 | 0 | 0 |
| ahl | Utica (66) | 31/31 | 31/31 | 31 | 0 | 0 |
| echl | Florida (73) | 27/27 | 27/27 | 27 | 0 | 0 |
| ohl | Flint (99) | 27/27 | 27/27 | 27 | 0 | 0 |
| qmjhl | Moncton (126) | 27/27 | 27/27 | 27 | 0 | 0 |
| whl | Kamloops (139) | 32/32 | 32/32 | 32 | 0 | 0 |
| top_prospects | Top Prospects White (158) | 28/28 | 28/28 | 28 | 0 | 0 |
| swedish_2nd | Mora (166) | 30/30 | 30/30 | 30 | 0 | 0 |
| shl | Lule (179) | 31/31 | 31/31 | 31 | 0 | 0 |
| liiga | JYP (192) | 34/34 | 34/34 | 34 | 0 | 0 |
| del | Fischtown (205) | 35/35 | 35/35 | 35 | 0 | 0 |
| czech | Litvinov (221) | 33/33 | 33/33 | 33 | 0 | 0 |
| swiss_nl | Geneve-Servette (237) | 36/36 | 36/36 | 36 | 0 | 0 |
| mixed_europe | Bolzano (244) | 33/33 | 33/33 | 33 | 0 | 0 |
| classic | Hartford (298) | 26/26 | 40/40 | 26 | 14 | 0 |
| national | Austria (305) | 20/20 | 39/39 | 20 | 19 | 0 |
| chel | CHEL1 (382) | 1/1 | 24/24 | 1 | 23 | 0 |
| circuit | Circuit 1 Team 6 (391) | 0/0 | 25/25 | 0 | 25 | 0 |
| circuit_9 | Circuit 9 Team 11 (501) | 22/22 | 0/0 | 0 | 0 | 0 |

Where and why the views differ: the Teams-tab **row count is a block count** (rows
with `dXSB == number-1, toWX>0`, whoever holds them), while the player-based views
(roster page, `list-roster`) only see **own players** holding such a row. The gap is
exactly the cross-held rows above: Hartford's block has 40 rows but only 26 own
players hold them; Austria's 39 rows show 20 players; CHEL1's 24 rows show 1;
Circuit 1 Team 6's 25 rows show none. Clean leagues have zero gap (e.g. Toronto
29/29). So for classic/national/CHEL/circuit the Teams tab overstates what the
roster page can act on — relevant to #10/#12: any per-league UI logic that assumes
"rows == players with rows" is only true for own-held leagues.

## RC5 vs RC6 (same measurement, both slots)

Structurally **identical**: same row/holder/readability numbers, same anomalies, same
national-block holder mix, same cross-check, same 47 scratch-slot round-trip
teams, and the same set of duplicate-line teams outside the NHL. Only
player-attribute / save-state-driven differences:

- **NHL `pos.exact`** on 26 of 32 teams (league average 58.6% → 71.6%): the slots'
  position codes (`gkKW`) differ between the slots' player sets, so the "slot holds
  the right position" rate moves; slot *structure* is unchanged.
- **NHL round-trip**: the 9 duplicate-line teams of RC5 (n=4, 11, 15, 21, 22, 24,
  26, 30, 31 — see 'Teams that still raise') raise `ValueError` on RC5 but
  round-trip byte-identically on RC6 — a save-state property (a row holding two
  line tags in RC5), not a tool difference. Hence the league split differs only
  for NHL: 23/9 (RC5) vs 32/0 (RC6).
- Overall round-trip split: **RC5 204 identical / 67 raised, RC6 213 identical /
  58 raised** (0 `changed`, 0 `none` in both); the other 15 leagues are identical
  between the slots.

Timings: RC5 total 17.4 s (pre-scan 0.1 s / readability 9.1 s / round-trip 7.8 s);
RC6 17.6 s (0.1 / 9.2 / 8.0).

## Timing vs issue #11 (<10 s full-league check)

A full 577-team scan takes **17.4 s (RC5) / 17.6 s (RC6)** — over the #11 target.
The dominant avoidable cost is the `wBIz=0` pathology: *without* the shim the same
scan takes ≈220 min (≈3.5 h: 3,420 empty-id players × ~3.9 s each). If #11 makes
`DB.roster_row` (or the `lineup.py` row lookup it uses) handle `w==0` keys in O(1)
— as the in-script shim does — the scan should land near the remaining cost of two
full 19,030-row `eGlu` passes plus per-team holder classification, which is a
fraction of a second to a few seconds. **Do not ship #10's check without that fix**
or any full-league scan will hang.

## Recommendation for issue #10 (writing lines)

1. **Allow line writing for own-held leagues only:** nhl, ahl, echl, ohl, qmjhl,
   whl, top_prospects, swedish_2nd, shl, liiga, del, czech, swiss_nl,
   mixed_europe. All their readable teams are fully or near-fully own-held,
   `read_lines` works, and the write path (`set_all`) is the same one already used
   for NHL lines. Measured round-trip behaviour (corrected harness, both slots):
   **czech, swedish_2nd and top_prospects round-trip byte-identical for ALL their
   readable teams** (no-op writes — enable these first); in the other leagues,
   writing a team whose scratch players hold special-team slots succeeds with the
   real model but re-deals those PP/PK/hidden roles to the line-slot players
   (bytes change, even-strength lines as written); and the duplicate-line teams
   (20 on RC5, 11 on RC6 — see 'Teams that still raise') make `set_all` raise
   `ValueError` before any write — the GUI must surface that as "this team's slot
   columns are not in a writable state" rather than crash.
2. **Do not allow line writing for:** classic (271–304), national (305–378), chel
   (382–385), circuit (386–425), circuit_9 (501–502, no rows exist), and the rest
   of the unknown bucket. Their rows are cross-held by other teams' players
   (national: only 36.3% own; CHEL/Circuit: ~0% own) or absent entirely; `set_all`
   re-deals the whole team block and would move other teams' players or corrupt
   their lines. Enabling any of them first needs (a) a decode/rules decision for the
   block and (b) the in-game checks below.
3. **n=279 Edmonton and the 14 readable national teams** read as all-own lines;
   they *could* be written without touching other teams' players, but the game's
   behaviour for these blocks is UNCONFIRMED — keep them read-only until the
   in-game checklist passes. Note that n=279 Edmonton and the national teams
   369/371/375/377 fall in the scratch-slot re-deal category (see 'Teams that
   still raise'), so a real write would also change their special-team roles.
4. Fix `roster_row` `w==0` handling (per #11) before any full-league line check.

### In-game verification checklist (Hilal, on a test slot — never RC4)

1. On a test slot (RC5 or RC6, backup first via the normal write path), write new
   lines for **n=279 Edmonton** (classic) and **n=329 Norway** (national) using the
   readable lines the reader returns (or any valid re-deal of them).
2. Load the slot in game and check:
   - Edmonton's and Norway's lines display as written (lineups / team-select);
   - other classic teams (e.g. 293 Tampa Bay, 298 Hartford) and other national teams
     (e.g. 305 Austria, 335 Slovakia) still show their *original* lines — the
     cross-held rows must be untouched;
   - division rows 33–36 and CHEL 382–385 are unchanged in whatever screen shows
     them; no crash on team select; the slot loads without a corrupt warning.
3. Save in game (or at least load fully), then dump the slot again with this script
   and diff: the only changed rows must be Edmonton's/ Norway's own rows.
4. Check a duplicate-line team (e.g. RC5 n=4 Buffalo) in game: what does the game
   show and write there? The tool refuses to write its lines (one of its roster
   rows holds two line tags, so `set_all` raises `ValueError` before any write).

## Reproducing

```
python scripts/dump_lines_readability.py "<...\savedata\CUSA37933>\RosterCustom5" --teams --json out.json
python scripts/dump_lines_readability.py "<...\savedata\CUSA37933>\RosterCustom6" --teams --json out.json
```

(Any slot folder works; `RosterCustom4` is refused. This doc contains aggregate
counts and team names only — no player names or ratings, per DATA_POLICY.md.)
