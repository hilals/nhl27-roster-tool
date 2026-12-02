# What "offseason" means in this save — known / unknown split (issue #28, plan item 28)

Background for the Offseason wizard: what the game itself does and does not do
when a roster is loaded or played, so the wizard never assumes behaviour it
cannot prove. The split below is the working contract for issue #28: the
wizard's code relies only on the **Known** section; everything in **Unknown**
is an in-game verification item, not an assumption (docs/verification.md).

## Probe evidence

All probes were read-only measurements on **temp copies** of test slots; no
save was ever written and **RC4 (Main) was never opened**.

- **Table inventory (#29 spike, docs/contracts.md, 2026-11-07):** all 52
  tables of the save were inventoried. There is **no retirement field of any
  kind** and no dedicated contract table; per-player state lives in the `ubPc`
  player table (team `dXSB`, owner `dbBW`, position `gkKW`, birth year
  `qFnd`).
- **RC6 probe (read-only temp copy, issue #28 planning, November 2026):**
  - "Retired" players simply sit in the free agent pool
    (`dXSB=0`, `dbBW=0`). Nothing marks a player as retired.
  - The game **never culls by age on its own**: six NHL veterans aged 40+
    were still on rosters (some dressed).
  - **3,257 free agents still hold roster rows** — the unsigned/broken state
    persists in the save and the game does not repair it.
  - Records with `qFnd=0` (no stored birth year) exist in real saves —
    junk or legacy records the wizard must not age.
- **Roster convention (#51 spike, docs/lines-readability.md; registry in
  issue #12):** every team of the 14 leagues that own their data in the save
  has exactly 20 dressed rows = 18 skaters + 2 goalies. That is a property of
  the save layout, not a rule the game enforces: a short roster still loads.

## Known (the wizard relies on these)

1. **Retirement == the free agent pool.** There is no retirement state to
   write, so the wizard's step 2 "retires" a veteran by releasing him to the
   pool through the #13 move engine (his roster row goes to a same-position
   spare free agent, the engine's normal release backfill). A "retired"
   player is just a free agent with an old `qFnd`.
2. **Age is stored data, not game-computed.** The age a player shows is read
   from the stored birth year (`qFnd`); nothing in the save recomputes it, so
   the game will not age a roster by itself. Step 1 (age everyone) is the
   tool doing what the game never does. Records with no usable birth year are
   left alone and listed.
3. **The game does not fix broken roster states.** Free agents holding roster
   rows, on-team players without a row, and short dressed lines all persist
   (measured: 3,257 row-holding free agents in RC6). Steps 5 and 6 exist
   because nothing else will fix them; they only touch teams of leagues that
   carry #12 roster rules (the 14 own-held leagues).
4. **The 18 + 2 dressed layout is reproducible from the save.** Step 6 uses
   the #11 auto-fill repair (the same best-overall / by-position deal the
   lines editor's Auto-fill uses) to bring a team's dressed lineup to its
   league's measured rule.

## Unknown (not assumed — verify in game)

These are the behaviours the wizard's writes might interact with but that no
probe has settled. Each one is an in-game checklist item below, not code
behaviour.

1. **Does the game recompute anything from age?** No probe has watched a
   load or a game re-derive ratings, development or role from the stored
   birth year. The editor already assumes the game does not recalculate
   overall (GUI_README, player editor); an age-driven recalculation has never
   been observed. After step 1, check in game that an aged player's card
   looks sane (age moved, ratings as stored).
2. **What does the game do with a row held by a free agent?** The save
   tolerates it; after a step 5 save, check the affected team's lines screen
   in game: the row's former holder is gone, the backfill player is on the
   lines, and nothing crashed or re-formed behind our back.
3. **Does offline game simulation touch free agents?** The generated free
   agents (`KdqM`) share one "no contract" baseline; whether the game's
   simulation assigns contracts, auto-drafts or otherwise acts on human
   players we release into the pool is unmeasured. After a step 2/5 save,
   play a game and check the pool.
4. **Created draftees in game.** Step 3 creates players through the same
   #21-policy creation path as the syncs (policy ratings, no X-Factors,
   placeholder portrait). Their in-game behaviour is the #21/#33
   spot-check: they appear on their drafting team's roster (after step 4)
   with the policy overall.
5. **A short team before step 6.** If a 17-skater team is loaded without the
   wizard fixing it, the game loads it (no rule enforcement at load) — what
   its lines screen shows in that state has not been measured. The wizard's
   step 6 removes the case rather than depending on the game's answer.

## In-game verification (wizard-specific, on RC5/RC6 — never RC4)

On top of the standard checklist in docs/verification.md (roster loads,
lines show after edit, changes persist after a game), one row per step the
user actually applied:

- **Step 1 (age):** one hand-checked player's card shows age +N and the
  stored overall unchanged.
- **Step 2 (retire):** a released veteran appears in the free agent pool in
  game; his old club's lines show the backfill player.
- **Step 3 (draft):** a created draftee appears with a placeholder portrait
  and the policy overall.
- **Step 4 (assign):** a draftee is on his drafting team's roster in game.
- **Step 5 (unsigned):** the dropped player is a free agent in game; the
  backfilled row shows the spare.
- **Step 6 (fill):** the re-dealt team shows 18 skaters + 2 goalies on its
  lines screen.

Record the results in the docs/verification.md results log (slot, tool
commit, game build); file a bug for any step whose in-game result differs
from the wizard's preview.
