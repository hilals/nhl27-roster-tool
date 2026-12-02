import sys,os,struct,zlib,re
sys.path.insert(0,'.')
import nhlsave
S=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','user','home','1000','savedata','CUSA37933')+os.sep   # works on Windows and Linux
A0='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
def dec(s):
    v=0
    for ch in s: v=v*62+A0.index(ch)
    return v
def tabs(db):
    from edb import table_base, directory
    base=table_base(db)
    ents=directory(db)
    offs=sorted(set(o for _,o in ents))+[len(db)-base]
    d={}
    for i,(tag,o) in enumerate(ents):
        j=offs.index(o); t=base+o; e=base+offs[j+1]
        crc,ver,rs,cnt=struct.unpack_from('<4I',db,t); nf=struct.unpack_from('<I',db,t+28)[0]
        rec0=t+40+16*nf
        d[tag.decode('latin1')]=dict(hdr=db[t:rec0],rec=db[rec0:e],rs=rs,whole=db[t:e],nf=nf)
    return d
files={}
for slot in ['RosterCustom0','RosterCustom3']:
    r=nhlsave.Roster(S+slot); db=bytes(r.db)
    meta=[c[1] for c in r.chunks if b'CRCValue' in c[1]][0].decode()
    crc=re.search(r'CRCValue":"(\w+)"',meta).group(1)
    files[slot]=(tabs(db),[dec(crc[i:i+6]) for i in range(0,54,6)])
allvals=set(v for _,vs in files.values() for v in vs)
def msb(poly,init,xor):
    tbl=[]
    for i in range(256):
        c=i<<24
        for _ in range(8): c=((c<<1)^poly)&0xffffffff if c&0x80000000 else (c<<1)&0xffffffff
        tbl.append(c)
    def f(b):
        c=init
        for x in b: c=((c<<8)&0xffffffff)^tbl[((c>>24)^x)&255]
        return c^xor
    return f
def refl(poly):
    rp=int('{:032b}'.format(poly)[::-1],2)
    tbl=[]
    for i in range(256):
        c=i
        for _ in range(8): c=(c>>1)^rp if c&1 else c>>1
        tbl.append(c)
    def mk(init,xor):
        def f(b):
            c=init
            for x in b: c=tbl[(c^x)&255]^(c>>8)
            return c^xor
        return f
    return mk
F={}
for init in (0,0xffffffff):
    for xor in (0,0xffffffff):
        F[f'zlibrefl_{init:x}_{xor:x}']=(lambda init,xor:(lambda b:(zlib.crc32(b,(~init)&0xffffffff)^(0xffffffff))^xor if False else None))(init,xor)
# zlib-based: crc32(b, c0) computes with init=~c0... use identity: standard crc = zlib.crc32(b); raw-init variants:
def zl(init,xor):
    def f(b):
        # zlib.crc32(data, v): state=v^0xffffffff at start, result ^0xffffffff
        v=zlib.crc32(b,init^0xffffffff)  # = raw_state_end ^ 0xffffffff
        return v^0xffffffff^xor
    return f
for init in (0,0xffffffff):
    for xor in (0,0xffffffff): F[f'rev04c11db7_{init:x}_{xor:x}']=zl(init,xor)
m=refl(0x1EDC6F41)
for init in (0,0xffffffff):
    for xor in (0,0xffffffff): F[f'crc32c_{init:x}_{xor:x}']=m(init,xor)
for init in (0,0xffffffff):
    for xor in (0,0xffffffff):
        F[f'msb04c11db7_{init:x}_{xor:x}']=msb(0x04C11DB7,init,xor)
tags=['dSvy','ubPc','eGlu','SvDE','EeYo','qHav']
for slot,(T,vals) in files.items():
    for tag in tags:
        x=T[tag]
        regs={'rec':x['rec'],'whole':x['whole'],'rec_rows':x['rec'][:len(x['rec'])//x['rs']*x['rs']]}
        for rn,b in regs.items():
            for fn,f in F.items():
                if len(b)>600000 and not fn.startswith(('rev','crc32c_ffffffff_ffffffff')): 
                    pass
                c=f(b)
                if c in allvals: print('HIT',slot,tag,rn,fn,vals.index(c) if c in vals else '?',flush=True)
print('done')
