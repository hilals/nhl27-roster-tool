"""Helpers to edit a decoded NHL 27 DB (bytearray) - players, jerseys, team moves."""
import re
import struct
from edb import load_by_tag, intfields

#: the first run of these bytes in a kOtt record is the team name: ASCII text plus
#: the UTF-8 high bytes (the names are UTF-8 - 'Québec' - issue 19 follow-up)
_NAME_RUN = re.compile(rb'[\x20-\x7e\x80-\xff]+')

FIRST_NAME, LAST_NAME = 'HdeP', 'QbMR'   # ubPc string fields (type 0)

def team_names(db):
    """{team number: name} read from kOtt by the buDa field, never by record position
    (issue #19): in NHL 27 the record order and buDa disagree past about team 240 -
    position named team 329 "USA" while its buDa says Kazakstan. Team number = buDa + 1.
    Records with buDa = 0 are skipped except record 0, which is Anaheim (team 1); the
    other 50 are unnamed empty shells.

    The name is the first run of printable bytes of the record - ASCII 0x20-0x7E plus
    the UTF-8 high bytes 0x80-0xFF - decoded as UTF-8 with errors='replace' (issue 19
    follow-up: the kOtt names are UTF-8, 'Qu\\xc3\\xa9bec', and the old ASCII-only run
    chopped accented clubs into fragments - 'bec', 'lunda', 'nchen'). A leading invalid
    byte (the two $-prefixed mode shells carry junk before the name) decodes to
    replacement characters, which are trimmed; a record with nothing printable is absent
    from the map and callers show "Team N"."""
    K = db.tabs['kOtt']
    kf = {f[0]: f for f in K.fields}
    out = {}
    for k in range(K.n):
        num = db.get(K, kf, k, 'buDa') + 1
        if num == 1 and k != 0:
            continue                        # buDa = 0 shells; only record 0 is Anaheim
        b = bytes(db.db[K.rec0 + k * K.rs:K.rec0 + (k + 1) * K.rs])
        m = _NAME_RUN.search(b)
        if m:
            name = m.group(0).decode('utf-8', 'replace').lstrip('\ufffd')
            if name:
                out.setdefault(num, name)
    return out


def name_layout(pf):
    """(first byte, last byte, length) of the name strings in a ubPc record, from the
    table's own field list: NHL 27 has them at bytes 47/72, the older layout at 51/76, 25 bytes each."""
    out = []
    for tag in (FIRST_NAME, LAST_NAME):
        _, typ, off, bits = pf[tag]
        assert typ == 0 and off % 8 == 0 and bits % 8 == 0, ('unexpected name field', pf[tag])
        out.append((off // 8, bits // 8))
    assert out[0][1] == out[1][1], ('first/last name lengths differ', out)
    return out[0][0], out[1][0], out[0][1]

class DB:
    def __init__(self, db):
        self.db = db
        self.tabs = load_by_tag(bytes(db))
        self.P = self.tabs['ubPc']; self.L = self.tabs['ZBac']; self.E = self.tabs['eGlu']
        # Players are only the records below ubPc's record count (issue 21). edb sets every table's n to its
        # capacity; for ubPc the records past rec_cnt are unused table space: on a test slot 4109 of the 4355
        # have no name and the rest are broken fragments, none is on an NHL team, every player the tool
        # creates lands below the count (newplayers._bump_count raises it and n with it), and the save's
        # table CRC covers only rec_cnt records. The same holds for the link records (ZBac): on a test slot
        # 11373 of 16983 are counted, and the 5610 past the count are leftovers whose keys collide with real
        # ones (Canada juniors' row key 8192 has its real link at record 7254 plus 16 leftovers past the count,
        # so the team page resolved the row to nobody). Every in-use roster row whose player is real has its
        # link below the count; the only rows linked solely past it sit on unusable teams (Circuit 9 #711,
        # #920) and name nobody. Other tables keep n = capacity; roster rows (eGlu) past their count are
        # still an open question (ROADMAP.md).
        self.P.n = self.P.rec_cnt
        self.L.n = self.L.rec_cnt
        self.pf = {f[0]: f for f in self.P.fields}
        self.FIRST, self.LAST, self.NAME_LEN = name_layout(self.pf)
        self.lf = {f[0]: f for f in self.L.fields}
        self.ef = {f[0]: f for f in self.E.fields}
        self._maps = None
        self.journal = None     # optional GUI journal observer (issue #23); None in CLI scripts
    # ---- raw field access
    def get(self, T, fmap, i, tag):
        f = fmap[tag]; off = T.rec0 + i * T.rs
        v = int.from_bytes(self.db[off:off+T.rs], 'little')
        return (v >> f[2]) & ((1 << f[3]) - 1)
    def put(self, T, fmap, i, tag, x):
        f = fmap[tag]; off = T.rec0 + i * T.rs
        v = int.from_bytes(self.db[off:off+T.rs], 'little')
        old = (v >> f[2]) & ((1 << f[3]) - 1)
        assert 0 <= x < (1 << f[3]), (tag, x)
        if old != x:
            if self.journal is not None:
                self.journal.note(T.tag, i, tag, old, x)
            m = ((1 << f[3]) - 1) << f[2]
            self.db[off:off+T.rs] = ((v & ~m) | (x << f[2])).to_bytes(T.rs, 'little')
    def player_get(self, i, tag): return self.get(self.P, self.pf, i, tag)
    def player_put(self, i, tag, x): self.put(self.P, self.pf, i, tag, x)
    def pstr(self, i, byte, n=None):
        if n is None: n = self.NAME_LEN
        off = self.P.rec0 + i * self.P.rs
        return bytes(self.db[off+byte:off+byte+n]).split(b'\0')[0].decode('latin1')
    def set_pstr(self, i, byte, n, s, clear_name_ids=True):
        off = self.P.rec0 + i * self.P.rs
        # Names are UTF-8 in the save (EA's "Norén" is b'Nor\xc3\xa9n'; readers decode latin1 and sync.fixm repairs it).
        # Cut whole characters only, so a 2-byte letter is never split at the end of the field.
        new = s.encode('utf-8')
        while len(new) > n - 1:
            s = s[:-1]; new = s.encode('utf-8')
        new = new.ljust(n, b'\0')
        cur = bytes(self.db[off+byte:off+byte+n])
        if new != cur and self.journal is not None:
            self.journal.note('ubPc', i, 'name@%d' % byte, cur, new, raw=True, off=byte, n=n)
        self.db[off+byte:off+byte+n] = new
        if clear_name_ids and byte in (self.FIRST, self.LAST):
            self.player_put(i, 'TBmW', 1)     # 1 = 'no recorded name / no photo' (the base roster never has 0; 0 makes the player screen draw no portrait at all)
            self.player_put(i, 'dXei', 0)
    def first(self, i): return self.pstr(i, self.FIRST)
    def last(self, i): return self.pstr(i, self.LAST)
    def set_names(self, i, first, last):
        self.set_pstr(i, self.FIRST, self.NAME_LEN, first); self.set_pstr(i, self.LAST, self.NAME_LEN, last)
    def find(self, last, first=None):
        return [i for i in range(self.P.n) if self.last(i) == last and (first is None or self.first(i) == first)]
    # ---- roster rows
    def zero_rows(self):
        """Roster rows in use although their toWX is 0. toWX is a row's id and in-use rows have one above 0, with one
        exception: Mikael Granlund's Anaheim row in the shipped NHL 27 roster (row 0 on disk; the game moves it next to the
        Ducks' block when it saves). It is dressed and holds Line 2 centre and its related spots. Skipping it made Anaheim
        look broken, and Repair line spots before 2026.12.6 gave a second copy of those spots to another row, which
        crashed games with the Ducks (tested in game, December 2026).
        The other toWX 0 rows are spares: about 8000 share the unused key 0, others share their key with the player's
        real row, and about 310 sit in team block 0 for players of other teams (none of them dressed; many hold old spot
        columns). A row counts when its key is linked to no other row, its player plays for the row's team, and it is
        dressed, or (scratched) holds no line spot while the player has no other roster row on that team. So a player
        whose spare row sits in Anaheim's block does not get it as a second row when he joins the Ducks.
        In the shipped roster (all three test slots) exactly one row passes: Granlund's."""
        return {r for r in self._zero_cands() if self._zero_live(r)}
    def _zero_cands(self):
        """{row: player} for rows with toWX 0 and a key no other row has, linked to a player (see zero_rows)."""
        m = self.maps()
        if getattr(self, '_zero_for', None) is not m:      # the candidates change only with the links
            w2k, k2rows = m
            w2i = {self.player_get(i, 'wBIz'): i for i in range(self.P.n)}
            k2w = {k: w for w, ks in w2k.items() for k in ks}
            g = lambda r, tag: self.get(self.E, self.ef, r, tag)
            self._zero_cand = {rs[0]: w2i[k2w[k]] for k, rs in k2rows.items()
                               if len(rs) == 1 and k2w.get(k) in w2i and g(rs[0], 'toWX') == 0}
            # the same player's other rows on that team (see _zero_live, in_use)
            self._zero_other = {z: [r for k in w2k.get(self.player_get(i, 'wBIz'), []) for r in k2rows.get(k, [])
                                    if r != z and g(r, 'dXSB') == g(z, 'dXSB')] for z, i in self._zero_cand.items()}
            self._spare_cand = {r: z for z, rs in self._zero_other.items() for r in rs}
            bits = [f[0] for f in self.E.fields if f[3] == 1]
            self._on = bits[66]; self._spots = [b for b in bits if b != self._on]
            self._zero_for = m
        return self._zero_cand
    def _row_dressed(self, r): return self.get(self.E, self.ef, r, self._on)
    def _row_spots(self, r): return any(self.get(self.E, self.ef, r, b) for b in self._spots)
    def _zero_live(self, z):
        """True when candidate z counts as a roster row (see zero_rows); the player's team and the row are read live."""
        i = self._zero_cands().get(z)
        if i is None or self.player_get(i, 'dXSB') != self.get(self.E, self.ef, z, 'dXSB') + 1: return False
        if self._row_dressed(z): return True
        return not self._row_spots(z) and not any(self.get(self.E, self.ef, r, 'toWX') > 0 for r in self._zero_other[z])
    def in_use(self, r):
        """True for a roster row in use: toWX above 0, or a row of zero_rows(). Not in use either: a row of the player
        of a dressed zero row on the same team that is not dressed and holds no line spot. Repair line spots before
        2026.12.6 left Granlund such a second Anaheim row (it gave him Hamblin's row); counted, it made Granlund hold two
        rows, so the Ducks' lines could not be read or set."""
        if self.get(self.E, self.ef, r, 'toWX') <= 0:
            return self._zero_live(r)
        self._zero_cands()
        z = self._spare_cand.get(r)
        if z is None or not self._row_dressed(z) or not self._zero_live(z): return True
        return bool(self._row_dressed(r) or self._row_spots(r))
    def maps(self):
        if self._maps is None:
            w2k = {}
            for i in range(self.L.n):
                w2k.setdefault(self.get(self.L, self.lf, i, 'ykFq'), []).append(self.get(self.L, self.lf, i, 'vfEq'))
            k2rows = {}
            for i in range(self.E.n):
                k2rows.setdefault(self.get(self.E, self.ef, i, 'XSWT'), []).append(i)
            self._maps = (w2k, k2rows)
        return self._maps
    def roster_row(self, i, team0=None):
        """eGlu row index for player i on NHL-team block team0 (default: current team)."""
        w2k, k2rows = self.maps()
        if team0 is None: team0 = self.player_get(i, 'dXSB') - 1
        w = self.player_get(i, 'wBIz'); out = []
        for k in w2k.get(w, []):
            for r in k2rows.get(k, []):
                if self.get(self.E, self.ef, r, 'dXSB') == team0: out.append(r)
        return out

def swap_players(d, a, b):
    """Trade two players 1-for-1: each takes over the other's NHL roster row (lines, PP/PK slots, role)."""
    ra = d.roster_row(a); rb = d.roster_row(b)
    assert len(ra) == 1 and len(rb) == 1, (ra, rb)
    ra, rb = ra[0], rb[0]
    ta, tb = d.player_get(a, 'dXSB'), d.player_get(b, 'dXSB')
    ka = d.get(d.E, d.ef, ra, 'XSWT'); kb = d.get(d.E, d.ef, rb, 'XSWT')
    d.put(d.E, d.ef, ra, 'XSWT', kb); d.put(d.E, d.ef, rb, 'XSWT', ka)
    d.put(d.E, d.ef, ra, 'sVRt', d.player_get(b, 'sVRt')); d.put(d.E, d.ef, rb, 'sVRt', d.player_get(a, 'sVRt'))
    for p, t in ((a, tb), (b, ta)):
        d.player_put(p, 'dXSB', t); d.player_put(p, 'dbBW', t)
