import struct
class Table:
    def __init__(s,x,t):
        s.x=x;s.t=t
        s.crc,s.ver,s.rs,s.cnt=struct.unpack_from('<4I',x,t)
        s.cap,s.rec_cnt=struct.unpack_from('<HH',x,t+20)
        s.nf=struct.unpack_from('<I',x,t+28)[0]
        s.fields=[]
        for i in range(s.nf):
            typ,off,tag,bits=struct.unpack_from('<IIII',x,t+40+16*i)
            s.fields.append((struct.pack('<I',tag).decode('latin1'),typ,off,bits))
        s.rec0=t+40+16*s.nf
    def rec(s,i): 
        a=s.rec0+i*s.rs; return s.x[a:a+s.rs]
    @staticmethod
    def getbits(r,off,bits):
        # little-endian bit order? try both externally
        v=int.from_bytes(r,'little')
        return (v>>off)&((1<<bits)-1)

DIR0 = 0x18   # first table-directory entry (4-byte tag + u32 offset from the table base)

def table_count(x):
    """Number of tables, read from the u32 at 0x10 of the TDB header (NHL 27: 59; older saves: 52)."""
    return struct.unpack_from('<I', x, 0x10)[0]

def table_base(x):
    """Start of the table area: right after the directory (8 bytes per table).
    The directory CRC is stored here and table offsets count from here."""
    return DIR0 + 8 * table_count(x)

def directory(x):
    """[(tag bytes, offset from table_base)] in save order. The order differs
    between saves of the same game, so look tables up by tag, never by index."""
    return [struct.unpack_from('<4sI', x, DIR0 + 8 * i) for i in range(table_count(x))]

def load_all(x,base=None):
    if base is None: base=table_base(x)
    ents=directory(x)
    tabs=[]
    for i,(tag,o) in enumerate(ents):
        T=Table(x,base+o);T.n=T.cap;T.end=T.rec0+T.n*T.rs
        T.idx=i;T.tag=tag.decode('latin1');tabs.append(T)
    return tabs
def intfields(T): return [f for f in T.fields if f[1]==3]
def val(T,i,f):
    r=T.rec(i);v=int.from_bytes(r,'little')
    return (v>>f[2])&((1<<f[3])-1)

def load_by_tag(x,base=None):
    if base is None: base=table_base(x)
    ents=directory(x)
    out={}
    for tag,o in ents:
        T=Table(x,base+o);T.n=T.cap;T.end=T.rec0+T.n*T.rs
        T.tag=tag.decode('latin1');out[T.tag]=T
    return out

