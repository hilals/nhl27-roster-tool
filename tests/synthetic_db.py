"""Deterministic synthetic TDB builder for DB / lineup tests (plan item 35, issue #36).

See docs/synthetic-fixture-spike.md: sections (a)/(b) list the tables and
field tags the code needs and the fixture invariants (role-aware dealing),
and section (c) lists the header bytes that are not code-determined and are
therefore zeroed here. The ubPc record also carries the real-save tags the
offseason wizard (issue #28) reads and writes - birth year (qFnd), position
code (gkKW) and the draft record (YKzW/tTfW/ccjU/vgWu) - in the record's
free bit region, so the byte layout of the original fields is unchanged.
The result is a test fixture only - it is NOT a loadable game save (no chunk
chain, no LZ4 frame, no metadata chunk, no INDEX/NAME files). Never pass it
to nhlsave.Roster or the game.
"""
import struct

import lineup
import nhlsave
from rostermod import DB

TEAMS = (0, 1)                     # team0 indices; player dXSB / dbBW = team0 + 1
PLAYERS_PER_TEAM = 22              # 20 dressed rows + 2 scratch rows
PLAYER_ID0 = 900001                # fake wBIz ids, far above any real player
KEY_ID0 = 500001                   # fake ZBac key ids
DRESSED = 20                       # dressed rows are 0-19 per team; 20-21 are scratch
DRESSED_TAG = 'TOnD'               # made-up one-bit "dressed" column, placed at one-bit index 66 - the slot the code reads as the on flag (lineup.py:16); its real tag is unknown (spike doc, section b)
FILLER_TAGS = tuple('ft%02d' % i for i in range(49))
NAME_OFFSETS = (51, 76)            # first / last name byte offsets in a ubPc record (rostermod.py:37-38)
NAME_LEN = 25


def gkKW_of(local):
    """Position code (1=C 2=LW 3=RW 4=LD 5=RD 6=G) implied by the row's role
    block (issue #28): the same mapping the test stand-ins in
    test_lines_any_league.py stub for gkKW, so a stored value and a stubbed
    one agree. Scratch rows (20-21) count as centres."""
    if 0 <= local <= 3: return 1
    if 4 <= local <= 7: return 2
    if 8 <= local <= 11: return 3
    if 12 <= local <= 14: return 4
    if 15 <= local <= 17: return 5
    if local in (18, 19): return 6
    return 1


def _specs(teams=TEAMS):
    """(tag, record size, record count, fields) for all 52 tables of the blob.

    Fields are (name, bit offset, width[, type]); type defaults to 3 = integer.
    The two name strings use type 0, as in a real save (rostermod.name_layout). The bit layouts are ours: each
    table's own field list is what DB parses (spike doc, sections a-c), and
    the 49 filler tables exist only because load_by_tag walks all 52
    directory entries (edb.py:33-39). `teams` = team0 indices, one player
    block (and one eGlu roster block) per entry; the default (0, 1) keeps
    the original two-team fixture byte-for-byte.
    """
    n = PLAYERS_PER_TEAM * len(teams)
    onebit = list(lineup.ALL_TAGS)[:66] + [DRESSED_TAG] + list(lineup.ALL_TAGS)[66:]
    eglu = [('dXSB', 0, 8), ('toWX', 8, 16), ('XSWT', 24, 24), ('sVRt', 48, 8)]   # toWX is 16 bits in the real save too
    eglu += [(t, 56 + j, 1) for j, t in enumerate(onebit)]
    return [
        ('ubPc', 104, n, [('wBIz', 4, 24), ('dXSB', 28, 8), ('dbBW', 36, 8),
                          ('sVRt', 44, 8), ('TBmW', 52, 2), ('dXei', 54, 1),
                          ('GRkp', 55, 1),   # issue #24: the bulk 'hand' op writes this bit (1 = right-handed)
                          # issue #28: real-save tags the offseason wizard reads/writes,
                          # placed in the record's free bit region (bytes 8-17, away from
                          # the name bytes 51-100); all zero by default, per-player values
                          # set in make_synthetic_db below
                          ('qFnd', 64, 16), ('gkKW', 96, 4),
                          # issue 23: nationality and birthplace (national-team checks), in the free bits 80-95
                          ('Lelh', 80, 8), ('QvxI', 88, 8),
                          ('YKzW', 112, 8), ('tTfW', 120, 8),
                          ('ccjU', 128, 8), ('vgWu', 136, 8),
                          # name strings (type 0) at the older layout's byte offsets 51 / 76;
                          # rostermod reads their position from these entries
                          ('HdeP', NAME_OFFSETS[0] * 8, NAME_LEN * 8, 0),
                          ('QbMR', NAME_OFFSETS[1] * 8, NAME_LEN * 8, 0)]),
        ('ZBac', 8, n, [('ykFq', 0, 24), ('vfEq', 24, 24)]),
        ('eGlu', 20, n, eglu),
    ] + [(tag, 1, 0, ()) for tag in FILLER_TAGS]


def _roles_by_row():
    """dressed row -> role tags it holds (spike doc, section b).

    EVF tags to rows 0-11, EVD to 12-17, G tags to 18-19, the other 74
    round-robin. Plain round-robin over all 94 tags would give the G tags
    (ALL_TAGS indices 85/86) to rows 5/6, which hold forward slots, and
    set_all would reject the duplicate F/G players (lineup.py:129).
    """
    f, df, g = lineup.F_TAGS, lineup.D_TAGS, lineup.G_TAGS
    rows = {r: [] for r in range(DRESSED)}
    for i, t in enumerate(f):
        rows[i].append(t)
    for i, t in enumerate(df):
        rows[12 + i].append(t)
    for i, t in enumerate(g):
        rows[18 + i].append(t)
    skip = set(f) | set(df) | set(g)
    for j, t in enumerate(t for t in lineup.ALL_TAGS if t not in skip):
        rows[j % DRESSED].append(t)
    return rows


def make_synthetic_db(teams=None):
    """Build the synthetic TDB blob (deterministic; see module docstring).
    `teams` = team0 indices to build one player/roster block for each
    (default TEAMS = (0, 1): byte-identical to the original two-team fixture).
    The team numbers are 1-based (team0 + 1), so teams=(0, 1, 36) gives team
    numbers 1, 2 and 37 (two NHL clubs and one AHL band club)."""
    teams = tuple(TEAMS if teams is None else teams)
    specs = _specs(teams)
    placed = []
    off = 0
    for spec in specs:
        placed.append((spec, off))
        off += 40 + 16 * len(spec[3]) + spec[2] * spec[1] + 4
    blob = bytearray(0x1b8 + off)  # zeroed; unvalidated bytes stay zero (spike doc, section c)
    assert len(specs) == 52, 'the 0x1b8 table base below assumes 52 tables'
    struct.pack_into('<I', blob, 0x10, len(specs))  # table count (edb.table_count); older saves hold 52 here, NHL 27 saves 59

    for i, (spec, o) in enumerate(placed):
        tag, rs, n, fields = spec
        a = 0x1b8 + o  # absolute table address; the directory stores o, the offset from the table base 0x1b8 (edb.py:34)
        struct.pack_into('<4sI', blob, 0x18 + 8 * i, tag.encode('latin1'), o)  # directory (edb.py:22)
        struct.pack_into('<I', blob, a + 8, rs)                                # record size (edb.py:5)
        struct.pack_into('<H', blob, a + 20, n)                                # cap (edb.py:6)
        struct.pack_into('<H', blob, a + 22, n)                                # rec_cnt (edb.py:6)
        struct.pack_into('<I', blob, a + 28, len(fields))                      # nf (edb.py:7)
        for j, (name, foff, bits, *typ) in enumerate(fields):
            f = a + 40 + 16 * j
            struct.pack_into('<II', blob, f, typ[0] if typ else 3, foff)       # type (3 = integer, 0 = string), bit offset (edb.py:10)
            blob[f + 8:f + 12] = name.encode('latin1')
            struct.pack_into('<I', blob, f + 12, bits)                         # width

    d = DB(blob)
    roles = _roles_by_row()
    for i in range(d.P.n):
        t0 = teams[i // PLAYERS_PER_TEAM]
        local = i % PLAYERS_PER_TEAM
        d.player_put(i, 'wBIz', PLAYER_ID0 + i)
        d.player_put(i, 'dXSB', t0 + 1)
        d.player_put(i, 'dbBW', t0 + 1)
        d.player_put(i, 'sVRt', local + 1)
        d.player_put(i, 'TBmW', 1)
        d.player_put(i, 'dXei', 0)
        # issue #28: the offseason tags, with values matching what the test
        # stand-ins (test_move_to.py, test_lines_any_league.py) stub for the
        # same tags, so tests that read the stored values see the same world
        # as tests that read the stubs
        d.player_put(i, 'qFnd', 96)                # born 1996: age 30 in the 2026 era
        d.player_put(i, 'gkKW', gkKW_of(local))    # position of the row's role block
        d.player_put(i, 'YKzW', 255)               # the real-save "undrafted" marker; tTfW/ccjU/vgWu stay 0
        # one eGlu roster row per player; row i is the row of player i
        d.put(d.E, d.ef, i, 'dXSB', t0)
        d.put(d.E, d.ef, i, 'toWX', 1)
        d.put(d.E, d.ef, i, 'XSWT', KEY_ID0 + i)
        d.put(d.E, d.ef, i, 'sVRt', local + 1)
        d.put(d.E, d.ef, i, DRESSED_TAG, 1 if local < DRESSED else 0)
        for tag in roles.get(local, []):
            d.put(d.E, d.ef, i, tag, 1)
        # ZBac key i belongs to player i (rostermod.py:46, 52-59)
        d.put(d.L, d.lf, i, 'ykFq', PLAYER_ID0 + i)
        d.put(d.L, d.lf, i, 'vfEq', KEY_ID0 + i)

    for i in range(d.P.n):
        o = d.P.rec0 + i * d.P.rs
        first = 'Test%02d' % (i + 1)
        last = 'Skater%02d' % (i + 1)
        blob[o + NAME_OFFSETS[0]:o + NAME_OFFSETS[0] + NAME_LEN] = first.encode('latin1').ljust(NAME_LEN, b'\0')
        blob[o + NAME_OFFSETS[1]:o + NAME_OFFSETS[1] + NAME_LEN] = last.encode('latin1').ljust(NAME_LEN, b'\0')

    nhlsave.update_tdb_crcs(blob)  # fills every CRC field the way a real save gets them (nhlsave.py:28)
    return blob
