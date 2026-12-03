# Contract fields in the save — spike (issue #29, plan item 29)

Measured **2026-11-07** on **read-only temp copies** of test slots **RosterCustom3/5/6/8
(RC3/5/6/8)** (and BeAPro0/12, which proved unparseable — see Limitations). All access
went through a temp copy of each slot folder; **no save was ever written back**,
`Roster.save()` was never called, and **RC4 (Main) was not touched at all**.

Question answered for issue #28 (offseason wizard): *where in the save does per-player
contract state live, which fields hold salary / term / status / NMC / two-way, and what
exact in-game check finishes the job?* The #16 test-slot diff method was reused: dump
candidate fields for named players, diff across slots where the in-game state changed,
and use the game's own "no contract" population as the baseline.

## Bottom line

- **Per-player contract state lives in the `ubPc` player table** (9,875 records × 180 B),
  next to team (`dXSB`), owner (`dbBW`), position (`gkKW`) and birth year (`qFnd`).
  **There is no dedicated contract table** among the save's 52 tables — every other
  money-bearing or player-keyed table was checked and ruled out (Table scan, below).
- The game's **generated players** (`KdqM`, 2,948 records, same 180 B layout, all
  free agents) share **one constant baseline** across the candidate fields. That
  baseline is the "no contract" state, and it pins which fields are meaningful:
  a field that varies in `ubPc` but is constant in `KdqM` is contract-relevant.
- `Teix` (32 records) holds **per-NHL-team** 31-bit money fields (budget/scale figures)
  — the only other money data in the save; it is team-level, not per-player.
- **No field is fully confirmed yet.** The strongest candidate for salary is `kKhd`
  (14 b, non-zero for every anchor with an active in-game contract, zero for the
  expired-contract free agent); the term field, NMC/NTC and two-way are **not
  identified** (several obvious candidates were tested and ruled out — see the field
  map). The slots all carry the *same* in-game contract state (the user has played
  all of them), so the diff method could not produce a natural before/after change.
  Finishing the decode **requires the in-game verification protocol** below (Open
  questions), which is designed to be done in one sitting on RC5 or RC6.

## Method

1. **Slot copies.** Each slot folder was xcopied to a temp location; analysis ran on
   the copy only (`tool/nhlsave.Roster` → `tool/rostermod.DB`). Originals under
   `D:\Games` were never opened for writing.
2. **Full table inventory (RC5).** Every one of the 52 tables: record count, record
   size, and per-field min/max/ndist/nz/top-8 (`scripts_inv.py`, outputs `inv_*.txt`).
   This located every numeric field of every width and caught the only other
   money-looking fields in the save (Teix).
3. **Tag resolution.** All 94 field tags from the #16-era in-game diff
   (`data/decode_round2.json`, 53 of them in `ubPc`-sized tables) were resolved to
   tables (`tag_resolve.py`). Result: **all 94 are 1-bit `eGlu` roster-row flags** —
   that artifact records dressing/line edits and contributes no contract evidence.
4. **Anchor-player correlation.** For 16 named NHL players whose in-game state was
   known (active contract, long deal, rookie, traded, or expired-contract free agent),
   58 candidate `ubPc` fields were dumped on RC3/5/6/8
   (`anchor_dump.py`; candidate list = every `ubPc` field whose distribution differs
   from the generated-player baseline, plus the known context fields).
5. **Created-player experiment.** The 1,183 non-generated players with `wBIz ≥ 56000`
   (user-created + sandbox placeholders) were split by `dXSB` (assigned vs free
   agent) (`created_exp.py`). Created rookies show the same candidate fields set to
   small "default rookie" values, and `fwFd = wBIz + 1` for every created player —
   which is how `fwFd` was ruled out as salary.
6. **KdqM baseline.** The 2,948 generated players (all free agents) define the
   constant "no contract" value of each candidate field (`inv_kdqm.txt`).
7. **Cross-slot matrix.** For all 16 anchors, candidate values were diffed across
   RC3/RC5/RC6/RC8 (`cross_slot.py`). Every player whose `dXSB`/`dbBW` changed
   between slots (the in-game transfers) kept **byte-identical** contract-candidate
   values → contract state is player-level in `ubPc` and survives transfers. All four
   slots share one in-game contract state (see Limitations).

## Table scan — where contract data is (and is not)

| Table | recs × size | What it is | Contract? |
|---|---|---|---|
| `ubPc` | 9875 × 180 | the full player table (id, team, owner, position, birth year, ratings-by-ref, and the contract-candidate cluster) | **yes — the per-player contract state lives here** (field map below) |
| `KdqM` | 2948 × 180 | identical layout, one record per **generated** player (all `wBIz` 57000–59999, all free agents) | the **no-contract baseline**, not live data |
| `eGlu` | 11038 × 20 | roster rows: player id, team, ~88 1-bit dressing/role flags, line number, jersey. All 94 #16-diff tags are here | no (no contract fields at all) |
| `StEO` | 552 × 472 | one record per team (≈ the 552 named teams): 24-bit string pointers, a 12-bit year field (1946–2023, plausibly founding year) | no (team-level, not player) |
| `yUAn` | 1320 × 172 | per-player records that are almost entirely 24-bit string pointers (name-related strings) | no |
| `Teix` | 32 × 204 | **per-NHL-team finances**: several 31-bit money fields (values up to ≈14.7 M), 5-bit team index 0–31 | team-level money only; no per-player data |
| `oEDN` | 4368 × 56 | lower-league player records (`dXSB` 401–522), mostly string pointers | no |
| `xjgw` | 2278 × 24 | small event/flag records (mostly 1-bit fields) | no |
| `ZBac` | 12183 × 8 | 3-field id-mapping records (`vfEq`, `ykFq`, 3-bit `RREB`) | no |
| `dSvy` / `mHuy` | 8817/1058 | player ratings (by reference) | no |
| `eGsL`, `Myas`, `NXqo`, `kVlL` | subsets | subset mirrors of the tables above | no |

## Field map — `ubPc` (the only table that holds per-player contract state)

Verdicts: **VERIFIED** = meaning proven by a controlled change; **CANDIDATE** =
consistent evidence, unit/meaning unconfirmed; **RULED OUT** = tested against the
evidence and inconsistent; **UNKNOWN** = no reliable signal yet. No field reached
VERIFIED — the slots carry one shared in-game state, so no controlled before/after
diff was possible (Open questions, protocol).

| Field | off (bits) | Observed range (RC5) | Verdict | Meaning (own words) |
|---|---|---|---|---|
| `kKhd` | 1299 (14) | 0–3000, non-zero for 2,377 players | **CANDIDATE — leading salary field** | Set for every anchor with an active in-game contract, 0 for the expired-contract free agent, small values (155–200) on created rookies. Ordering loosely follows the well-known salary ranking of the anchors, but in-game values do **not** linearly match reported real-world figures (the game generates its own contracts), so **the unit is unknown** (14 b caps at 3000). Needs the in-game salary read-off below. |
| `fwFd` | 48 (16) | 0–56544, non-zero for only 1,183 | **UNKNOWN** | `wBIz + 1` for every created player → ruled out as a value field. For real players with contracts it holds 0–22841 (Krejci/McTavish = 0); plausibly a contract instance id or sequence the game assigned when the contract was created. Not salary (its ordering contradicts `kKhd`'s). |
| `yhnf` | 1313 (9) | exactly 256 or 510, 2 states | **CANDIDATE — binary status flag** | Everyone is 256 except a minority (anchor Kane is 510 = 256 \| 254, i.e. a second bit on top of the constant high bit). Some 2-state status (e.g. a contract sub-state); which players are 510 must be checked in-game. |
| `uGEA` / `YVhA` | 1080 / 1084 (4 + 4) | 0–13, near-identical distributions, adjacent in the record | **CANDIDATE — status enum pair** | The adjacent twin pair is how the game stores an enum + its mirror. Anchors: 0 for most contracted players, 2 for Lowry/Kucherov/McTavish/Kaprizov, 4 for Panarin; 0 is the no-contract (free-agent) value in the KdqM baseline. Real anchors with `uGEA=0` all also have `YQMS=0` (the converse fails). Plausibly the contract-status class; exact categories need the in-game check. |
| `AEHM` | 1150 (6) | only {1, 12, 13, 14}, set on all 9,875 | **CANDIDATE — status enum** | 1 is the generated-player (no contract) value; anchors split 12/13/14. A coarse contract-state bucket. |
| `YQMS` | 1195 (7) | 0–103, non-zero for 7,804 | **CANDIDATE — status sub-field** | 0–3 on anchors (3 Lowry, 1 Kucherov, 2 McTavish/Kaprizov); 0 in the KdqM baseline. Correlated with `uGEA` but set on more players; plausibly a second status axis (e.g. deal type / eligibility). |
| `tvcB` | 1098 (4) | 0–11, non-zero for only 468 | **RULED OUT as term** | No correlation with deal length: the anchor with the longest real term has 0, and the non-zero values show no length pattern. Might be a minor status flag; not years. |
| `KlrI` | 1131 (4) | 0–8, non-zero for only 82 | **RULED OUT as term** | Zero on every anchor and in the KdqM baseline. The 82 non-zero players form an unexplained subset (same count as `vRzI`'s 82 — likely the same 82; see Open questions). |
| `vRzI` | 1135 (14) | 0–2650, non-zero for only 82 (same 82 as `KlrI`) | **UNKNOWN — open lead** | Salary-shaped values (155, 174, 200, 800, 900…) on a small subset. If that subset is "contracts expiring this in-game season", `vRzI` could be last-year salary — exactly the data the #28 wizard needs. Verify by identifying one of the 82 in-game. |
| `ZbNy` | 1407 (10) | 0–158, sporadic (1,269 non-zero) | **UNKNOWN** | Sporadic values ≈99–158 on some contracted anchors (e.g. 154/127/147/131/100/100); no pattern found yet. |
| `nLzZ` | 1266 (25) | 0–968141, non-zero for exactly 80 | **UNKNOWN — open lead** | Zero on every real anchor, but 80 players sit near 900,000 (top values 900,230–912,602 plus one 102,107). 25 b is wide enough for dollar amounts; 900,000 ≈ a minimum-salary figure. Which 80 players and what the value means: unknown. |
| `CCKM` | 1158 (13) | 0–894, 360 distinct values | **RULED OUT as salary** | Near-uniform low values on a minority of players; looks like a hash/checksum, not a value field. |
| `GKKz` | 1064 (8) | 28–136 | **RULED OUT** | Derived from birth year (`≈ qFnd + 27/28`): an age-related code, present identically on no-contract generated players. |
| `eYRz` | 1072 (8) | 0–123 | **RULED OUT** | Derived (veteran ≈111–123); set on the no-contract baseline too. |
| `oENT` | 808 (8) | 0–127 | **RULED OUT** | Birth-year-derived like `GKKz`. |
| two-way status | — | — | **UNKNOWN — no candidate** | No field in the table scan behaves like a two-way flag. Only an in-game two-way deal (if the game offers one) can reveal it. |
| NMC / NTC | — | — | **UNKNOWN — no candidate** | No field found. Must first check whether the in-game UI even displays NMC/NTC (Open question Q4). |
| UFA / RFA state | — | — | **CANDIDATE — the `uGEA`/`YVhA` + `AEHM` + `yhnf` cluster** | The no-contract (free-agent) state is exactly the KdqM baseline (`uGEA=YVhA=0`, `AEHM=1`, `yhnf=256`, `kKhd=0`) — e.g. expired-contract Krejci. Which cluster member encodes UFA-vs-RFA-vs-FA specifically needs a UFA/RFA transition done in-game. |

## Anchor evidence (small named set — DATA_POLICY-acceptable)

Values below are **numeric field values only** (no ratings, no EA text) for 15 named
players, dumped on all four RC slots — **identical on RC3, RC5, RC6 and RC8**. Team
numbers are `dXSB` (index + 1); `→` marks an in-game transfer the user made between
slots. In-game state notes are in our own words. "Connor Bedard" was excluded
because the user modified that player's attributes.

| Anchor (in-game state) | team | `fwFd` 16b | `kKhd` 14b | `yhnf` 9b | `uGEA` 4b |
|---|---|---|---|---|---|
| T. Krejci — contract expired, free agent | 0 (FA) | 0 | 0 | 256 | 0 |
| S. Crosby — long active deal | 24 | 3110 | 1740 | 256 | 0 |
| A. Ovechkin — long active deal | 30 | 3117 | 1900 | 256 | 0 |
| P. Kane — traded, active deal | 11 → 7 | 4195 | 550 | **510** | 0 |
| O. Pietrangelo — traded, active deal | 31 → 39 | 5696 | 1760 | 256 | 0 |
| B. Marchand — traded, active deal | 3 → 13 | 5817 | 1225 | 256 | 0 |
| S. Tavares — long active deal (`tvcB=0`) | 28 | 6382 | 2200 | 256 | 0 |
| K. Lowry — active deal | 2 | 7170 | 650 | 256 | 2 |
| N. MacKinnon — active deal | 8 | 9969 | 2520 | 256 | 0 |
| L. Draisaitl — active deal | 12 | 10544 | 1700 | 256 | 0 |
| C. McDavid — active deal | 12 | 10648 | 2500 | 256 | 0 |
| N. Kucherov — active deal | 27 | 10861 | 1900 | 256 | 2 |
| A. Panarin — traded, active deal | 20 → 14 | 13522 | 2329 | 256 | 4 |
| M. McTavish — rookie deal, `fwFd=0` | 1 → 25 | 0 | 179 | 256 | 2 |
| K. Kaprizov — active deal | 15 | 22841 | 1800 | 256 | 2 |

Observed patterns (own words): every contracted anchor has `kKhd > 0` and the
expired-contract free agent has it at 0; `kKhd` is largest on the two anchors with
the biggest in-game deals; created rookies sit at 155–200. `fwFd` does not follow
salary. `yhnf` is 256 everywhere except Kane (510). `uGEA` is 0 for 10 of the 15 and
takes 2/4 on five, all of them on players with active deals — consistent with a
status enum, but the categories are unconfirmed.

## Limitations

- **The slots are contaminated by play.** The user has played all four RC slots
  (transfers happened, Krejci is already an expired free agent, one player was
  hand-edited), so public 2023-24 contract facts only weakly apply, and **all four
  slots carry the same in-game contract state** — there was no natural
  before/after to diff. This is the main reason no field could be VERIFIED.
- **In-game contract values ≠ real-world values.** The game generates its own
  contracts; a linear fit against reported salaries fails, which is why `kKhd`'s
  unit must come from reading the in-game UI, not from outside data.
- **BeAPro0/12 are a different container format** — `rostermod.DB` fails to parse
  them (`struct.error`, table directory points past the end of the buffer). They were
  excluded entirely; decoding that layout is a separate concern (not needed by #28).
- The in-game season/date of each slot is not recorded in the save (no field found),
  so season-dependent fields (e.g. "expires this season") cannot be interpreted from
  the save alone.

## Open questions → in-game verification protocol (for the maintainer, on RC5 or RC6)

One sitting is enough. Use `python scripts/dump_contract_fields.py <slot folder>
"<player name>"` (read-only, refuses RC4) to capture the "before" values, make the
in-game change, let the game write the save, then re-dump and diff.

- **Q1 — salary field + unit (unblocks the #28 read display).** Pick one player the
  game shows a contract value for; note the in-game displayed value, `kKhd` and
  `fwFd` (before). Then sign (or re-sign) players at **two known different in-game
  salary values** (e.g. the minimum and a large deal). If `kKhd` moves linearly with
  the displayed value, fit slope/intercept → unit and scale; if it does not move,
  the salary is in another candidate field — the dump covers all 58 candidates so
  the right one is visible in the diff.
- **Q2 — term field.** Sign one 1-year and one multi-year deal; diff `tvcB`, `KlrI`,
  `uGEA`, `YVhA`, `YQMS`, `AEHM`, `vRzI`. (tvcB/KlrI already look wrong, but only an
  actual change settles it.)
- **Q3 — two-way.** If the in-game contract UI offers two-way deals, sign one and
  diff all candidates; if the UI has no such option, record that fact and mark
  two-way "not representable in-game" for #28.
- **Q4 — NMC/NTC.** Which in-game screen (if any) shows NMC/NTC for a player? If
  visible, set it on a test player and diff; if the UI never shows it, record that
  and treat NMC/NTC as out of scope for #28's wizard.
- **Q5 — UFA/RFA state.** Transition one UFA (sign or let expire) and one RFA in
  game; diff `uGEA`/`YVhA`/`AEHM`/`yhnf` before/after to name the enum values.
- **Q6 — the 510 outlier.** Who else in the slot has `yhnf=510`, and what is
  different about them in-game? (Anchor Kane is one of them.)
- **Q7 — the 82 (`KlrI`/`vRzI` subset) and the 80 (`nLzZ` ≈ 900k).** Dump them
  (`scripts/dump_contract_fields.py <slot> --all-nhl` then filter), identify 2–3 in
  game, and note their displayed contract state — this may hand #28 the
  "expires this season" list directly.
- **Q8 — `fwFd`** (0–22841 on contracted real players, `wBIz+1` on created ones):
  confirm/deny "contract instance id" from Q1's diff.
- **Q9 — BeAPro container layout** (separate effort, not a #28 blocker).

## What this unblocks for #28 (offseason wizard)

- **Can start now (read-only):** display the contract-candidate values per player
  (salary proxy `kKhd`, status hints `uGEA`/`AEHM`/`yhnf`) labelled "unconfirmed
  unit", plus the no-contract baseline from `KdqM` to detect free agents
  (`dXSB=0` + baseline values). Once Q1's one in-game diff confirms `kKhd` tracks
  the in-game displayed salary, the read display becomes trustworthy.
- **Must wait (any write path):** writing salary/term/status requires Q1–Q3
  complete. In particular the **term field is not identified at all** (both
  candidates ruled out), so the wizard cannot write contract years yet, and
  NMC/two-way are unknown. Writing to bit-packed fields on an unconfirmed map is
  the classic save-corruption path — stay read-only until the protocol lands.

## Data policy compliance

- No EA data is committed: no save files, no ratings, no portraits, no scraped
  datasets. This document contains **structural metadata only** (table/field tags,
  offsets, bit widths, ranges) plus the small set of named anchor players with 3–4
  numeric field values each — the evidence format the plan allows.
- All evidence files live outside the repo (a local agent-runs folder, `issue-29\`:
  `anchors_rc{3,5,6,8}.txt`, `inv_{rc5_full,kdqm,eglu,steo,yuan,teix,oedn,xjgw,zbac}.txt`,
  `tag_resolve_rc5.txt`, `created_exp_rc5.txt`, `cross_slot.txt`, `round2_tags.txt`).
- The committed helper `scripts/dump_contract_fields.py` is read-only: it refuses
  `RosterCustom4`, copies the slot to a temp folder, never calls `save()`, and emits
  numeric field values only.
- Reproduce: `python scripts/dump_contract_fields.py <TEST slot folder> "<name>"`
  (or `--all-nhl` / `--created`) on RC5/RC6 after each in-game step of the protocol.
