# NHL 27 (PS5) save slots and `sce_sys/param.bin`

Measured **2026-12-02** by comparing the `sce_sys` folders of `RosterCustom0`, `RosterCustom1`,
`RosterCustom2` and `Profile0` under `Faceoff-v0.40.0\_SaveData\PPSA34063` (read only).

## What a slot folder holds

| File | Content |
|------|---------|
| `DATA`, `INDEX` | The save container (same format as NHL 24, read by `tool/nhlsave.py`). `INDEX` names the slot (`RosterCustomN`). |
| `NAME` | The slot name, e.g. `RosterCustom1` (13 bytes, no terminator). |
| `sce_sys/param.bin` | 1,328 bytes of text the game shows for the slot (below). |
| `sce_sys/blocks.bin` | 8 bytes, identical in every slot. |

NHL 24 (PS4) had `sce_sys/param.sfo` instead, which also held the slot directory name
(`SAVEDATA_DIRECTORY`); the tool patched it when copying a roster to another slot.

## `param.bin`

Only three fixed text fields differ between slots; every other byte is the same:

| Offset | Field | RosterCustom0 | RosterCustom1 | RosterCustom2 |
|-------:|-------|---------------|---------------|---------------|
| `0x00` | title | Custom Roster 1 | Custom Roster 2 | Custom Roster 3 |
| `0x80` | subtitle | Custom Roster | Custom Roster 2 | Custom Roster |
| `0x100` | detail | Custom Roster | Custom Roster Save | Custom Roster |

There is no slot directory name, no size and no checksum of `DATA` in it. Evidence that the game
does not check it against the data: every save the tool wrote (in place) changed `DATA` and
`INDEX` without touching `param.bin`, and the game loaded each of them. The game also rewrites
`param.bin` on its own (RosterCustom1's changed when the game opened it, with no `DATA` change).

## What the tool does

- **Save in place:** writes `DATA`, `INDEX`, `NAME`; `sce_sys` is left alone.
- **Copy into another existing slot:** writes `DATA`, an `INDEX` and `NAME` renamed to the target
  slot, and keeps the **target's own** `sce_sys`, so the game still shows the target's title.
- **Refused:** copying into a slot the game has not created yet (no `param.bin` of its own; save a
  roster to that slot in NHL 27 once first), and changing a slot's title.
