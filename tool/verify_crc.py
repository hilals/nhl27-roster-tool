import sys,os,struct
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import nhlsave
TAB=[]
for i in range(256):
    c=i<<24
    for _ in range(8): c=((c<<1)^0x04C11DB7)&0xffffffff if c&0x80000000 else (c<<1)&0xffffffff
    TAB.append(c)
def crc(b,c=0xffffffff):
    for x in b: c=((c<<8)&0xffffffff)^TAB[((c>>24)^x)&255]
    return c
def check(db):
    bad=[]
    if struct.unpack_from('<I',db,0x14)[0]!=crc(db[:0x14]): bad.append('hdr')
    from edb import DIR0, table_base, directory
    base=table_base(db)
    if struct.unpack_from('<I',db,base)[0]!=crc(db[DIR0:base]): bad.append('dir')
    for tag,o in directory(db):
        t=base+o; h=t+4
        if struct.unpack_from('<I',db,t+36)[0]!=crc(db[h:h+32]): bad.append(tag.decode()+':h')
        rs=struct.unpack_from('<I',db,h+4)[0]; cap,cnt=struct.unpack_from('<HH',db,t+20); nf=struct.unpack_from('<I',db,t+28)[0]
        rec0=t+40+16*nf; end=rec0+cap*rs
        if struct.unpack_from('<I',db,end)[0]!=crc(db[t+40:end]): bad.append(tag.decode()+':t')
    return bad
if __name__=='__main__':
    # usage: python verify_crc.py <slot folder> [<slot folder> ...]   (a copy, e.g. ...\_SaveData\PPSA34063\RosterCustom1)
    for s in sys.argv[1:]:
        try: db=bytes(nhlsave.Roster(s).db)
        except Exception as e: print(s,'load error',e); continue
        print(s,'bad:',check(db))

def check_index(folder):
    """True when every INDEX entry or extent lies inside DATA and none overlap (issue #16).

    The rule is the same for both INDEX layouts: the fixed 320-byte one (four
    80-byte single-extent entries) and the extent layout a game-saved slot uses
    (any other length: a 48-byte header with the extent count at +32, then
    n_ext x 32-byte extents, parsed like nhlsave.read_chunks). Gaps between
    entries and extra bytes at the end of DATA are fine - the save reader keeps
    those bytes as-is - and a cut-off file still fails, because its last entry
    points past the end."""
    d = open(os.path.join(folder, 'DATA'), 'rb').read(); idx = open(os.path.join(folder, 'INDEX'), 'rb').read()
    spans = []
    if len(idx) == 320:
        for k in range(0, 320, 0x50):
            _f, sz, st, en = struct.unpack_from('<4Q', idx, k + 32)
            if en - st != sz: return False      # the entry's size must match its span
            spans.append((st, en))
    else:
        pos = 0
        while pos + 48 <= len(idx):
            n_ext = struct.unpack_from('<Q', idx, pos + 32)[0]
            pos += 48
            for _ in range(n_ext):
                if pos + 32 > len(idx): return False      # extents cut off mid-list
                st, en = struct.unpack_from('<QQ', idx, pos)
                pos += 32
                spans.append((st, en))
    if not spans: return False
    for st, en in spans:
        if en < st or en > len(d): return False
    spans.sort()
    return all(b[0] >= a[1] for a, b in zip(spans, spans[1:]))
