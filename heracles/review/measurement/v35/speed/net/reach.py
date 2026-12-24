import numpy as np, export36 as E, chess
from pathlib import Path
"""how often the inputs of the trimmed outputs come near the top, on the 24,000 calibration boards (both sides to move)"""
L=[l.strip() for l in open("tempo_boards.txt")]; b7=[chess.Board(l) for l in L]; K=[0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7]; V={1:0,2:1,3:1,4:2,5:4,6:0}
def feats(b,view):
    m=b.king(view); mir=chess.square_file(m)>=4; f=[]
    for s,p in b.piece_map().items():
        t=s if view else s^56; t=t^7 if mir else t; f.append((0 if p.color==view else 6)*64+(p.piece_type-1)*64+t)
    return f
src=Path("train39.c").read_text(); import re; print([l.strip()[:170] for l in src.splitlines() if "^ 7" in l or "^7" in l][:4])
buck=np.array([K[min(24,sum(V[p.piece_type] for p in b.piece_map().values()))] for b in b7])
for n,(bk,sd,j) in {"w0":(7,1,60),"w3":(0,1,79),"w7":(7,1,60)}.items():
    w0,b0,w1,b1=E.read(n+".net"); q=[]
    for i in np.flatnonzero(buck==bk):
        for v in (True,False): q.append(w0[feats(b7[i],v),j].sum()+b0[j])
    q=np.clip(np.array(q)*127,0,127); print(n,(bk,sd,j),"positions",len(q),"share with q>=64 %.4f, >=100 %.4f, >=112 %.4f; mean %.1f"%((q>=64).mean(),(q>=100).mean(),(q>=112).mean(),q.mean()))

w0,b0,w1,b1=E.read("w0.net"); A=[]
for i in range(0,len(b7),40): A.append((w0[feats(b7[i],b7[i].turn)].sum(0)+b0>0).sum()+(w0[feats(b7[i],not b7[i].turn)].sum(0)+b0>0).sum())
print("active outputs of 224 with these features: %.1f (trainer says 33.8)"%np.mean(A))
