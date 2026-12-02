# NHL 24 Custom Roster Investigation: Complete Findings, Step-by-Step Progress, and Fix

This document records the complete investigation process, every measurement performed across the emulator source (`C:\nhl24build\src`), the save files (`RosterCustom0..9` and `RosterBackups\*.bak`), EA's TDB library (`tdbaccess.dll`), and the game binary (`D:\Games\NHL 24\game-UPDATE\eboot.bin`), followed by the exact root cause and the code changes applied to `D:\Games\NHL 24\RosterTool\tool`.

Every statement below explicitly distinguishes between **measured facts** and **hypotheses**.

---

## Part 1: Step-by-Step Investigation Progress

### Step 1 — Emulator Source Code Audit (`C:\nhl24build\src`)
- **Goal**: Check whether the shadPS4 fork (`C:\nhl24build\src`) partially reads, caches, or replaces save files based on file size, modification time (`mtime`), or content.
- **Files Inspected**:
  - [`savedata.cpp`](file:///c:/nhl24build/src/src/core/libraries/save_data/savedata.cpp)
  - [`save_instance.cpp`](file:///c:/nhl24build/src/src/core/libraries/save_data/save_instance.cpp)
  - [`save_backup.cpp`](file:///c:/nhl24build/src/src/core/libraries/save_data/save_backup.cpp)
  - [`fs.cpp`](file:///c:/nhl24build/src/src/core/libraries/filesystem/fs.cpp)
- **Measured Findings**:
  1. **Direct Host Passthrough (`save_instance.cpp:113-147`)**: `SaveInstance::SetupAndMount` mounts `D:\Games\NHL 24\user\home\1000\savedata\CUSA37933\<dirName>` directly to `/savedata0` via `HostFsBackend`. All `sceKernelOpen` / `sceKernelRead` / `sceKernelPread` calls read directly from the host Windows file with no caching layer, no size truncation, and no `mtime` checks.
  2. **Backup Restore Condition (`save_backup.cpp` & `save_instance.cpp:94-109`)**: When `sceSaveDataUmountWithBackup` is called, shadPS4 copies the slot into a `sce_backup` subdirectory inside the slot folder. On subsequent mounts, shadPS4 only restores from `sce_backup` if `sce_sys/corrupted` exists or `sce_sys/param.sfo` fails to open. We checked all `RosterCustom0..9` folders: none contain `sce_backup` or `sce_sys/corrupted`.
  3. **Directory Search (`savedata.cpp:806-813`)**: `sceSaveDataDirNameSearch` iterates over all folders in `savedata/CUSA37933` that do not start with `sce_` and contain `sce_sys/param.sfo`. Keeping backups in `D:\Games\NHL 24\RosterBackups` (outside `savedata/CUSA37933`) prevents the game from enumerating backup folders.
- **Conclusion from Step 1**: The emulator is 100% transparent. The behavior is entirely inside NHL 24's database/roster loader.

---

### Step 2 — Unpacking `RosterCustom7` (Multi-Extent `INDEX`) and Diffing All 52 Tables Across All Saves
- **Goal**: Understand why `RosterCustom7` (saved by the game itself after loading the user's working "trades + lines" build) had a `384`-byte `INDEX` and stopped after 141 LZ4 blocks in `nhlsave.py`, and measure what the game actually held in memory when it saved `RosterCustom7`.
- **Measured Findings on `INDEX` and `DATA` in `RosterCustom7`**:
  - A normal 4-chunk `INDEX` is `320` bytes (`4 * 0x50`), where each entry has a 48-byte header (`32` bytes of name/hash + `uint64 num_extents = 1` at `+32` + `uint64 total_size` at `+40`) followed by `num_extents` (`1`) 32-byte extent descriptor (`start`, `end`, `0`, `0`).
  - When the game re-saved `RosterCustom7`, it wrote Chunk 1 (the compressed DB) and Chunk 2 across **2 non-contiguous extents** (`num_extents = 2`), expanding those two `INDEX` entries from `0x50` (80) bytes to `0x70` (112) bytes (`320 + 32 + 32 = 384` bytes total):
    - **Chunk 1 Extent 0**: `DATA[36 : 2003069]` (payload at `DATA[52 : 2003069]`, containing the first 141 LZ4 blocks).
    - **Chunk 3** (`88` bytes) and **Chunk 2 Extent 0** (`156` bytes) were placed in the middle at `DATA[2003069 : 2003313]`!
    - **Chunk 1 Extent 1**: `DATA[2003313 : 2004513]` (`1,200` bytes, containing the 142nd LZ4 block + `00 00 00 00` end mark + `xxh32` + uncompressed size `9,272,746`).
  - Once we concatenated `DATA[52:2003069] + DATA[2003313:2004513]`, `RosterCustom7` decompressed cleanly to all `9,272,746` bytes with a matching `xxh32` checksum!
- **Measured Table-by-Table Diff of `RosterCustom7` vs `RosterCustom3` (Base) and `RosterCustom0` (Default Roster)**:
  - Comparing all 52 tables of `RosterCustom7` against `RosterCustom3` (base), `RosterCustom0` (default), and the tool's output revealed a critical surprise:
    1. **`eGlu` (Team Roster Rows / Line Slots)**: `RosterCustom7` **retained all 284 edited rows** from the tool (trades, line slots, jersey numbers)!
    2. **`dSvy` (Skater Ratings)**: `RosterCustom7` was **100% identical to `RosterCustom3`** (since `dSvy` was not edited in the trades-only build).
    3. **`ubPc` (Players)**: `RosterCustom7` was **100% identical to `RosterCustom0` (the default roster)**! Not only were all 238 of the tool's `ubPc` player team/jersey edits missing from `RosterCustom7`, **even `RosterCustom3`'s own base edits in `ubPc` (Connor McDavid `sVRt=12`, Ryan Nugent-Hopkins `dXSB=23`) had reverted to `RosterCustom0` (`sVRt=97`, `dXSB=12`)**!
  - **Why trades and jersey numbers still showed up in-game in the trades-only build**:
    - Because `sync.py` writes team membership (`XSWT`), line flags, and jersey numbers (`sVRt`) into **`eGlu`**, and the game's *Edit Lines* / *View Lines* UI reads team rosters and jersey numbers from `eGlu`!
    - Meanwhile, player names (`HdeP` at byte 51, `QbMR` at byte 76) live in **`ubPc`**, which had been completely rejected/skipped and left at `RosterCustom0` even in the "working" trades-only build!

---

### Step 3 — Discovering the Off-by-4 Table Alignment and Per-Table Trailing CRC-32 (`db[T.end : T.end+4]`)
- **Goal**: Why did the game accept `eGlu` in the trades-only build, reject `ubPc` in the trades-only build, and reject *both* `eGlu` and `ubPc` whenever `dSvy` was edited?
- **Measured Table Directory Order**:
  - We inspected the 52-entry table directory (`db[0x18 : 0x1b8]`) in `RosterCustom3` (the base save used by the tool):
    - Entry `0`: `xjgw` (offset `0`)
    - Entry `1`: `hHbv` (offset `67,672`)
    - Entry `2`: `EeYo` (offset `783,904`)
    - **Entry `3`: `dSvy` (offset `823,800`)**
    - **Entry `4`: `eGlu` (offset `1,839,072`)**
    - Entry `5`: `ZBac` (offset `2,221,328`)
    - **Entry `6`: `ubPc` (offset `2,363,544`)**
    - Entry `7`: `mHuy` (offset `4,759,008`)
  - Notice the exact order in `RosterCustom3`: **`dSvy` (`[3]`) $\to$ `eGlu` (`[4]`) $\to$ `ZBac` (`[5]`) $\to$ `ubPc` (`[6]`)**!
- **Measured Binary Layout & Off-by-4 Discovery**:
  - In `edb.py`, `load_by_tag` used `base = 0x1b8` and assumed Table $i$ started at `T.t = 0x1b8 + o_i`, with `s.crc` at `db[T.t : T.t+4]`.
  - However, when we diffed `RosterCustom4` (modified by the tool) against `RosterCustom3` after opening `RosterCustom4`'s database in EA's `tdbaccess.dll` and calling `TDBSave()`, `tdbaccess.dll` changed **only 12 bytes** in the entire 9.27 MB file:
    - 4 bytes at `1,839,512` (`T['dSvy'].end`, which `edb.py` thought was `T['eGlu'].crc`!)
    - 4 bytes at `2,221,768` (`T['eGlu'].end`, which `edb.py` thought was `T['ZBac'].crc`!)
    - 4 bytes at `4,759,448` (`T['ubPc'].end`, which `edb.py` thought was `T['mHuy'].crc`!)
  - **Measured TDB Layout**:
    - `db[0x00 : 0x14]`: 20-byte DB header (`44 42 00 08 ...`).
    - `db[0x14 : 0x18]`: 4-byte CRC-32 of `db[0x00 : 0x14]`.
    - `db[0x18 : 0x1b8]`: 52-entry table directory (`52 * 8 = 416` bytes).
    - **`db[0x1b8 : 0x1bc]`**: **4-byte CRC-32 of `db[0x18 : 0x1b8]` (the table directory)!**
    - Every table $i$ actually starts at **`0x1bc + o_i` (`T.t + 4`)**:
      - `db[T.t+4 : T.t+36]`: 32-byte table header (`ver`, `rs`, `del_bit`, `0`, `cap | (rec_cnt << 16)`, `0xffff0000`, `nf`, `0`).
      - `db[T.t+36 : T.t+40]`: 4-byte CRC-32 of `db[T.t+4 : T.t+36]`.
      - `db[T.t+40 : T.rec0]`: `nf * 16` bytes of field descriptors.
      - `db[T.rec0 : T.end]`: `cap * rs` bytes of records (`T.end = T.rec0 + cap * rs`).
      - **`db[T.end : T.end+4]`**: **4-byte trailing CRC-32 of `db[T.t+40 : T.end]` (the table's field descriptors + record buffer)!**
    - After the 52nd table's trailing CRC (`db[9272724 : 9272728]`), the remaining 18 bytes (`db[9272728 : 9272746]`) are an 18-byte save-stream footer containing the TDB byte length `0x008d7d98` (`9,272,728`).

---

### Step 4 — Disassembling `eboot.bin` to Prove How NHL 24 Loads Custom Rosters and Checks CRCs
- **Goal**: Confirm the exact code path in `D:\Games\NHL 24\game-UPDATE\eboot.bin` when loading a Custom Roster and when computing `CRCValue`.
- **Measured Code Path in `eboot.bin` (`file_offset = vaddr + 0x51d80`)**:
  1. **`ActiveRosterSet` (`vaddr 0x36b75d0`)**:
     - At `0x36b772d`: Calls `0x4fe0e50` for savegroup `'rosters'` (`0x7d261d7a`), which loads the on-disc default `nhl_game.db` into the in-memory database first.
     - At `0x36b7764`: Calls `0x674bc30`, then at `0x36b777d` calls **`0x6744380` (`TDBDatabase::Load`)** to stream the Custom Roster's `.db` on top of the in-memory database.
  2. **`TDBDatabase::Load` (`0x6744380` $\to$ `0x674ec70`)**:
     - `0x674ec70` verifies the 20-byte DB header + CRC (`0x674ed1e`) and the 52-entry table directory + CRC (`0x674ee6c`).
     - Then, in a loop from `rdi = 0` to `51` (`0x674f07e .. 0x674f2bb`), it loads each table $i$ in directory order:
       - Reads and verifies the 32-byte table header + 4-byte header CRC (`0x674f100`).
       - Calls `0x6750020` (`0x674f30c` / `0x674f402`), which reads the field descriptors and record bytes **directly into the in-memory table buffer** while accumulating the running MSB-first CRC-32 (`0x674f560`) in `[rbp - 0x28c]`.
       - At the end of Table $i$ (`0x674f4ab`), reads the 4-byte trailing CRC from the stream into `[rbp - 0x298]` and compares it to `[rbp - 0x28c]` (`0x674f4ea: cmp ecx, [rbp - 0x28c]`).
       - If they do not match, it sets `r13d = 0x2b` (`43`, `0x674f4f0: mov ecx, 0x2b; cmovne eax, ecx; mov r13d, eax`) and jumps to `0x674f2a8`:
         ```
         0x674f2a8: test r13d, r13d
         0x674f2af: jne  0x674f533   ; <-- ABORTS THE ENTIRE 52-TABLE LOAD LOOP!
         ```
     - Crucially, the caller `0x6744380` (`0x674445c: call 0x674ec70`) **ignores the return value `eax`** of `0x674ec70` and proceeds to rebuild table indexes (`0x6743090`) and finish loading the roster!
  3. **How This Explains Every Single Test Result in Your Table**:
     - Because `0x6750020` streams Table $i$'s records into the in-memory table *before* `0x674f4ea` checks Table $i$'s trailing 4-byte CRC at the end of Table $i$:
       - **When `dSvy` (`[3]`) is modified (without updating trailing CRCs)**:
         - Tables `[0] xjgw`, `[1] hHbv`, `[2] EeYo` load and pass CRC.
         - Table `[3] dSvy` is copied into memory (so McDavid's `+20` ratings are now in memory!), then `dSvy`'s trailing CRC fails at `0x674f4ea` and **aborts the loop at index 3**.
         - Tables `[4] eGlu` and `[6] ubPc` are **never read** from the custom save—they remain at the on-disc default `nhl_game.db` loaded by `0x4fe0e50`!
       - **When `eGlu` (`[4]`) and `ubPc` (`[6]`) are modified, and `dSvy` (`[3]`) is untouched (without updating trailing CRCs)**:
         - Tables `[0..3]` (including `dSvy`) load and pass CRC.
         - Table `[4] eGlu` is copied into memory (so all 284 team/line/jersey edits in `eGlu` are now in memory!), then `eGlu`'s trailing CRC fails at `0x674f4ea` and **aborts the loop at index 4**.
         - Table `[6] ubPc` is **never read** from the custom save—it remains at the on-disc default `nhl_game.db`!

---

## Part 2: Exact Checksum Algorithms (Measured & Verified)

### 2.1. TDB Internal CRC-32 (`0x674f560` / `0x6754e60`)
Normal (MSB-first) CRC-32 with polynomial `0x04C11DB7`, `init = 0xFFFFFFFF`, `xorout = 0`:

```python
CRC_TAB = []
for _i in range(256):
    _c = _i << 24
    for _ in range(8):
        _c = ((_c << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if (_c & 0x80000000) else (_c << 1) & 0xFFFFFFFF
    CRC_TAB.append(_c)

def crc32_msb(data, init=0xFFFFFFFF):
    c = init
    for b in data:
        c = ((c << 8) & 0xFFFFFFFF) ^ CRC_TAB[((c >> 24) ^ b) & 0xFF]
    return c
```

### 2.2. Metadata `CRCValue` (`0x8172030` $\to$ `0x6755220` $\to$ `0x67554c0`)
- Each of the 9 segments in `CRCValue` is a 6-character base-62 string (`0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz`) encoding a `uint32` (`v % 62` from right to left).
- For any table `T`, `0x67554c0` computes its `uint32` hash as follows:
  1. Read `rec_cnt = struct.unpack_from('<H', db, T.t + 22)[0]` (active record count, not capacity `T.n`).
  2. For each record `r` in `0 .. rec_cnt - 1`:
     - Skip if deleted-record bit `del_bit = T.cnt` (`rs * 8 - 1`) is `1`.
     - Compute `row_crc = crc32_msb(db[off : off + rs], 0xFFFFFFFF)`.
  3. Sort `row_crcs` in ascending unsigned 32-bit order (`0x6755120`).
  4. Pack as little-endian `uint32`s (`packed = struct.pack(f'<{len(row_crcs)}I', *row_crcs)`) and return `crc32_msb(packed, 0xFFFFFFFF)`.
- **Segments `1..8`** correspond to:
  `seg[1] = mHuy`, `seg[2] = ubPc`, `seg[3] = ZBac`, `seg[4] = eGlu`, `seg[5] = dSvy`, `seg[6] = EeYo`, `seg[7] = hHbv`, `seg[8] = xjgw`.
- Verified 100% against `RosterCustom0`, `RosterCustom3`, and `RosterCustom7`.

---

## Part 3: Where X-Factors / Abilities and Potential Are Stored

### 3.1. X-Factors (Zone + Superstar Abilities) in `dSvy` (Measured)
Right after `wBIz` (bits `0..15`) in `dSvy`, there are six 8-bit ability ID fields (`0` = None):
- **`tPzs` (bit offset 72, 8 bits)**: **Zone Ability ID**
  - `1` = Wheels (McDavid, MacKinnon, Pastrnak)
  - `2` = Matthews, Kucherov, Zegras
  - `4` = Crosby, Draisaitl
  - `6` = Elite Edges (Makar)
  - `16` = Shock & Awe (Bedard)
  - `35` = Truculence / Shutdown (Nurse)
- **`sWCm` (bit 56), `ndGk` (bit 40), `RRDb` (bit 24), `uSTl` (bit 48), `JGFa` (bit 16)** (each 8 bits): **Up to 5 Superstar Ability slots** (`0` = empty slot).
  - Stars like McDavid, Matthews, Crosby, Draisaitl, MacKinnon, Kucherov, Pastrnak, and Makar have all 5 slots non-zero; Bedard and Zegras have 3 slots non-zero and 2 zero; standard players (Carlsson, Fantilli, Reaves) have `0` in all 6 fields.

### 3.2. Potential & Player Style in `dSvy` (Measured Correlation)
- **`YskE` (bit offset 106, 4 bits)**: Potential ceiling (`12` = Franchise/Elite [McDavid, Bedard, Draisaitl, MacKinnon, Kucherov, Pastrnak, Zegras], `11` = Elite [Matthews, Crosby, Fantilli], `10` = Top 6F / Top 4D [Makar, Carlsson, Celebrini], `8` = Bottom 6 [Reaves]).
- **`QoMA` (bit offset 80, 4 bits)** & **`wZsE` (bit offset 110, 4 bits)**: Potential tier / accuracy (`QoMA = 1, wZsE = 1` for McDavid and Bedard).
- **`QgFs` (bit offset 617, 4 bits)**: Skater Style (`2` = OFD [Makar], `5` = ENF [Reaves], `6` = PLY [McDavid, Crosby], `7` = SNP [Bedard, Matthews], `8` = PWF [Fantilli]).

---

## Part 4: Fixes Applied & Test Saves Built (`RosterCustom4`, `RosterCustom5`, `RosterCustom6`)

### 4.1. Code Changes in `D:\Games\NHL 24\RosterTool\tool`
1. **[`edb.py`](file:///D:/Games/NHL%2024/RosterTool/tool/edb.py)**:
   - Reads `s.cap, s.rec_cnt = struct.unpack_from('<HH', x, t+20)` and sets `T.n = T.cap` and `T.end = T.rec0 + T.n * T.rs` so `T.end` is the exact byte offset of every table's 4-byte trailing CRC-32 (including the 52nd table).
2. **[`nhlsave.py`](file:///D:/Games/NHL%2024/RosterTool/tool/nhlsave.py)**:
   - Added `crc32_msb()`, `update_tdb_crcs()`, `compute_table_crc_segment()`, and `update_metadata_crcvalue()`.
   - `Roster.save()` now automatically recomputes the trailing CRC-32 (`db[T.end : T.end+4]`) and header CRC (`db[T.t+36 : T.t+40]`) for every modified table, plus `CRCValue` segments `1..8`.
   - `read_chunks(d, index)` now supports multi-extent `INDEX` files (`384` bytes, like `RosterCustom7`).
3. **[`rostermod.py`](file:///D:/Games/NHL%2024/RosterTool/tool/rostermod.py)** & **[`newplayers.py`](file:///D:/Games/NHL%2024/RosterTool/tool/newplayers.py)**:
   - `DB.set_pstr()` clears `TBmW` (bit 32) and `dXei` (bit 64) when changing a player's first or last name (`byte in (51, 76)`).
   - `newplayers.recycle()` also updates `sVRt` (jersey number) on the victim's `eGlu` roster row.

### 4.2. Attributable Test Saves Generated (Backed up first to `D:\Games\NHL 24\RosterBackups\before_fix_20261019\`)
All three test slots were verified to have `bad_table_crcs = []` across all 52 tables:

| Slot Folder | In-Game Name | Attributable Change | What to Check In-Game |
|---|---|---|---|
| **`RosterCustom4`** | **Custom Roster 5** | Trades + Lines + **McDavid all ratings +20 (`big`)** + **Per-table trailing CRCs updated** (`CRCValue` untouched) | **Edmonton Oilers**: McDavid is 99 OVR (+20 attributes) **AND** Jack Johnson is on EDM (`#3`). **Colorado Avalanche**: Brent Burns is on COL (`#84`). Confirms that updating the 4-byte trailing table CRC-32 fixes the `dSvy` bug. |
| **`RosterCustom5`** | **Custom Roster 6** | Trades + Lines + **16-player EA Ratings Refresh** + **Renamed players (`create_names_only=True`)** with TDB CRCs + `CRCValue` updated | Check that trades, refreshed ratings, and renamed players all appear together (e.g. **Montreal Canadiens**: **Ivan Demidov**, **Adam Engstrom**; **Colorado Avalanche**: **T.J. Hughes**; **Calgary Flames**: **Matvei Gridin**). |
| **`RosterCustom6`** | **Custom Roster 7** | **Full Build**: Trades + Lines + **16-player EA Ratings Refresh** + **Full New Player Creation (`do_create=True`, copying template `ubPc` + `dSvy` rows)** | Check that trades, lines, refreshed ratings, and newly created players (with template `dSvy` ratings + `ubPc` names/numbers) all appear together on ANA, BOS, BUF, CAR, CGY, CHI, COL, MTL. |
