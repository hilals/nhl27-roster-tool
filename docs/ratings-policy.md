# Ratings policy for players the sync adds or changes (issue #21)

Status: **proposal, awaiting maintainer sign-off** (written 2026-11-08 on branch
`issue-21-ratings-policy`, main @ 9eafcdc). This is a decision document only — no code
changes. After approval it is implemented as `tool/ratings_policy.py` (a small, pure
module) before issue #19 (AHL sync) lands.

## 1. The question

When a real prospect / AHL player is missing from the game, what overall / attribute
values do we give him — without copying EA data? And when the sync changes a player who
**already exists** in the save, may it touch his ratings at all?

## 2. What the code actually does today (facts, main @ 9eafcdc)

- **No sync source publishes ratings.** The Daily Faceoff pages publish lines, not stats
  (`DailyFaceoffSource.capabilities['stats'] = False`); the static AHL file is
  `name|pos|dob` only. `SrcPlayer.ratings` exists in the source interface (#17) but is
  empty for every source — so the policy is really about **defaults**, plus reserving the
  hook for a future source that publishes stats.
- **Existing players, GUI:** the DFO sync apply (`dfo_apply`) only rewrites line slots —
  ratings are never touched. The player editor keeps a player's stored overall and moves
  it only by the change in our derived value (`ovr_calc.apply_delta`, decision 2026-11-05).
- **Existing players, CLI:** `sync.py` refreshes matched players' ratings to the values in
  the user's **local, never-committed** `data/ea300.txt` / `data/nhlratings.txt`
  (`ratings.update_ratings`) — but only when those files exist; `--no-ratings` opts out.
  Without the files this step is a no-op.
- **New players, GUI** (`create_missing`): overall from the local EA table if present,
  else a depth default (F 68 / D 66 / G 66); role from `_guess_role`; potential from age
  (≤22 HIGH, ≤26 MED, else LOW); attributes = a same-position template's shape
  (`AHL pick_template`) shifted uniformly so the card lands on the target overall; the new
  player has **no X-Factors** (creation zeros the ability slots). Goalies via
  `GoalieMaker`.
- **New players, CLI** (`newplayers.create_players_v2`): a template row is copied at the
  percentile of `estimate_ovr` — the local EA overall if available, else an age default
  (66 / 68 / 70 for ≤20 / ≤22 / older, NHL-27 scale); X-Factors zeroed. Goalie creation is
  not implemented in the CLI path (players are skipped with a log line).
- **Journal / undo (#23, on main):** every state-changing operation is one journal entry;
  a sync apply is one entry the user can review in the "Review changes" drawer before
  Save. **Player creation is structural** (new rows were appended to the tables): such an
  entry cannot be undone — the UI says "new rows were added, so this cannot be undone
  (Discard clears it)". Nothing is written to disk until Save, and Save makes a
  `RosterBackups` copy first.
- **Data policy:** EA rating files are denylisted from the repo — they are local-only user
  data. Our own formulas (the `ovr_calc` weights, the tables below) are committable. A
  user-provided ratings CSV is the user's own data: usable locally, never committed and
  never part of a share-export package.

## 3. Part A — players who already exist in the save

| Option | What the user sees | Risk to a hand-tuned roster | Journal / undo (#23) | In-game check (#33) |
|---|---|---|---|---|
| (a) **Keep**: sync writes name / club / roster row / lines / number only, never ratings | Rosters and lines update; every card the user tuned stays exactly as tuned | None — the dangerous case (a "sync" that quietly re-rolls a custom card) cannot happen | Sync apply = one undoable entry (moves/lines); created players inside it are structural (Discard clears them) | Spot-check that a pre-sync tuned card is unchanged in game (easy: compare against the pre-sync values) |
| (b) **Overwrite**: matched players take the source's / EA's ratings | After every sync, all cards snap to the source's numbers | High: the maintainer's own workflow already carries manual overrides (e.g. a user-set 83 for a player the tables would rate differently); a re-sync destroys them and the user only notices in game | Rating writes are ordinary undoable entries, but the user must remember to undo **before** Save; once saved, only the `RosterBackups` copy helps | Verification cannot distinguish "user wanted this" from "sync clobbered this" — the whole point of a curated save is invisible |
| (c) Source wins for new players only, existing untouched | Same as (a) for existing players; new players get source/EA numbers where the source has them | Same as (a); no clobbering of existing cards | Same as (a); plus the created-player structural caveat | Same as (a) plus a check that created cards show the intended overall in game |
| (d) Per-league / per-attribute policy for existing players | e.g. "never touch NHL cards, refresh AHL cards" | Reduces (b)'s blast radius but still overwrites something the user may have tuned, in a league that is the *reason* the user runs the sync (AHL); more settings to explain | More per-player entries in the journal to review | The checklist grows a per-league variant for no current source that actually publishes ratings (see §2: **no source publishes ratings today**, so (d) has nothing to write) |

**Recommendation: (a) Keep — with an opt-in tick.** Sync never rewrites the ratings of a
player who already exists; the only fields it writes for matched players are team, roster
row, line slots and jersey number. The issue's "unless the user ticks it" becomes an
**off-by-default** "also refresh ratings from source" checkbox on the sync apply screen:
today it is a no-op (no source publishes ratings) and it only becomes live when a
stats-capable source ships or the user's local EA tables are present. Consequences to
accept:

- The CLI's `sync.py` ratings-refresh step (which overwrites by default today when the
  local EA files exist) becomes **opt-in** — users who want their cards refreshed to EA's
  current numbers run the existing standalone tool `tool/apply_nhlratings.py <slot>`
  instead. This is a behaviour change for CLI users; it makes the CLI match the GUI, which
  already never rewrites ratings in a sync.
- Re-running the sync after the user hand-edits a created player is safe: on the second
  run the player now matches by name, is treated as an existing player, and gets Part A
  treatment (move/lines only, ratings untouched).

## 4. Part B — players the sync creates (missing from the game)

The issue's four options:

1. **Template by age + position + league tier** (our own formula, documented). This is
   essentially what the GUI already does (depth defaults + template + shift), generalized
   per league. Cheap, deterministic, committable, no data source needed.
2. **Derive from public stats** (points/game, save %) with a transparent formula.
   Attractive, but **no current source publishes stats** (DFO: lines only; AHL file:
   name/pos/DOB), and a stats feed is itself a legal-review item (cf. #18 for the AHL
   source). This is a *future* capability, not a default.
3. **User-provided CSV only.** New players get a card only when the user gives a rating;
   everyone else is left unmatched "for manual action". Most conservative, but it defeats
   #19's goal — the whole point of AHL sync is that adding the missing 300+ minor-league
   players is automatic, not a hand-entered CSV per sync.
4. **Mix: formula default, overrides on top.** Formula covers everyone; explicit data wins
   for the players the user (or a future source) has numbers for.

**Recommendation: option 4.**

### The formula (v1, our own — all constants are starting values, see §6)

```
overall = LEAGUE_BASE[league][group] + AGE_ADJ[age]     (clamped 40..99)

LEAGUE_BASE = {
    'nhl':   {'F': 70, 'D': 68, 'G': 68},
    'ahl':   {'F': 62, 'D': 60, 'G': 62},
    'other': {'F': 58, 'D': 56, 'G': 58},   # ECHL, CHL, European, national (see docs/leagues.md)
}
AGE_ADJ = {age <= 18: -6, 19-20: -3, 21-26: 0, 27-29: -2, age >= 30: -4}
```

- **Role:** the existing `_guess_role(group, pos, overall)` (skater 2/3/4/5, goalie
  2/3/4/5 by overall band). No new table.
- **Potential:** the existing age rule — HIGH ≤22, MED ≤26, else LOW.
- **Attributes:** no new attribute formula. The existing create mechanism copies a
  same-position template (`AHL pick_template(pos, ovr)` / `GoalieMaker.template(ovr)`) and
  shifts every attribute uniformly by `target − card overall`, so the card lands exactly
  on the policy overall. Because the stored overall then matches our `ovr_calc` derived
  overall (typical error ≈1 point), the editor's soft/loud "overall vs attributes"
  warnings stay quiet on created players.
- **X-Factors:** created players get **none** (creation already zeros the ability slots).
  The user adds them per player in the editor when he wants to — a sync cannot know them.
- **Goalies:** same table via the `G` column; the GUI path already creates goalies
  (`GoalieMaker`). The CLI path currently skips goalies — #19 must use the GUI creation
  path (or extend `create_players_v2`) because AHL teams need two of them.

### Overrides (explicit data beats the formula; all local-only, never committed)

Priority, highest first:

1. **User CSV** — `data/ratings_override.csv`, one row per player,
   `Full Name|ovr[,role][,pot]` (name matched with the shared matcher, DOB tie-break
   where the file has one). The user's own numbers; added to the `check_data_hygiene`
   denylist so it can never be committed or shipped in a share-export package.
2. **Source ratings** — `SrcPlayer.ratings` (e.g. `{'ovr': 78}`): reserved hook; no
   source fills it today, the policy simply consumes it when one does (a future
   stats-capable source is the natural producer).
3. **Local EA tables** — `data/ea300.txt` / `data/nhlratings.txt`, if the user has them
   on their machine (existing `create_missing` behaviour, unchanged).
4. **The formula above.**

### Worked examples (made-up players)

| Player | Path | Result |
|---|---|---|
| Casey Moreau, RW, 19, Hartford (AHL) — no override data | formula: 62 (ahl F) + (−3, age 19) | ovr **59**, role 5 (depth), potential HIGH, no X-Factor; attributes from an AHL forward template shifted to 59 |
| Piotr Zielinski, G, 24, Chicago affiliate (AHL) | formula: 62 (ahl G) + 0 | ovr **62**, role 5, potential MED (24 ≤ 26), goalie template shifted to 62 |
| Aiden Kowalski, C, 20, Toronto (NHL) — user has him in `ratings_override.csv` as `Aiden Kowalski\|74` | CSV override | ovr **74**, role 4, potential HIGH; the formula (70 − 3 = 67) is not used |
| Dmitri Volkov, D, 22, Montreal (NHL) — in the user's local `ea300.txt` as 78 | local EA table | ovr **78**, role 3 (defence ≥78 band), potential HIGH, attributes shifted to 78 |

Note the asymmetry that is deliberate: a 19-year-old in Hartford is built ~10 points below
the same 19-year-old in Toronto, because the game's depth scale differs per league. That
is what makes a synced AHL roster look right instead of turning every AHL club into an
NHL roster in disguise.

## 5. Interaction with journal/undo (#23) and in-game verification (#33)

**Journal.**
- Part A (keep): a sync apply is one journal entry containing moves/lines; it is fully
  undoable, and because no rating field of an existing player is written, there is nothing
  rating-wise to revert.
- Part B: the created players make the same entry **structural** — undo is disabled for it
  ("new rows were added … Discard clears it"). The safety net is the review-then-save
  order: the user sees every created player in the Review-changes drawer **before** Save,
  can discard the whole entry, or save (which auto-backs up to `RosterBackups` first) and
  fix individual cards afterwards in the editor.
- If the opt-in "refresh ratings" tick is used (future), those are ordinary rating writes
  — separate, undoable, per-player visible entries, same as any editor edit.

**In-game verification.** The existing checklist (`docs/verification.md`) already covers
"new player appears with placeholder portrait, name/number/position correct" and roster
load. The policy adds one spot-check step to the release run (on RC5/RC6, never RC4):

1. Open the in-game player cards of 2–3 **created** players (one NHL, one AHL): the
   displayed overall should be the policy target (the game shows the stored overall;
   stored ≈ derived to ~1 point by construction).
2. Open the card of one **hand-tuned existing** player chosen before the sync: in game it
   must still show the pre-sync overall/attributes (proof of Part A).
3. If the created minor-league players look systematically off-scale next to their
   in-game teammates, adjust the `LEAGUE_BASE` constants in `tool/ratings_policy.py` and
   re-run. The constants are a single documented table exactly for this; this step is what
   turns v1 starting values into validated ones.

Record a row in the checklist's results log as usual.

## 6. What this means for issue #19 (AHL sync) and the source interface

- #19's apply path calls the policy for every `Change` of kind `add`:
  `ratings_policy.for_new_player(src_player, league, model) -> {ovr, role, pot}` (no
  X-Factors), then reuses the **existing** creation machinery (`ops.players.create` /
  `create_free_agent`, `GoalieMaker` in the GUI; `newplayers.add_skater` / `add_goalie`
  in the CLI). No new save-field knowledge is introduced — overall/attributes go through
  `model.edit` exactly as today.
- `SrcPlayer.ratings` is the only source-interface surface this policy depends on; #19
  needs **no change** to the #17 interface. The static AHL source (rosters only) exercises
  the formula path; a future stats-capable source exercises the override path.
- The formula applies **only at creation time**. A player created in run N is matched by
  name in run N+1 and falls under Part A — the policy will never re-normalize a card the
  user subsequently tuned. This is what makes #19's idempotency criterion ("re-running
  immediately yields an empty change set") compatible with Part A.
- Goalie gap: CLI player creation skips goalies; #19 must route created AHL goalies
  through the GUI creation path or extend `create_players_v2`. The policy's `G` column
  covers the ratings either way.
- Open follow-up (not part of #21): if a stats feed is ever approved (cf. #18's legal
  review pattern), option 2's "derive from public stats" formula belongs in that source
  plugin and feeds `SrcPlayer.ratings` — the policy consumes it without changes.

## 7. Decision requested from the maintainer

Recommendation: **Part A = keep (a)** + **Part B = mix (4)** as detailed above.

Hilal, please pick/confirm:

1. **Part A:** agree that sync never rewrites ratings of existing players (opt-in tick
   off by default, no-op until a ratings-capable source exists)?
2. **Part A / CLI:** OK to make `sync.py`'s ratings-refresh step opt-in (CLI users who
   want EA numbers run `apply_nhlratings.py` explicitly)? This changes CLI behaviour.
3. **Part B:** approve the v1 formula (league table + age adjustment) as *starting
   values* to be calibrated by the first RC5/RC6 in-game run, or set the constants
   yourself now?
4. **Overrides:** approve the CSV format/location (`data/ratings_override.csv`,
   local-only, denylisted) and the priority order CSV > source ratings > local EA tables
   > formula?
5. **Sign-off:** record it on issue #21 — the acceptance criterion is that no code
   (`tool/ratings_policy.py`) is merged before it.
