"""dis.py [prog|OVL] start end | dis.py ref ADDR | dis.py jal ADDR"""
import sys,struct,glob,os
from capstone import *
def load():
    r={'prog':(open('extract/SLPM_861.94','rb').read()[0x800:],0x80010000)}
    for f in sorted(glob.glob('extract/BIN/*.BIN')): r[os.path.basename(f)[:-4]]=(open(f,'rb').read(),0x80190000)
    return r
L=load();md=Cs(CS_ARCH_MIPS,CS_MODE_MIPS32);md.skipdata=True
W=lambda d,o:struct.unpack_from('<I',d,o)[0]
def refs(t):
    for n,(d,b) in L.items():
        hi={}
        for o in range(0,len(d)-3,4):
            w=W(d,o);op=w>>26
            if w==t: print(n,'%x'%(o+b),'ptr')
            if op==15: hi[w>>16&31]=(o,(w&0xffff)<<16)
            elif op in(9,13,32,33,35,36,37,40,41,43):
                rs=w>>21&31;im=w&0xffff
                if op!=13 and im>32767:im-=65536
                if rs in hi and o-hi[rs][0]<200 and hi[rs][1]+im==t: print(n,'%x'%(o+b),'op%d'%op)
if __name__=='__main__':
    a=sys.argv
    if a[1]=='ref': refs(int(a[2],16))
    elif a[1]=='jal':
        t=int(a[2],16)
        for n,(d,b) in L.items():
            x=['%x'%(o+b) for o in range(0,len(d)-3,4) if W(d,o) in(0x0c000000|(t&0xfffffff)>>2,0x08000000|(t&0xfffffff)>>2)]
            if x: print(n,len(x),x[:40])
    else:
        d,b=L[a[1]];s,e=int(a[2],16),int(a[3],16)
        for i in md.disasm(d[s-b:e-b],s): print('%x %s %s'%(i.address,i.mnemonic,i.op_str))
