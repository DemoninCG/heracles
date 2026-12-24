"""trimcost.py NET.. : how much the refit of out-of-range curves (net10.trim) changes evaluations on the 24,000 calibration boards, in centipawns"""
import sys, numpy as np, export36 as E, net10 as N, chess
from pathlib import Path
K=[0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7]; V={1:0,2:1,3:1,4:2,5:4,6:0}; B=[chess.Board(l.strip()) for l in open("tempo_boards.txt")]
def feats(b,view):
    mir=chess.square_file(b.king(view))>=4; f=[]
    for s,p in b.piece_map().items(): t=s if view else s^56; f.append((0 if p.color==view else 6)*64+(p.piece_type-1)*64+(t^7 if mir else t))
    return f
X=np.zeros((2,len(B),768),bool)
for i,b in enumerate(B):
    for v in (0,1): X[v,i,feats(b,(b.turn if v==0 else not b.turn))]=1
bk=np.array([K[min(24,sum(V[p.piece_type] for p in b.piece_map().values()))] for b in B])
for n in sys.argv[1:]:
    w0,b0,_,_=E.read(n); idx,b0q,W,_=E.quant(n); C=E.curves(n); T0=E.entries(W,C); g=np.array([.95,1,1,1.12,1.12,1.1,1.1,1.12])[:,None,None]
    W=np.rint(W*g).astype(int); C=[np.rint(c*g).astype(int) for c in C]; T0=E.entries(W,C); W2,C2,cut=N.trim(W,C); T1=E.entries(W2,C2); D=(T1-T0)/16.; w=np.zeros((768,112)); w[E.ROWS]=E.CB[idx]; e=np.zeros(len(B)); on=0; hot=0
    for h,_,_ in cut:
        r=np.flatnonzero(bk==h[0]); q=np.clip(X[h[1]][r]@w[:,h[2]]+b0q[h[2]],0,127).astype(int); e[r]+=D[h[0],h[1],h[2]][q]; on+=(q>0).sum(); hot+=(q>=100).sum()
    print(n, "curves", len(cut), "| boards where one of them is active %.2f%%, near the top %.3f%%"%(100*on/len(B),100*hot/len(B)), "| change of the evaluation: mean %.3f cp, 99.9%% below %.1f, largest %.1f, boards above 5 cp: %d of %d"%(np.abs(e).mean(),np.quantile(np.abs(e),.999),np.abs(e).max(),(np.abs(e)>5).sum(),len(B)), flush=True)
