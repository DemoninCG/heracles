"""Search supervision at the start and at the selected tactical stop."""

import argparse
import json
from functools import lru_cache
import sys

from integer import (np,OUT,HERE,ROOT,PLAYERS,PHASE,SEED,START,ORDER,table,read,digest,
                     eligible,samples,solve,archive,restore)
from label import design,executable
import rescore
from results import fmt

PLANS={"sf":("S8",None,None),"pat":("P8",None,None),"both":("S8","P8","phase"),
       "shallow":("S4","P4","phase"),"old":("S8","P4","phase"),
       "equal":("S8","P8","equal"),"extreme":("S8","P8","extreme")}
METHODS=("direct","leaf","credit","joint")


def experiments():
    return {key+task:(key,task)for key in PLANS for task in
            (METHODS if key in ("sf","pat","both")else ("joint",))}


def load_scores(split,engine):
    path=ROOT/f"{split}-{engine}.npz"
    meta=json.loads(path.with_suffix(".json").read_text())
    assert digest(path)==meta["sha"]and digest(executable(engine))==meta["engine"]
    assert digest(ROOT/(split+"-design.npz"))==meta["design"]
    assert meta["pairs"]==read(ROOT/f"{split}-searches.jsonl.gz")[0]["sha"]
    with np.load(path,allow_pickle=False)as f:
        grades=f["scores"]
    assert grades.shape==(meta["questions"],6)
    assert int(grades[:,5].sum())==meta["work"]
    assert np.all(abs(grades[:,[0,3]])<=30000)and np.all(grades[:,[2,5]]>=0)
    assert np.all(grades[:,1]<=grades[:,4])and np.all(grades[:,2]<=grades[:,5])
    return grades


@lru_cache(maxsize=3)
def specs(split):
    d=table(split)
    roots=read(ROOT/f"{split}.jsonl.gz")
    info=design(split,d,roots)
    return d,roots,info["slots"]


@lru_cache(maxsize=6)
def scores(split,teacher):
    return load_scores(split,teacher)


@lru_cache(maxsize=4)
def mapping(source):
    _,_,slots=specs("fit")
    grade=scores("fit",source[0])[:,3 if source[1]=="8"else 0]
    rank=percentile(grade[slots[:,0]])
    return rank


def percentile(values):
    mass=np.bincount(abs(values.astype(int)),minlength=30001)
    rank=(np.cumsum(mass)-mass/2)/len(values)
    rank[0]=0
    return rank


@lru_cache(maxsize=1)
def reference():
    d=specs("fit")[0]
    return np.sort(abs(d["returned_h"].astype(int))).clip(0,2000)


def units(x):
    values=reference()
    ix=abs(x)*(len(values)-1)
    assert np.all(ix<=len(values)-1)
    lo=ix.astype(np.int32)
    hi=np.minimum(lo+1,len(values)-1)
    return np.sign(x)*(values[lo]+(values[hi]-values[lo])*(ix-lo))


def weights(phase,method):
    early=phase.reshape(-1,2).sum(1)>12
    high={"phase":.75,"extreme":1.,"equal":.5}[method]
    return np.repeat(np.where(early,high,.5),2)


def ranked(split,source,slot,index):
    ids=specs(split)[2][index,slot]
    assert np.all(ids>=0)
    number=scores(split,source[0])[ids,3 if source[1]=="8"else 0]
    return np.sign(number)*mapping(source)[abs(number)]


def forecast(split,plan,slot=0,index=slice(None)):
    a,b,method=PLANS[plan]
    left=ranked(split,a,slot,index)
    if b is None:return left
    right=ranked(split,b,slot,index)
    w=weights(specs(split)[0]["root"]["phase"][index],method)
    return w*left+(1-w)*right


def offsets(err,head):
    x=np.bincount(head,err.clip(-128,128),minlength=8)
    return x/np.maximum(1,np.bincount(head,minlength=8))


def centered(goal,boards):
    residual=goal-boards["h"]
    head=PHASE[boards["phase"].clip(0,24)]
    c=offsets(residual,head)
    return (residual-c[head]).clip(-128,128).reshape(-1,2),c.tolist()


def agree(a,b):
    return np.maximum(0,np.minimum(a,b))+np.minimum(0,np.maximum(a,b))


def joint(left,right,sigma):
    """Smallest shared changes to individual values and their difference."""
    dif=lambda a:a[:,0]-sigma*a[:,1]
    d=agree(dif(left),dif(right))
    small=agree(left,right)
    m=(small[:,0]+sigma*small[:,1])/2
    extent=128-abs(d)/2
    m=np.clip(m,-extent,extent)
    target=np.column_stack((m+d/2,sigma*(m-d/2)))
    assert abs(target).max()<=128+1e-9 and np.allclose(dif(target),d)
    return target


def test():
    rng=np.random.default_rng(2026122717)
    z=rng.integers(-9,10,size=300)
    r=percentile(z)
    for x in range(1,14):
        assert r[x]==(np.count_nonzero(abs(z)<x)+np.count_nonzero(abs(z)==x)*.5)/len(z)
    assert r[0]==0
    a,b=rng.integers(-128,129,size=(2,3000,2)).astype(float)
    s=rng.choice([-1,1],size=len(a))
    assert np.array_equal(joint(a,a,s),a)
    assert np.array_equal(joint(a,-a,s),np.zeros_like(a))
    j=joint(a,b,s)
    assert np.array_equal(j,joint(b,a,s))
    assert np.array_equal(j,joint(a[:,::-1],b[:,::-1],s)[:,::-1])
    assert np.array_equal(j,-joint(-a,-b,s))
    assert np.array_equal(agree(a,b),np.median(np.array([a,b,np.zeros_like(a)]),axis=0))
    print("Calibration and joint properties verified",flush=True)


def pair_data(plan,method):
    d,roots,slots=specs("fit")
    chosen="root"if method=="direct"else "hl"
    x,_=samples(d,roots,"direct"if method=="direct"else "leaf")
    use=np.flatnonzero(eligible(d))
    group=np.asarray([r["cluster"]for r in roots])[d["id"][2*use]]
    ordered=use[np.argsort(group,kind="stable")]
    index=(2*ordered[:,None]+[0,1]).ravel()
    boards=d[chosen][index]
    assert np.array_equal(x["base"].ravel(),boards["h"])
    assert np.array_equal(x["pc"].reshape(-1,64),boards["pc"])
    parameters={}
    if method in ("direct","credit","joint"):
        goal=units(forecast("fit",plan,0,index))*(1-2*(boards["depth"]&1))
        credit,parameters["original"]=centered(goal,boards)
    if method in ("leaf","joint"):
        leaf,parameters["selected"]=centered(units(forecast("fit",plan,1,index)),boards)
    if method=="joint":
        target=joint(leaf,credit,x["sigma"])
    elif method=="leaf":
        target=leaf
    else:
        target=credit
    assert np.isfinite(target).all() and np.max(abs(target))<=128.0001
    x["delta"]=target
    return x,parameters


def train(teachers,trial):
    for name,(plan,method)in experiments().items():
        if plan not in teachers:continue
        if (PLAYERS/f"{name}.json").exists():
            restore(name)
            continue
        pairs,offset=pair_data(plan,method)
        path=OUT/("train"+plan+".bin")
        if trial:
            pairs=pairs[::8].copy()
        pairs.tofile(path)
        del pairs
        info=solve(path,"pair",0,OUT/("searchedtoy"if trial else name))
        if trial:return
        sources=sorted(set(k[0]for k in PLANS[plan][:2]if k))
        info.update(offset=offset,method=method,teacher=plan,loss="pair",z=0,seed=SEED,
                    original=digest(START),order=digest(ORDER),data=digest(path),
                    labels={k:digest(ROOT/f"fit-{k}.npz")for k in sources})
        archive(info)


def select():
    v,meta=rescore.load("search-valid")
    rates=rescore.report("valid",v,meta,forecast("valid","both"))
    names=meta["names"]
    assert names==["H",*experiments()]
    def best(subset):
        return max(subset,key=lambda k:rates[names.index(k)])
    return list(dict.fromkeys([best(names[1:]),best([k for k in names if k.endswith("joint")]),
                               best([k for k in names if k.endswith("direct")])]))


def compare(split="measure",jury=False):
    v,meta=rescore.load("search-"+split)
    d,roots,_=specs(split)
    if jury:
        from jury import majority
        assert split=="measure"
        y=majority()
        truth=np.zeros(len(d))
        truth[::2]=y*(1-2*(d["ply"][::2]&1))
    else:
        truth=forecast(split,"both")
    rescore.report(split,v,meta,truth)
    grades,mask=rescore.metric(d,v,truth)
    reference,header=rescore.load("static-"+split)
    other,check=rescore.metric(d,reference,truth)
    assert np.array_equal(check,mask) and np.array_equal(other[:,0],grades[:,0])
    groups=np.array([r["cluster"]for r in roots])[d["id"][::2]]
    score={k:grades[:,i,2]for i,k in enumerate(meta["names"])}
    score["static"]=other[:,header["names"].index("directpair0"),2]
    for k in ("H","static","bothdirect","bothleaf","bothcredit","sfjoint","patjoint"):
        print("bothjoint minus",k,fmt((score["bothjoint"]-score[k])[mask],groups[mask]))


def review(generate=False,jury=False):
    for split in ("valid","measure"):
        if generate and not (HERE/f"search-{split}.npz").exists():
            rescore.save("search-"+split,*rescore.solve(split,list(experiments())))
        if split=="valid":
            chosen=select()
            print("Validation nominations",chosen,flush=True)
            if generate:
                dest=HERE/"nominations.json"
                if dest.exists():assert json.loads(dest.read_text())==chosen
                else:dest.write_text(json.dumps(chosen,indent=2)+"\n")
        else:
            compare(split)
            if jury:compare(split,True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fit",nargs="+",choices=tuple(PLANS))
    p.add_argument("--trial",action="store_true")
    p.add_argument("--review",action="store_true")
    p.add_argument("--run",action="store_true")
    p.add_argument("--jury",action="store_true")
    a=p.parse_args()
    test()
    if a.fit:train(a.fit,a.trial)
    if a.review or a.run:review(a.run,a.jury)
