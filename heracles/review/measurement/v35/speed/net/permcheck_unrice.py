import numpy as np
from export36 import ROWS
def unrice(comp,H=112):
    bits=np.unpackbits(np.array(comp,dtype=np.uint8)); pos=0
    def get(n):
        nonlocal pos; v=0
        for _ in range(n): v=v*2+int(bits[pos]); pos+=1
        return v
    out=np.zeros((768,H),int)
    for i in range(12):
        st=8 if i%6==0 else 0
        for j in range(H):
            c=get(8); m=get(2); k=get(3); pl=[0]*64
            for s in range(st,64-st):
                ab=pl[s-8] if s>=st+8 else c; le=pl[s-1] if s&7 else c
                p=[c,ab,(ab+le+2*c)>>2,(ab+le)>>1][m]; q=0
                while not get(1): q+=1
                z=q<<k|get(k); pl[s]=(p+((z>>1)^-(z&1)))&255; out[i*64+s,j]=pl[s]
    return out[ROWS]
