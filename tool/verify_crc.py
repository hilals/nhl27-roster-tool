import sys,os,struct
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import nhlsave
S=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','user','home','1000','savedata','CUSA37933')+os.sep   # works on Windows and Linux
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
    for s in sys.argv[1:]:
        try: db=bytes(nhlsave.Roster(S+s).db)
        except Exception as e: print(s,'load error',e); continue
        print(s,'bad:',check(db))

def check_index(folder):
    """True when every INDEX entry points inside DATA and the entries end exactly at the end of DATA."""
    d = open(os.path.join(folder, 'DATA'), 'rb').read(); idx = open(os.path.join(folder, 'INDEX'), 'rb').read()
    ends = []
    for k in range(0, len(idx), 0x50):
        f, sz, st, en = struct.unpack_from('<4Q', idx, k + 32)
        if en > len(d) or en - st != sz: return False
        ends.append(en)
    return max(ends) == len(d)
