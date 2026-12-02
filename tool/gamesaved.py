import os,struct,re,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import lz4.block as lb
S=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','user','home','1000','savedata','CUSA37933')+os.sep   # works on Windows and Linux
def load(slot):
    d=open(S+slot+'/DATA','rb').read()
    start=52; q=start+8; out=[]
    while True:
        bs=struct.unpack_from('<I',d,q)[0]
        n=bs&0x7fffffff
        if bs==0 or n>70000: break
        blk=d[q+4:q+4+n]; q+=4+n
        try: out.append(blk if bs>>31 else lb.decompress(blk,uncompressed_size=65536))
        except Exception as e: break
    crc=re.findall(rb'CRCValue":"(\w+)"',d)
    return b''.join(out),[c.decode() for c in crc],d
if __name__=='__main__':
    for s in ['RosterCustom6','RosterCustom7','RosterCustom3']:
        db,crc,d=load(s); print(s,len(db),crc)
