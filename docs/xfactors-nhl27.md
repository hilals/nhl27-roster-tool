# NHL 27 X-Factors: how they are stored (spike)

Measured **2026-12-02** from read-only copies of `RosterCustom0` (unedited base roster) and
`RosterCustom1`, confirmed against in-game player cards (15 players, screenshots by the maintainer).
No slot was written. Ability names only: no EA descriptions, ratings or dumps (DATA_POLICY.md).

## TL;DR

- The older gold/silver columns are gone: `JGFa` (gold) and the silver slots `RRDb`, `ndGk`, `uSTl`, `sWCm`,
  `tPzs` no longer exist in any table.
- NHL 27 gives every player **up to 3 abilities**, each a **(code, level)** pair, stored in the
  rating tables (`dSvy` skaters, `mHuy` goalies).
- **Level** 1 = Specialist, 2 = All-Star, 3 = Elite. Confirmed in game.
- **Codes 1-26** are skater abilities, **27-31** goalie abilities. 28 of the 31 codes are confirmed
  in game (table below). Codes **11, 15, 21** are held by nobody in the base roster and stay unnamed.
- None of the 7 tables new in NHL 27 (`EhFx`, `Getv`, `dAiI`, `vmYG`, `mSNX`, `HCpY`, `DSch`) holds
  abilities; they carry coach/staff, draft and schedule-like data.

## Columns

| Slot | Code column (8 bits) | Level column (3 bits) | Skaters using it |
|------|------|------|------|
| 1st shown | `dimw` | `oxwo` | 513 |
| 2nd shown | `LFln` | `XBaQ` | 379 |
| 3rd shown | `nTld` | `iJzI` | 175 |

- A code and its level are always both 0 or both set (checked on all 7,510 skater rows).
- Skaters fill the slots in the order `dimw` → `LFln` → `nTld`: a player with one ability has it in
  `dimw`, with two in `dimw` + `LFln`.
- In the base roster the codes are ascending in that order for all 379 skaters with two or more
  abilities, and the game shows them in that order on the player card. The tool should write new
  sets the same way (sorted ascending, filled from `dimw`).
- Goalies (`mHuy`) only use `dimw` / `oxwo` (one ability). `LFln`, `XBaQ`, `nTld`, `iJzI` exist in
  `mHuy` but are 0 for every goalie.
- `YOte` (7 bits, new in `dSvy`) is 1 on every row; meaning unknown, not touched.
- The same columns also exist in `NXqo` and `GezY` (the duplicate rating tables) and are all 0 there.

The game does not seem to require sorted slots: after the maintainer edited Connor McDavid in game,
his codes were stored as `dimw`=10, `LFln`=2, `nTld`=1. Whether the card then shows them in slot or
code order was not checked.

## Codes

Confirmed = seen on an in-game card for a player whose save row holds that code, with the level
shown matching the level column. Every code below got the same name on every card it appeared on.

| Code | Ability | Confirmed on |
|-----:|---------|--------------|
| 1 | Wheels | Larkin |
| 2 | Elite Edges | Q. Hughes |
| 3 | Second Wind | Q. Hughes |
| 4 | Rocket | Bouchard |
| 5 | Quick Release | Pastrnak, Scheifele |
| 6 | One T | Pastrnak, Bouchard |
| 7 | Pressure+ | Werenski |
| 8 | Backhand Beauty | Crosby |
| 9 | Send It | Werenski, Q. Hughes, Bouchard |
| 10 | Tape To Tape | Werenski |
| 11 | *unknown (unused)* | |
| 12 | Ankle Breaker | Pastrnak |
| 13 | Big Rig | Scheifele |
| 14 | Unstoppable | Crosby |
| 15 | *unknown (unused)* | |
| 16 | Big Tipper | Crosby |
| 17 | Quick Draw | Larkin |
| 18 | Born Leader | Schenn, Larkin |
| 19 | Truculence | Schenn |
| 20 | Spark Plug | Schenn |
| 21 | *unknown (unused)* | |
| 22 | Hipster | Orlov |
| 23 | Stick 'Em Up | Slavin |
| 24 | Quick Pick | Slavin |
| 25 | No Contest | Scheifele |
| 26 | Warrior | Slavin, Orlov |
| 27 | Post To Post (goalie) | Shesterkin |
| 28 | Sponge (goalie) | Oettinger |
| 29 | Dialed In (goalie) | Hellebuyck |
| 30 | Show Stopper (goalie) | Vasilevskiy |
| 31 | Recharge (goalie) | Sorokin |

Levels seen in game: Specialist (Schenn 18/19, Larkin 18, Orlov 26), All-Star (Schenn 20,
Scheifele 5, Bouchard 6/9, Orlov 22, Shesterkin 27), Elite (all others).

## How the codes were found

1. Diffing two saves around an in-game edit showed `nTld` / `dimw` changing on McDavid's row.
2. Profiling the 7 new `dSvy` columns showed three code (0-26) + level (0-3) pairs with identical
   zero counts.
3. Matching 5,621 players by id and name against a save in the older gold/silver format gave a likely ability for
   most codes (e.g. 104 of 134 holders of code 10 had Tape To Tape). This was a lead only: it was
   wrong for code 5 (older Heatseeker, NHL 27 Quick Release) and code 26 (Ice Pack vs Warrior).
4. Fifteen players were picked so that together they hold every code used on an NHL club, and their
   cards were read in game.

## Not done yet (next steps)

- **Write test:** change one player's abilities with the tool on the test slot (RC1) and check the
  card in game, including a level change and a slot that goes from empty to set.
- **Codes 11, 15, 21:** name them only if a player with one turns up (e.g. after a roster update)
  or the in-game X-Factor glossary shows a code order. Until then the editor must not offer them.
- **Can a skater hold a goalie code (or the reverse)?** Not seen; the editor should not allow it.
- The X-Factor glossary in game lists every ability; reading its order could confirm whether the
  glossary order equals code order.
