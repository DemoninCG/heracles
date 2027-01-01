"""Monotone cheap-first evaluators. Compute globally optimal bands per cell."""

import argparse
import sys
import time
from router import HERE,np,read
sys.path.insert(0,str(HERE.parent/"threshold"))
from value import SOURCE,fields,cells,examples,graph_scores,EVIDENCE
from results import fmt

DATA=HERE/"bands.npz"
PRICES=(0,1,2,5,10,20) # hundredths of an error
KINDS=("sym","keep","free")
T=np.arange(-127,128)
PICK=T+160
LEVELS=321


def optimize(hist,price,kind):
    """Rows correspond to independent states; columns to k-H = -160..160.

    hist holds counts, and unpriced errors for yes, no, and paid decisions.
    Use an exact integer lexicographic cost, including the deterministic ties.
    """
    n,yes,no,paid=hist
    assert n.ndim==2 and n.shape[1]==LEVELS and n.sum()<10_000_000
    fee=100*paid+price*n
    left=(100*yes-fee).cumsum(1)[:,PICK]
    right=(fee-100*no).cumsum(1)[:,PICK]
    mass=n.cumsum(1)[:,PICK]
    if kind=="sym":
        low=np.broadcast_to(-T,left.shape)
    elif kind=="cheap":
        low=np.broadcast_to(T,left.shape)
    else:
        # Given u, first minimize the left contribution, then |l|, then -l.
        # This integer also encodes the chosen l, even with negative costs.
        code=left*65536+255*abs(T)+127-T
        best=np.minimum.accumulate(code,axis=1)
        if kind=="keep":
            best[:,128:]=best[:,127:128]
        elif kind!="free":
            raise ValueError(kind)
        low=127-((best%65536)%255)
    base=100*no.sum(1)
    cost=base[:,None]+right+np.take_along_axis(left,low+127,axis=1)
    tie=((abs(low)+abs(T))*255+(T-low))*255+(T+127)
    score=cost*(1<<24)+tie
    if kind in ("keep","sym"):
        score[:,:127]=np.iinfo(np.int64).max
    hi=score.argmin(1)
    row=np.arange(len(hi))
    l=low[row,hi]
    u=T[hi]
    assert np.all(l<=u)
    if kind in ("keep","sym"):
        assert np.all((l<=0)&(u>=0))
    if kind=="sym":
        assert np.array_equal(l,-u)
    calls=mass[row,hi]-mass[row,l+127]
    value=cost[row,hi]
    assert np.all(value>=price*calls) and not np.any((value-price*calls)%100)
    return np.stack([l,u],axis=1).astype("i1"),calls,(value-price*calls)//100


def test():
    rng=np.random.default_rng(2026122716)
    n=rng.integers(0,8,size=(16,LEVELS))
    y=rng.binomial(n,.5)
    p=rng.binomial(n,.4)
    hist=np.array([n,y,n-y,p])
    hist[:,0]=0
    hist[3,1]=0
    hist[3,2]=hist[1,2]
    hist[3,3]=hist[2,3]
    hist[0,4:9]=0
    hist[:,4:9,:155]=0
    hist[:,4:9,167:]=0
    hist[0,4:9]=hist[1,4:9]+hist[2,4:9]
    # Enumerate all 32,640 endpoint pairs, independently sum the costs
    # for the three disjoint regions using explicit masks.
    D=np.arange(-160,161)
    l,u=np.triu_indices(len(T))
    lo,hi=T[l],T[u]
    def evaluate(x,z):
        return np.stack([a@z for a in x])
    a=(D[:,None]<=lo).astype(float)
    b=(D[:,None]>hi).astype(float)
    c=1-a-b
    base=evaluate(hist[1],a)+evaluate(hist[2],b)+evaluate(hist[3],c)
    purchases=evaluate(hist[0],c)
    for kind in (*KINDS,"cheap"):
        feasible={"sym":lo==-hi,"keep":(lo<=0)&(hi>=0),"free":lo<=hi,"cheap":lo==hi}[kind]
        for price in (0,5,20):
            policy,calls,error=optimize(hist,price,kind)
            for j in range(len(policy)):
                objective=100*base[j]+price*purchases[j]
                idx=np.flatnonzero(feasible)
                k=idx[np.lexsort((hi[idx],hi[idx]-lo[idx],abs(lo[idx])+abs(hi[idx]),objective[idx]))[0]]
                assert tuple(policy[j])==(lo[k],hi[k])
                assert calls[j]==purchases[j,k] and error[j]==base[j,k]
    print("All endpoint pairs verified on",len(hist[0]),"cells and 12 policies",flush=True)


def source(split):
    d=examples(split)
    if split=="fit":
        d=d[fields(d)["hit"]==0]
    x=fields(d)
    h=x["h"].astype(np.int32)
    b=x["beta"].astype(np.int32)
    assert np.max(abs(b-h))<=160
    state=cells(d)["board"]//21
    s=x["s"].astype(np.int32)
    risk,guard=graph_scores(d).T
    result=dict(h=h,b=b,gap=b-h,state=state,S=s,R=risk,G=guard,
                id=x["id"],ch=x["ch"].astype(bool),cs=x["cs"].astype(bool),miss=x["hit"]==0)
    print(split,len(h),"miss",int(result["miss"].sum()),flush=True)
    return result


def losses(d,bit):
    a=d["S"]>=d["b"]
    y=a|d["cs"]
    return dict(A=(bit!=a).astype(np.int8),H=((bit|d["ch"])!=y).astype(np.int8))


def fit(d):
    n=256
    key=LEVELS*d["state"]+d["gap"]+160
    def bins(x=None):
        return np.bincount(key,x,minlength=n*LEVELS).astype(np.int64).reshape(n,-1)
    mass=bins()
    yes,no=losses(d,True),losses(d,False)
    result={}
    for model in ("S","R","G"):
        paid=losses(d,d[model]>=d["b"])
        for target in ("A","H"):
            full=np.array([mass,bins(yes[target]),bins(no[target]),bins(paid[target])])
            for group,hist in (("one",full.sum(1,keepdims=True)),("state",full)):
                for kind in (*KINDS,"cheap"):
                    prior=len(d["h"])
                    for price in ((0,)if kind=="cheap"else PRICES):
                        policy,cost,error=optimize(hist,price,kind)
                        assert cost.sum()<=prior
                        prior=cost.sum()
                        tag=f"{model}-{target}-{group}-{kind}-{price}"
                        result["policy-"+tag]=policy
                        result["fit-"+tag]=np.array([cost.sum(),error.sum()])
                        if group=="state"and kind=="cheap":
                            assert np.array_equal(policy,result[f"policy-S-{target}-{group}-{kind}-{price}"])
    return result


def evaluate(d,policies):
    h,b=d["h"],d["b"]
    ids=d["id"]
    baseline=losses(d,h>=b)
    result={}
    def record(name,query,bit):
        loss=losses(d,bit)
        values=(np.ones(len(h),dtype=bool),query,bit!=(h>=b),baseline["A"]-loss["A"],baseline["H"]-loss["H"])
        for k,mask in (("miss",d["miss"]),("all",True)):
            result[k+"-"+name]=np.array([np.bincount(ids,x*mask,minlength=512)for x in values],dtype=np.int32)
    for model in ("S","R","G"):
        s=d[model]
        record(model+"-always",np.ones(len(h),dtype=bool),s>=b)
        for key,table in policies.items():
            if not key.startswith("policy-"+model+"-"):
                continue
            if len(table)==1:
                lo,hi=table[0]
            else:
                lo,hi=table[d["state"]].T
            ask=(d["gap"]>lo)&(d["gap"]<=hi)
            answer=(d["gap"]<=lo)|(ask&(s>=b))
            clipped=np.minimum(h+hi,np.maximum(h+lo,s))
            assert np.array_equal(answer,clipped>=b)
            assert np.all((clipped>=h-127)&(clipped<=h+127))
            if "-keep-" in key or "-sym-" in key:
                assert np.all(ask|(answer==(h>=b)))
            record(key[7:],ask,answer)
    return result


def generate():
    test()
    start=time.monotonic()
    policies=fit(source("fit"))
    print(len(policies)//2,"tables",round(time.monotonic()-start,2),"seconds",flush=True)
    info=dict(policies)
    for split in ("valid","measure"):
        results=evaluate(source(split),policies)
        with np.load(EVIDENCE,allow_pickle=False)as f:
            for name,k in (("Risk","R"),("Guard","G")):
                prior=f[f"{split}-{name}-all"]
                assert np.array_equal(results["miss-"+k+"-always"][[0,4,3]],prior[[0,1,3]])
        info.update({split+"-"+k:v for k,v in results.items()})
    with DATA.open("xb")as f:
        np.savez_compressed(f,**info)
    print("seconds",round(time.monotonic()-start,2),flush=True)


def report(split,mask,models,target,detail):
    groups=np.array([r["cluster"]for r in read(SOURCE/f"{split}.jsonl.gz")])
    with np.load(DATA,allow_pickle=False)as f:
        def fetch(key):return f[f"{split}-{mask}-{key}"]
        print(split,mask,"buy and changes %, static/tactical gain pp, target vs cheap")
        for model in models:
            cheap=fetch(model+"-"+target+"-state-cheap-0")
            metric=3 if target=="A"else 4
            def line(tag):
                n,q,c,a,b=fetch(tag)
                diff=(a if target=="A"else b)-cheap[metric]
                mean=diff.sum()/n.sum()
                z=mean+(diff-mean*n)/n.mean()
                print(f"{tag:20}",*np.round(np.array([v.sum()for v in (q,c,a,b)])*100/n.sum(),3),
                      fmt(z*100,groups))
            line(model+"-always")
            line(model+"-"+target+"-state-cheap-0")
            for row in (("one","state")if detail else ("state",)):
                for kind in KINDS:
                    for price in PRICES:
                        line(f"{model}-{target}-{row}-{kind}-{price}")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--test",action="store_true")
    p.add_argument("--run",action="store_true")
    p.add_argument("--valid",action="store_true")
    p.add_argument("--all",action="store_true")
    p.add_argument("--detail",action="store_true")
    p.add_argument("--target",choices=("A","H"),default="H")
    p.add_argument("--models",default="G")
    a=p.parse_args()
    if a.test:
        test()
    else:
        if a.run:
            if DATA.exists():p.error("Bands exist")
            generate()
        report("valid"if a.valid else "measure","all"if a.all else "miss",a.models,a.target,a.detail)
