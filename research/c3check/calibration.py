"""Independent integer upper bounds, including F4's post-readout calibration.

Each output curve is bounded above by a line in the *unclipped* activation.
Maximizing that line over the board then requires only piece counts. All slopes
are nonnegative; the zero-slope bound is the ordinary per-lane extreme.
"""
import argparse
import json
from pathlib import Path
import sys
from inputs import ROOT, HERE, NET, LANES, OUT, settings, digest
sys.path[:0]=[str(ROOT/"heracles/mac"),str(HERE.parent/"readout")]
import nnue_lanes
import bounds
import numpy as np

D=256
GAINS=(240,248,256,264,272)
PHASES=((0,0),(1,3),(4,6),(7,9),(10,12),(13,15),(16,19),(20,88))


def inventory():
    # Pawns plus extra N,B,R,Q cannot exceed the eight original pawns.
    from itertools import product
    c=np.array(list(product(range(9),range(11),range(11),range(11),range(10))))
    c=c[np.maximum(0,c-[0,2,2,2,1]).sum(1)<=8]
    mat=c@[94,338,353,518,981]
    phase=c@[0,1,1,2,4]
    assert mat.max()==11247 and phase.max()==44
    return c,mat,phase


def prefix(x):
    # Independent best squares per piece code and view. Legal boards form
    # a subset: relaxing occupation and mirror correlations only raises maxima.
    return np.concatenate(([0],np.sort(x)[::-1][:10].cumsum()))


def bounds_for_head(net,head,sign,inv):
    c,mat,phase=inv
    pmin,pmax=PHASES[head]
    feasible=(phase<=pmax)
    c,mat,phase=c[feasible],mat[feasible],phase[feasible]
    pair=np.add.outer(np.arange(45),np.arange(45))
    mask=(pmin<=pair)&(pair<=pmax)
    w=net.w0
    # Bound negative activations by the most negative piece of each class
    # on any square, or zero if that class can be absent.
    pawn_min=np.minimum(0,w[[0,6],8:56,:].min(axis=1)).sum(axis=0)*8
    king_min=w[[5,11]].min(axis=1).sum(axis=0)
    man_min=np.minimum(0,w[[1,2,3,4,7,8,9,10]].min(axis=(0,1)))
    zlo=np.maximum(net.lo,net.b0+pawn_min+king_min+min(30,pmax)*man_min)
    q=np.arange(128)
    k=slice(2*head,2*head+2)
    n=net.w1[k,:,None]*q**2+net.u1[k,:,None]*128*q+net.h1[k,:,None]*np.maximum(q-64,0)**2
    curve=sign*np.sign(n)*((abs(n)+8192)//16384)
    peak=curve.max(axis=-1)
    best={g:10**9 for g in GAINS}
    for strength in (0,1,2,3,4,6,8):
        slope=peak*D*strength//(4*(127+np.maximum(0,-zlo)))
        intercept=(D*curve-slope[:,:,None]*q).max(axis=-1)
        intercept=np.maximum(intercept,-slope*zlo)
        assert (slope>=0).all()
        assert np.all(intercept[:,:,None]+slope[:,:,None]*q >= D*curve)
        # Two normalized perspectives may each choose their own squares.
        rows=w@slope[0]  # [piece code, square] in the first view
        other=w@slope[1]
        constant=intercept.sum()+(slope*net.b0).sum()+D*sign*net.b1[head]
        sides=[]
        for side in (0,1):
            us,them=side*6,(1-side)*6
            constant+=rows[us+5].max()+other[them+5].max()
            value=np.zeros(len(c),dtype=np.int64)
            for j in range(5):
                squares=slice(8,56) if j==0 else slice(None)
                table=prefix(rows[us+j,squares])+prefix(other[them+j,squares])
                value+=table[c[:,j]]
            sides.append(value)
        # sign*floor(sum/16) <= (sign*sum + 15*(sign<0))/16.
        # trunc(t/256) <= floor((t+255)/256); material is never scaled.
        for gain in GAINS:
            base=gain*(constant+15*D*(sign<0))+255*16*D
            totals=[]
            for side in (0,1):
                costs=gain*sides[side]+(1-2*side)*sign*mat*16*D*256
                maxima=np.full(45,-10**15,dtype=np.int64)
                np.maximum.at(maxima,phase,costs)
                totals.append(maxima)
            worst=np.add.outer(*totals)[mask].max()
            best[gain]=min(best[gain],int((base+worst)//(16*D*256)))
    return best


def material_bound(net,lut,sign,head):
    """Cover bucket zero by king pair, bucket seven by extreme material.

    Return signed upper bounds on the *pre-ZRT* score at each gain.
    For every other bucket the integer lines alone are sufficient.
    """
    if head not in (0,7): return {g:10**9 for g in GAINS}
    curves=np.maximum.accumulate(sign*lut[2*head:2*head+2],axis=2)
    bias=int(sign*net.b1[head])
    rounding=15 if sign<0 else 0
    top=bounds.best_rows(net.w0)
    if head==0:
        base=int(bounds.pawn_only(net,bias,curves,sign,top))
        # Material in a pawn ending lies in [-752,752]. Allow <1 cp
        # for truncation of a negative residual in integer arithmetic.
        return {g:(g*base+abs(g-256)*752+255)//256 for g in GAINS}
    counts,mat,_=bounds.materials()
    cutoff=9050
    residual=int((curves[:,:,-1].sum()+bias+rounding)//16)
    best={g:cutoff-1+(g*residual+255)//256 for g in GAINS}
    # Above the cutoff, use per-material upper bounds for both views
    # with a shared inventory, granting independent favorable squares.
    first=sum(top[j,counts[:,j]] for j in range(5))
    second=sum(top[j+6,counts[:,j]] for j in range(5))
    kings=net.b0+net.w0[[5,11]].max(1).sum(0)
    for i in np.flatnonzero(mat>=cutoff):
        j=slice(0,np.searchsorted(mat,mat[i]-cutoff,side="right"))
        x,y=(i,j) if sign>0 else (j,i)
        a=kings+first[x]+second[y]
        b=kings+first[y]+second[x]
        limit=(bounds.peaks(curves,a,b)+bias+rounding)//16
        for g in GAINS:
            best[g]=max(best[g],int((mat[i]-mat[j]+(limit*g+255)//256).max()))
    return best


def verify(header,lanes):
    settings()
    model=nnue_lanes.Network(header)
    checked=nnue_lanes.verify(model,lanes.read_text(encoding="utf8"))
    inv=inventory()
    q=np.arange(128)
    num=model.w1[...,None]*q**2+model.u1[...,None]*128*q+model.h1[...,None]*np.maximum(q-64,0)**2
    lut=np.sign(num)*((abs(num)+8192)//16384)
    print("lane bounds",checked,"material vectors",len(inv[0]),flush=True)
    result=[]
    for i in range(8):
        sides=[]
        for sign in (-1,1):
            line=bounds_for_head(model,i,sign,inv)
            tail=material_bound(model,lut,sign,i)
            sides.append({g:min(line[g],tail[g]) for g in GAINS})
        neg,pos=sides
        z=0 if i==0 else 320
        row={"head":i,"raw":[-neg[256],pos[256]],"C3":[-neg[256]-z-311,pos[256]+z+310],
             "F4":[-max(neg.values())-6-z-311,max(pos.values())+6+z+310],
             "half":[-max(neg[g] for g in (248,256,264))-3-z-311,
                     max(pos[g] for g in (248,256,264))+3+z+310]}
        print(row,flush=True)
        result.append(row)
    OUT.mkdir(exist_ok=True)
    (OUT/(header.stem+".calibration.json")).write_text(json.dumps(
        dict(sha=digest(header),lanes=digest(lanes),rows=result),indent=2))
    for name in ("C3","half","F4"):
        v=max(abs(x) for r in result for x in r[name])
        print(name,"max magnitude",v,"word",v<32768,"below mate",v<28872)
    if any(abs(x)>=28872 for row in result for x in row["F4"]):
        raise ValueError("calibration safety not proved: tighten the bound or review the candidate")


if __name__=="__main__":
    assert __debug__
    parser=argparse.ArgumentParser()
    parser.add_argument("--model",type=Path)
    opt=parser.parse_args()
    h=opt.model or NET
    l=h.with_name(h.name.removesuffix(".nnue_data_v33.h")+".nnue_lanes.h") if opt.model else LANES
    verify(h,l)
