"""Fit write multipliers and score a disjoint, volume-matched reader sample."""
import argparse
from collections import defaultdict
import json
import random
import numpy as np
from frozen import sha
from judge import judge
from transfer import WORK, split

NAMES=("original","constant","context","permuted")


def rows(tag):
    path=WORK/(tag+".tsv")
    manifest=json.loads((WORK/(tag+".json")).read_text())
    assert manifest["trace"]==sha(path)
    fam,dev,test=split()
    ids=dev if tag=="dev" else test
    assert ids==manifest["ids"] and manifest["cap"]==64000
    if tag=="test": assert manifest["table"]==sha(WORK/"multipliers.h")
    with path.open() as f:
        previous=0
        for line in f:
            game,serial,depth,beta,k,raw,base,fen,tail=line.rstrip().split("\t",8)
            g=int(game)
            assert 1<=g<=2*len(ids) and int(serial)>previous
            previous=int(serial)
            yield fam[ids[(g-1)//2]],g,int(depth),int(beta),int(k),int(raw),int(base),fen,tail


def labels(tag,positions,recount):
    requests=dict.fromkeys((5,fen) for fen in positions)
    file=WORK/(tag+".tsv")
    if recount:
        results=dict(zip(requests,file.with_suffix(".labels").read_text().splitlines(),strict=True))
    else:
        results=judge(requests,file)
    ans={}
    for (_,fen),text in results.items():
        x,y,_=text.split()
        ans[fen]=None if x=="x" else (int(x),int(y))
    return ans


def solve(features,group,target,full):
    # Six constant slopes are common to all contexts. The three free offsets
    # absorb tempo/selection bias but never enter the writer's bonus table.
    shared=features.reshape(-1,16,6).sum(axis=1)
    columns=[np.eye(3)[group],shared]
    penalties=[0]*3+[20000]*6
    if full:
        columns.append(features)
        penalties.extend([90000]*96)
    design=np.column_stack(columns)
    coefficient=np.zeros(design.shape[1])
    for _ in range(20):
        residual=target-design@coefficient
        weights=96/np.maximum(96,np.abs(residual))
        left=design.T*weights
        coefficient=np.linalg.solve(left@design+np.diag(penalties),left@target)
    scale=np.tile(1+coefficient[3:9],(16,1))
    if full: scale+=coefficient[9:].reshape(16,6)
    return np.clip(np.rint(8*scale),0,16).astype(int)


def fit(recount):
    data=list(rows("dev"))
    targets=labels("dev",(r[7] for r in data),recount)
    keep=[r for r in data if targets[r[7]] is not None]
    print("Development readers",len(data),"complete",len(keep),flush=True)
    x=np.asarray([np.fromstring(r[-1],sep="\t") for r in keep])
    assert x.shape==(len(keep),96) and np.isfinite(x).all()
    group=np.array([r[2] for r in keep])
    assert set(group)=={0,1,2}
    y=np.array([sum(targets[r[7]])/2-r[6] for r in keep])
    constant=solve(x,group,y,False)
    context=solve(x,group,y,True)
    assert not np.array_equal(constant,context),"No context signal after rounding: stop"
    order=list(range(16))
    random.Random(3719).shuffle(order)
    params=np.stack([np.full((16,6),8),constant,context,context[order]])
    print("Constant",constant[0],"context rows:\n",context,flush=True)
    text="static const unsigned char factor[4][16][6] = "+json.dumps(
        params.tolist()).replace("[","{").replace("]","}")+";\n"
    header=WORK/"multipliers.h"
    if recount:
        assert header.read_text()==text
    else:
        if header.exists() and header.read_text()!=text:
            raise ValueError("frozen multipliers differ")
        header.write_text(text)
    print("Frozen table",sha(header),"labels",sha(WORK/"dev.labels"),flush=True)


def select(scores):
    """Stable rank per game and depth. No labels used by this function."""
    k=int(np.sum(scores[:,0]>=0))
    selected=np.zeros(scores.shape,dtype=bool)
    for i in range(scores.shape[1]):
        selected[np.argsort(-scores[:,i],kind="stable")[:k],i]=True
    assert (selected[:,0]==(scores[:,0]>=0)).all()
    assert (selected.sum(axis=0)==k).all()
    return selected


def disagreements():
    by_group=defaultdict(list)
    for f,g,d,beta,k,raw,base,fen,tail in rows("test"):
        other=list(map(int,tail.split()))
        assert len(other)==3
        by_group[g,d].append((f,fen,beta,[v-k for v in [base,*other]]))
    contested=[]
    totals=np.zeros((3,4),dtype=int)
    for (game,d),batch in by_group.items():
        scores=np.array([r[-1] for r in batch])
        chosen=select(scores)
        mix=np.flatnonzero(chosen.any(axis=1) & ~chosen.all(axis=1))
        totals[d]+=[len(batch),int(chosen[:,0].sum()),len(mix),int(chosen[mix,0].sum())]
        for i in mix:
            f,fen,beta,_=batch[i]
            contested.append((f,d,fen,beta,chosen[i]))
    print("Q, depth 1, depth 2: readers, quota, disputed, disputed quota\n",totals,flush=True)
    return contested,totals


def score(recount):
    families,_,ids=split()
    fam_index={families[i]:j for j,i in enumerate(ids)}
    assert len(fam_index)==16
    cases,totals=disagreements()
    if not cases: raise ValueError("No cutoff order changed: stop")
    targets=labels("test",(r[2] for r in cases),recount)
    loss=np.zeros((16,3,4))
    flips=np.zeros((3,4),dtype=int)
    uncertain=np.zeros((3,2),dtype=int)
    for family,d,fen,beta,chosen in cases:
        pair=targets[fen]
        if pair is None:
            vote=0.5
            uncertain[d,0]+=1
        else:
            vote=sum(x>=beta for x in pair)/2
            uncertain[d,1]+=int(vote==0.5)
        loss[fam_index[family],d]+=chosen*(1-vote)
        flips[d]+=chosen & ~chosen[0]
    print("Test label SHA",sha(WORK/"test.labels"))
    print("Incomplete / disagreement by depth\n",uncertain)
    print("New cuts vs original by depth\n",flips)
    print("False cutoff equivalents on disputed readers",NAMES,"\n",loss.sum(axis=0))
    rng=random.Random(3720)
    boot=np.array([rng.choices(range(16),k=16) for _ in range(4000)])
    benefit=loss-loss[:,:,[2]]
    summary={}
    for key,part in (("all",benefit),("Q",benefit[:,:1]),("main",benefit[:,1:])):
        per_family=part.sum(axis=1)
        draws=np.sort(per_family[boot].sum(axis=1),axis=0)
        table=np.stack([per_family.sum(axis=0),draws[99],draws[3900]],axis=1)
        print(key,"prevented [95%] vs each model\n",table)
        summary[key]=table.tolist()
    passed=all(summary["all"][i][1]>0 for i in (0,1,3)) and all(
        summary[key][0][0]>=0 for key in ("Q","main"))
    print("Decision:","propose live test" if passed else "park")
    report=dict(ids=ids,models=NAMES,totals=totals.tolist(),uncertain=uncertain.tolist(),
                new_cuts=flips.tolist(),loss_by_family=loss.tolist(),benefit=summary,passed=passed)
    (WORK/"report.json").write_text(json.dumps(report,indent=2))


def check():
    # Ties, all-cut, no-cut and the solution that broke the previous screen:
    # a uniform upward shift cannot gain even a single cut here.
    for n in (1,2,9,32):
        for cutoff in range(-1,n+2):
            x=np.arange(n)//2-cutoff
            c=select(np.column_stack((x,x+1234,x-64,x[::-1])))
            assert (c[:,:3]==c[:,:1]).all()
    x=np.eye(96)
    for context in (False,True):
        assert (solve(x,np.arange(96)%3,np.zeros(96),context)==8).all()
    print("Passed volume, tie, constant bias and zero-target tests")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("stage",choices=("check","fit","score"))
    p.add_argument("--recount",action="store_true")
    opt=p.parse_args()
    if opt.stage=="check": check()
    elif opt.stage=="fit": fit(opt.recount)
    else: score(opt.recount)
