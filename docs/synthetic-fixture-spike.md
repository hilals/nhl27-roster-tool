# Spike: synthetic save fixture and line round-trip tests

Issue #36 (plan item 35), Phase 1 of 2. This document only; no code changes.
Line references are to the state of `issue-01-tests` (2aebde2), 2026-11-05.

## What the fixture is — and is not

`tests/synthetic_db.py` (Phase 2) builds, in memory and deterministically, a tiny
EA-style TDB blob that `rostermod.DB(blob)` can parse, plus two fake NHL teams
with a few players each (fake ids 900001+, fake names). It needs **no files and
no EA data**: `edb.load_by_tag` reads everything, including each table's own
field list, from the blob itself (edb.py:33-39), so the synthetic tables may use
our own made-up bit layouts.

**The synthetic blob is for DB / lineup unit tests only. It is NOT a loadable
game save.** It has no chunk chain, no LZ4 frame, no metadata chunk, no
INDEX/NAME files (all of which `nhlsave.Roster` requires, nhlsave.py:196-207),
and several header bytes that the code never validates are zeroed (section c).
Never pass it to `nhlsave.Roster`, `Roster.save`, or the game.

## a. What `rostermod.DB(blob)` needs to construct

Container layout, all determined by code:

| region | bytes | written/read by |
|---|---|---|
| preamble | 0x000-0x013 | never read by code; only covered by the CRC at 0x14 (nhlsave.py:30) |
| header CRC | 0x014 | `crc32_msb(db[0:0x14])` (nhlsave.py:30) |
| table directory | 0x018-0x1b7 | exactly 52 entries of `<4sI` = 4cc tag + u32 offset (edb.py:22, 34; nhlsave.py:36) |
| directory CRC | 0x1b8 | `crc32_msb(db[0x18:0x1b8])` (nhlsave.py:31) |
| tables | 0x1b8 + off | one per directory entry, laid out as below |

Table header at `t` (edb.py:3-12, nhlsave.py:38-46):

| offset | size | meaning |
|---|---|---|
| t+0  | 4 | `crc` — read (edb.py:5), never computed or validated by code |
| t+4  | 4 | `ver` — read (edb.py:5), never used |
| t+8  | 4 | `rs` record size in bytes (edb.py:5) |
| t+12 | 4 | `cnt` — read (edb.py:5); only consumed as a "deleted record" bit index by `compute_table_crc_segment` (nhlsave.py:53-54), which runs only during real-save metadata CRCValue updates (nhlsave.py:73-85) |
| t+16 | 4 | never read by code |
| t+20 | 2 | `cap` — table length `T.n = T.cap` (edb.py:6, 25, 37) |
| t+22 | 2 | `rec_cnt` — read only via raw offset in nhlsave.py:52 |
| t+24 | 4 | never read by code |
| t+28 | 4 | `nf` number of fields (edb.py:7) |
| t+36 | 4 | header CRC = `crc32_msb(db[t+4:t+36])` (nhlsave.py:45); not validated on load |
| t+40 | 16·nf | field entries `<IIII>` = (type, bit offset, 4cc tag, width) (edb.py:10-11) |
| t+40+16·nf | rs·cap | records, little-endian bit order: bit 0 = LSB of record byte 0 (edb.py:16-19, rostermod.py:16-18, 20-25) |
| `end = rec0 + cap·rs` | 4 | trailing CRC = `crc32_msb(db[t+40:end])` (nhlsave.py:42, 46); not validated on load |

- `DB.__init__` looks up exactly three table tags: `ubPc`, `ZBac`, `eGlu`
  (rostermod.py:9). But `load_by_tag` (edb.py:33-39) constructs a `Table` for
  **all 52** directory entries, so the blob must carry 52 well-formed table
  headers. The other 49 are trivial filler tables (nf=0, cap=0, zeroed padding)
  with made-up 4cc tags that collide with no known tag.
- The CRC algorithm is fully specified in code: `crc32_msb`, MSB-first
  poly 0x04C11DB7, init 0xFFFFFFFF, no xorout (nhlsave.py:8-18). The builder
  reuses `nhlsave.update_tdb_crcs` (nhlsave.py:28-46) to fill every CRC field,
  so the blob's CRCs are exactly what the app writes on a real save.

## b. What `lineup.Team`, `read_lines`, `set_all` additionally need

Fields the code reads (all from the three tables above; no other table is
touched on this code path):

- `ubPc`: `wBIz` (rostermod.py:56), `dXSB` (rostermod.py:55; lineup.py:99),
  `dbBW` (rostermod.py:72 — only in `swap_players`; included anyway), `sVRt`
  (rostermod.py:70 — only in `swap_players`/`claim_empty_row`; included
  anyway), `TBmW` + `dXei` (rostermod.py:35-36 — only via `set_pstr`;
  included), first-name bytes 51-75 and last-name bytes 76-100 of each record
  (rostermod.py:28-30, 37-38). The synthetic record size is 104 bytes so both
  name regions fit; all declared bit fields live below byte 6, so a
  full-record rewrite by `DB.put` (rostermod.py:25) can never clobber names.
- `ZBac`: `ykFq` (owner wBIz) and `vfEq` (key) (rostermod.py:46) — the
  player→roster-row chain used by `roster_row` (rostermod.py:52-59).
- `eGlu`: `dXSB` (rostermod.py:59; lineup.py:21), `toWX` (lineup.py:21, 24 —
  a row counts when > 0), `XSWT` (rostermod.py:49), `sVRt` (included, see
  above), and **all 94 one-bit role tags from slotmap** (slotmap.py:7-50: the
  20 `MODES` entries, `G_TAGS` line 49, `OTHER_TAGS` line 50). They must
  resolve in `d.ef` exactly as the real-save check does
  (tests/test_real_save.py:38-45).
- **The dressed bit is positional.** `Team` takes the 67th one-bit field of the
  table's field list as the "on" flag: `self.on = self.bits[66]` (lineup.py:16).
  In a real save the dressed column's tag is not in slotmap and is unknown to
  us, so the synthetic table uses a made-up tag `TOnD` (absent from every
  known EA table) placed at one-bit index 66. The 94 role tags are ordered
  around it: the first 66 of the sequence
  `[tags of MODES in order] + list(G_TAGS) + list(OTHER_TAGS)` before it, the
  remaining 28 after it. The code never assumes *which* role tags sit at which
  one-bit positions, only that index 66 is the dressed column (lineup.py:16),
  so this ordering is legitimate test data, not a guess about EA's layout.

Fixture invariants the line round-trip depends on (per team, team0 = 0 and 1):
20 dressed rows + 2 scratch rows, one `eGlu` row per player (`toWX` = 1), each
row's `XSWT` → its `ZBac` row's `ykFq` → the player's `wBIz` (unique chain),
dressed rows `on` = 1, scratch rows `on` = 0 and no role bits. Every one of
the 94 role columns is held by exactly one of the 20 dressed rows (the same
well-formedness `_tag_rows` requires, lineup.py:87-94), dealt role-aware rather
than by plain round-robin:

- the 12 `EVF` tags go to dressed rows 0-11, the 6 `EVD` tags to rows 12-17,
  and the 2 `G_TAGS` to rows 18-19 (so the F / D / G players `read_lines`
  returns are 20 distinct players — `set_all` rejects a dressed list with
  duplicates at lineup.py:129);
- the remaining 74 role tags go round-robin (tag index j → row j % 20) over
  all 20 dressed rows.

A plain round-robin over all 94 tags would not do: `ALL_TAGS` (lineup.py:85)
puts `G_TAGS` at indices 85 and 86, so round-robin gives the goalie columns to
rows 5 and 6, which already hold forward slots; `read_lines` would then return
the same players in both `F` and `G`, and `set_all` would raise
(lineup.py:129).

### Proof that `m.summary` is never called on a clean round-trip

The test passes a stub model (`m.d` = the synthetic DB, `m.summary` = a
function that raises) so any regression that starts needing player ratings is
caught loudly.

- `read_lines`/`read_all` (lineup.py:114-118, 104-112) call only `Team`
  (lineup.py:14-16), `_tag_rows` (87-94) and `_who` (96-102); all of those use
  only `m.d`. `Team.pos` (lineup.py:30) and `column_stats` (lineup.py:72) are
  the only summary callers in the module outside `set_all`, and neither is on
  this path.
- Inside `set_all` (lineup.py:120-169) the only `m.summary` calls are
  lineup.py:160-162, in the `else` branch (159) of the `rest` loop (154-162).
  That branch runs only when, for some role nobody asked to change, the player
  who held it before (`old = who.get(old_row[t])`, lineup.py:156) is neither in
  `rowp` (the new 20 dressed players' rows, lineup.py:130-134) nor in `heir`
  (players leaving via an F/D/G tag, lineup.py:140-144).
- On a clean round-trip — the same 20 players in the same F/D/G slots as
  before — every role column is held by one of those 20 dressed rows (fixture
  invariant above), so `old in rowp` at lineup.py:157 for every `rest` tag,
  `new[t] = old`, and the `else` branch (with its summary calls at 160-162) is
  unreachable. `heir` is empty for the same reason.

## c. Is the container format fully determined by the code?

Fully determined for everything the code **reads or validates**: the directory
shape and size (edb.py:22, 34), the table header fields it unpacks (edb.py:5-7),
the field-entry format (edb.py:10-11), the record/bit order (edb.py:16-19,
rostermod.py:16-18), and all four CRC placements with the exact CRC algorithm
(nhlsave.py:13-18, 30-31, 45-46; the builder calls `update_tdb_crcs`,
nhlsave.py:28-46).

Bytes that are **not** determined by the code, listed explicitly (maintainer
decision 2026-11-05: zero all of them; the builder carries a comment pointing
at this section):

| range | read by | why zeroing is safe |
|---|---|---|
| db[0x000-0x013] | nothing | only covered by the 0x14 CRC (nhlsave.py:30); no code inspects the content |
| db[0x014-0x017] | n/a (computed) | `update_tdb_crcs` computes it from the zeroed preamble (nhlsave.py:30) |
| t+0 (`crc`) | read into `Table.crc` (edb.py:5); never validated, never written by `update_tdb_crcs` | no load path or test checks it |
| t+4 (`ver`) | read into `Table.ver` (edb.py:5); never used | same |
| t+12 (`cnt`) | read (edb.py:5); used only as the deleted-record bit index in `compute_table_crc_segment` (nhlsave.py:53-54) | that function only runs for real-save metadata chunks, which the synthetic blob has no part in |
| t+16-19, t+24-27 | nothing (gaps in the header) | never unpacked anywhere |
| one-bit field order | n/a — the table defines its own field list (edb.py:10-11) | in real saves EA's order is internal; the only code-visible fact is `bits[66]` = dressed column (lineup.py:16), which the builder satisfies by construction |
| dressed column's real tag | unknown (not in slotmap) | replaced by the made-up `TOnD` tag, a test constant |
| the 49 filler tables' tags | n/a — `DB` only looks up `ubPc`/`ZBac`/`eGlu` (rostermod.py:9) | made-up 4cc tags `ft00`-`ft48` that collide with no known tag |

None of these block Phase 2: every one is either builder-chosen or never
checked on the load path, and the blob stays clearly fake (see the note at the
top: not a loadable game save).

## d. Proposed builder API (Phase 2)

```python
# tests/synthetic_db.py
def make_synthetic_db() -> bytearray:
    """Deterministic, EA-data-free TDB blob for DB/lineup tests.

    Not a loadable game save (no chunks/LZ4/metadata/INDEX); see
    docs/synthetic-fixture-spike.md, sections (c) and the header note.
    Zeroed unvalidated bytes are listed in section (c) of that doc.
    """
```

- Layout: directory at 0x18, tables laid out sequentially from base 0x1b8 —
  `ubPc` (6 fields, rs 104, 44 records), `ZBac` (2 fields, rs 8, 44), `eGlu`
  (99 fields: 4 multi-bit + 95 one-bit, rs 18, 44), then 49 filler tables
  (nf=0, cap=0, rs 1). Blob is ~10 KB.
- `ubPc` field layout (bit offsets within the record, chosen so two fields
  straddle byte boundaries): `wBIz` 4/24 (starts mid-byte 0, ends mid-byte 3),
  `dXSB` 28/8 (straddles bytes 3/4), `dbBW` 36/8, `sVRt` 44/8, `TBmW` 52/2,
  `dXei` 54/1. Names: first at bytes 51-75, last at 76-100, NUL-padded.
- `eGlu`: `dXSB` 0/8, `toWX` 8/8, `XSWT` 16/24, `sVRt` 40/8; one-bit fields
  start at bit 48, one bit each, in the order fixed in section (b).
- `ZBac`: `ykFq` 0/24, `vfEq` 24/24.
- Data: two teams (team0 0 and 1, `dXSB`/`dbBW` = 1 and 2), 22 players each —
  ids 900001+, jerseys 1+, fake names ("Test…/Skater…"); 20 dressed rows per
  team holding all 94 role columns, dealt as in section (b): `EVF` tags to
  dressed rows 0-11, `EVD` to 12-17, `G_TAGS` to 18-19, the other 74
  round-robin over all 20; 2 scratch rows; 44 `ZBac` keys (ids 500001+)
  chained per the invariant in section (b). All values are fixed constants; no
  randomness, no time — rebuilding is byte-identical.
- Construction order: write directory + headers + zeroed records → build
  `rostermod.DB` on the blob and set field values with `DB.put` (guarantees
  the writer and reader agree on bit order) → write name strings →
  `nhlsave.update_tdb_crcs(blob)` fills every CRC field.
- Phase 2 tests (`tests/test_synthetic_db.py`, stub model with a raising
  `summary`): get/put round-trip on a byte-boundary-straddling field and a
  max-value field with neighbours unchanged; all slotmap tags resolve in the
  synthetic `eGlu` map; line round-trip (`read_lines` → `set_all` with the same
  lines → `eGlu` bytes identical). `tests/test_real_save.py` stays as is.
