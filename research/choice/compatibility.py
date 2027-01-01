"""Exact interaction between two evaluator choices on a matched comparison."""

import argparse
import itertools
import sys

from router import HERE,GATES,NGAP,np,read

sys.path.insert(0,str(HERE.parent/"verdicts"))
from settle import RESULT,TYPES,cases,path,key,estimates,fmt


def facts():
    diff,groups,cells,_=estimates()
    a,b=diff["R12"],diff["V12"]
    keep=(np.sign(a)==np.sign(b))&(abs(a)>=20)&(abs(b)>=20)
    assert keep.sum()==1151
    lookup={x["key"]:np.array(x["values"])[5:]for x in read(RESULT)}
    scores=[]
    features=[]
    for r,j,n,x,y in cases():
        row=[]
        z=[]
        for e in (x,y):
            s=1-2*(len(path(e))%2)
            v=s*lookup[key(r["past"]+path(e))]
            assert v[0,0]==e["h"] and v[0,1]==e["s"]
            row.append(v)
            z.append([e["phase"],e["h"]*s,e["mat"]*s,e["k"]if s>0 else 1-e["k"],s])
        scores.append(row)
        features.append(z)
    return (np.array(scores)[keep],np.array(features)[keep],np.sign(a[keep]),
            groups[keep],cells[keep])


def preferences(a,b,truth):
    """a and b: two [endpoint, left/right] score arrays in a common perspective."""
    def grade(x,y):
        return 50.*(1+truth*np.sign(x[:,0]-y[:,1]))
    return np.stack([grade(a,a),grade(b,a),grade(a,b),grade(b,b)])


def components(u):
    hh,sh,hs,ss=u
    return ss-hh,ss-sh-hs+hh


def decomposition(u,decisions):
    x,y=np.asarray(decisions,dtype=int).T
    gain,interaction=components(u)
    actual=u[x+2*y,np.arange(len(x))]
    r=(x+y)/2
    p=r.mean()
    pair=(r-p)*gain
    side=(x-y)*(u[1]-u[2])/2
    split=-abs(x-y)*interaction/2
    extra=actual-u[0]-p*gain
    assert np.allclose(extra,pair+side+split)
    # p has been estimated on these same pairs.
    adjusted=extra-(r-p)*gain.mean()
    assert np.isclose(extra.mean(),adjusted.mean())
    return p,(x!=y).mean(),actual,adjusted,[v.mean()for v in (pair,side,split)]


def check():
    u=np.array(list(itertools.product((0.,50.,100.),repeat=4))).T
    d,i=components(u)
    for p in np.linspace(0,1,11):
        independent=(1-p)**2*u[0]+p*(1-p)*(u[1]+u[2])+p*p*u[3]
        assert np.allclose(independent,u[0]+p*d-p*(1-p)*i)
    for bits in itertools.product((0,1),repeat=2):
        decomposition(u,np.tile(bits,(u.shape[1],1)))
    decomposition(u,np.random.default_rng(700).integers(0,2,size=(u.shape[1],2)))


def gates(features):
    phase,h,mat,beta,orient=np.moveaxis(features,-1,0)
    quant=lambda a:((a>>6)+8).clip(0,15)
    group=sum((phase>=j).astype(int)for j in (1,4,7,10,13,16,20))
    state=256*group+16*quant(h)+quant(mat-h)
    gap=h-beta
    with np.load(GATES,allow_pickle=False)as f:
        for k in ("board25","qboard25","context25","board50","qboard50","context50"):
            ids=NGAP*state+((gap>>4)+9).clip(0,NGAP-1) if k.startswith("context")else state
            yield k,f[k][ids]
    yield "near",(gap>=-64)&(gap<64)


def report(label,u,groups,features,details=False):
    hh,sh,hs,ss=u
    gain,interaction=components(u)
    spoiled=((hh==100)&(ss==100)&((sh==0)|(hs==0))).sum()
    rescued=((hh==0)&(ss==0)&((sh==100)|(hs==100))).sum()
    best,uniform=u.max(0),np.maximum(hh,ss)
    assert not np.any(((hh==ss)&(hh!=50))&((sh==hs)&(hh!=sh)))
    print(f"{label:14} uniform, common, separate",*np.round([ss.mean(),(hh+ss).mean()*.5,u.mean()],3),
          "separate-common",fmt(-interaction/4,groups),"spoil/rescue",spoiled,rescued,
          "best common / best split allowed",*np.round([uniform.mean(),best.mean()],3))
    if details:
        side=features[:,:,4]
        for equal in (True,False):
            keep=(side[:,0]==side[:,1])==equal
            print("  same mover"if equal else "  other mover",int(keep.sum()),
                  "gain",fmt(gain[keep],groups[keep]),"independent loss",fmt(interaction[keep]/4,groups[keep]))
        for name,policy in gates(features):
            p,m,actual,delta,terms=decomposition(u,policy)
            print(" ",f"{name:12} purchase/split/score",*np.round([100*p,100*m,actual.mean()],3),
                  "vs common",fmt(delta,groups),"pair/side/interaction",np.round(terms,3).tolist())


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--all",action="store_true")
    args=p.parse_args()
    check()
    v,f,t,groups,cell=facts()
    assert np.array_equal(cell//2,(f[:,0,4]!=f[:,1,4]).astype(int))
    for depth in range(5):
        for j,label in enumerate(TYPES):
            if args.all or label in ("staticS","Guard") or depth==4:
                u=preferences(v[:,:,depth,0],v[:,:,depth,j],t)
                report(f"{label} d{depth}",u,groups,f,label in ("staticS","Guard")and depth==4)
