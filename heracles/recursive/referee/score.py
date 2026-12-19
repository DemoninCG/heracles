"""R24 bridge accounting and R25 transfer. Never used during fitting."""
from itertools import combinations
import sys

import numpy as np

from minimax import RULES, disputes
from local import HERE, MODEL, OUT, SAMPLE, Trials, digest, lab, load, ratio, save, scope, start

LABELS=["child","same","T","J","F","P","U"]
CONTROL=["RS-curve/PS-curve","RS-HS/PS-HS","RS-HS/RS-HK"]


def count(x):
    return x.sum(axis=0).tolist()


def both(a,b):
    return [count(a&~b),count(~a&b)]


def describe(v,beta,answers):
    # All caller costs from entry. C is the cost from the target move
    # only, included in T. Counts are conditional on a dispute.
    totals={}
    for j,name in enumerate(("T","P","F","J","U")):
        x=v[:,:,j]
        reach=x[:,:,8]>0
        totals[name]=dict(work=count(x[:,:,1]),cut=count(x[:,:,0]>=beta[:,None]),
            reductions=count(x[:,:,5]),retries=count(x[:,:,6]),reach=count(reach),
            reduced=count(x[:,:,11]>0),retried=count((x[:,:,11]>0)&(x[:,:,12]>=beta[:,None])),
            target_work=count(x[:,:,14]),early=count(x[:,:,7]>0),null=count(x[:,:,7]==2),
            unvisited_cut=count(~reach&(x[:,:,0]>=beta[:,None])))
    choices={k:y for k,y in zip(LABELS,answers,strict=True) if k!="same"}
    differences={a+"/"+b:both(choices[a],choices[b]) for a,b in combinations(choices,2)}
    j=v[:,:,3]
    reach=j[:,:,8]>0
    same_depth=both(choices["child"]&reach,(j[:,:,13]>=beta[:,None])&reach)
    return dict(judges=totals,disagreements=differences,matched_target=same_depth,
                realigned=count(j[:,:,11]!=0))


def headroom(data,ix,answers):
    """Post-fit diagnostic: could flipping this caller ever earn credit?

    For a disputed binary outcome only one change is possible. Each
    judge's averaged reward for that change is -1, 0 or 1.
    """
    valid=np.arange(5)<=data.cap[ix,None]
    before=data.old[1,ix]
    possible=((data.cut[1,ix]!=before[:,None])&valid).any(1)
    tables=[]
    for offset in (0,2):
        flips=(answers[5:,:,offset:offset+2].sum(2)-1)*(1-2*before)
        joint=np.zeros((3,3),dtype=np.int64)
        np.add.at(joint,tuple(flips[:,possible]+1),1)
        tables.append(joint.tolist())
    return tables


def evaluate(split,rules):
    data=Trials(split)
    ix,beta,v=disputes(split)
    old=load(SAMPLE/(split+"-score.json"))
    assert np.all(data.w==1)
    answers=np.stack([v[:,:,0,13],v[:,:,0,13],*[v[:,:,j,0] for j in (0,3,2,1,4)]])>=beta[:,None]
    stats=describe(v,beta,answers)
    stats["headroom"]=headroom(data,ix,answers)
    programs={"X":None,"R17":data.joint,**load(MODEL)["programs"],**rules}
    tables={}
    cluster=np.searchsorted(data.groups,data.pair)
    n=np.bincount(cluster,minlength=len(data.groups))
    counts={}
    work={}
    def by_group(values,on):
        return np.bincount(on,weights=values,minlength=len(n)).astype(np.int64)
    for name,p in programs.items():
        a=data.action(name,p)
        delta=data.cut[:,ix,a[ix]]-data.old[:,ix]
        gains=(2*answers.astype(int)-1)*delta[[0,1,1,1,1,1,1],:,None]
        assert np.array_equal(np.diff(gains[:6],axis=0).sum(0),gains[5]-gains[0])
        paid=data.cost[:,data.ix,a]
        work[name]=np.array([by_group(cost,cluster) for cost in paid])
        counts[name]=np.array([[by_group(x,cluster[ix]) for x in side.T] for side in gains])
        corrected=(gains>0).sum(1)
        lost=(gains<0).sum(1)
        net=corrected-lost
        strata=[]
        for q in (0,1):
            use=data.fields[0]==q
            strata.append(dict(n=int(use.sum()),changes=int((use&(a!=data.base)).sum()),
                     cost=paid[:,use].sum(1).tolist(),net=gains[:,use[ix]].sum(1).tolist()))
        tables[name]=dict(net=net.tolist(),fixed=corrected.tolist(),broken=lost.tolist(),
                          strata=strata,cost=paid.sum(1).tolist())
        if name in old["table"]:
            row=old["table"][name]
            assert [row["child_work"],row["suffix_work"]]==tables[name]["cost"]
            for label,j in (("child",0),("parent",5)):
                assert row[label]["votes"]==np.stack([corrected[j,:2],lost[j,:2]],1).tolist()
        if split=="fit" and name in rules:
            assert net[5,:2].sum()==2*p["P"] and net[6,:2].sum()==2*p["U"]
            assert tables[name]["cost"][1]-old["table"]["X"]["suffix_work"]==p["extra"]
    def intervals(series):
        return [ratio(z.sum(0),n,5000) for z in (series[:2],series[2:])]
    steps={}
    for name,z in counts.items():
        steps[name]={LABELS[j]+"/"+LABELS[i]:intervals(z[j]-z[i])
                     for j,i in [(j,j-1) for j in range(1,6)]+[(4,5),(6,5)]}
    tests={}
    for pair in CONTROL+[name+"/X" for name in programs if name!="X"]:
        a,b=pair.split("/")
        change=counts[a]-counts[b]
        tests[pair]={label:intervals(change[j]) for j,label in enumerate(LABELS)}
        tests[pair]["work"]=[ratio(x-y,y,100) for x,y in zip(work[a],work[b])]
    print(split,len(ix),"disputes",len(n),"groups",n.sum(),"opportunities")
    for name in ("CS-state","PS-curve"):
        print(name,tables[name]["net"])
    for k in CONTROL:
        print(k,tests[k]["P"][1],tests[k]["U"][1])
    return dict(labels=LABELS,opportunities=int(n.sum()),disputes=len(ix),groups=len(n),
                stats=stats,table=tables,steps=steps,contrasts=tests)


if __name__=="__main__":
    locks=start()
    locks.update({p.name:digest(p) for p in (RULES,HERE/"score.py",HERE/"minimax.py")})
    obj=load(RULES)
    assert obj["inputs"]["minimax.py"]==locks["minimax.py"]
    for split in sys.argv[1:]:
        assert split in lab.SPLITS
        path=OUT/(split+"-score.json")
        assert not path.exists()
        result=evaluate(split,obj["programs"])
        save(path,dict(inputs=locks,source=digest(OUT/(split+".json.gz")),group=scope(),**result))
