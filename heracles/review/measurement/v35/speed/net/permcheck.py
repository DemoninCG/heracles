import sys, numpy as np
sys.argv=['x']; from export36 import *
r=parse(WORK/"nnue_data_v33.h")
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
R=unrice(r["NNUE_L0_COMP"]); RW=r["NNUE_W1"].reshape(8,2,112)
for nm in ("W112_s2","W112_s1"):
    idx,b0,w1,b1=quant(LAB/f"build/w2/nets/{nm}.bin")
    key={}
    for j in range(112): key.setdefault((int(b0[j]),idx[:,j].tobytes()),[]).append(j)
    perm=[key.get((int(r["NNUE_B0"][j]),R[:,j].tobytes()),[None])[0] for j in range(112)]
    miss=[j for j,p in enumerate(perm) if p is None]; print(nm,"columns matched",112-len(miss))
    if not miss:
        d=RW-w1[:,:,perm]; print("W1 max diff per bucket",np.abs(d).max(axis=(1,2)),"identity order",perm==list(range(112))); np.save("perm_released.npy",perm); print(perm)
    else:
        # nearest column distance
        D=[min(int((idx[:,k]!=R[:,j]).sum()) for k in range(112)) for j in range(112)]; print("fewest differing weights per column",sorted(D)[:5],"...",sorted(D)[-3:])
