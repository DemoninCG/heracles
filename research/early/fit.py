"""Measure conditional opportunities for skipping even the initial H reading."""

import argparse
from early import HERE,OUT,SRC,load,read,np
from results import fmt

ARCHIVE=HERE/"thresholds.npz"
PRICE=(8,32,128,512,2048)
DESIGNS=("material","parent","kind","move","balance","detail")
THRESHOLD=np.r_[np.arange(-512,513,8),32767]
NCUT=len(THRESHOLD)-1
NDETAIL=35*7*2*6*8
FIELDS=("calls","skips","static","big_static","final","big_final","pending","top","nodes")


def features(d):
    m=d["mat"].astype(np.int32)
    parent=d["previous"].astype(np.int32)
    known=parent!=32767
    p=np.where(known,-parent-d["gain"],m)
    phase=sum((d["phase"]>=v).astype(np.int32)for v in (7,10,13,19))
    kind=np.where(~known,6,np.where(d["moved"]==0,0,1+(d["capture"]!=0).astype(int)))
    kind=np.where(d["mode"]==2,3+d["recap"].astype(int),kind)
    kind=np.where(d["mode"]==3,5,kind)
    cell=(7*phase+kind).astype(np.int32)
    base=2*(cell*7+d["moved"])+d["pawn"]
    victim=base*6+d["capture"]
    balance=((p-m)//64+4).clip(0,7)
    gap=p-d["beta"]
    assert np.all(abs(gap)<32767)
    return (m-d["beta"],gap,cell,victim,base*8+balance,victim*8+balance)


def losses(d):
    b=d["beta"].astype(np.int32)
    h=d["h"].astype(np.int32)-b
    end=d["answer"].astype(np.int32)-b
    return (h<0,h<=-100,end<0,end<=-100)


def add_counts(hist,cells,gap,errors):
    code=np.minimum(gap//8+64,NCUT-1)
    keep=code>=0
    index=(cells*NCUT+code)[keep]
    hist[0]+=np.bincount(index,minlength=hist.shape[1])
    for j,err in enumerate(errors,1):
        hist[j]+=np.bincount(index[err[keep]],minlength=hist.shape[1])


def counts(d):
    detail=np.zeros((5,NDETAIL*NCUT),dtype=np.int64)
    material=np.zeros((5,NCUT),dtype=np.int64)
    for first in range(0,len(d),524288):
        a=d[first:first+524288]
        a=a[a["interrupted"]==0]
        m,p,*_,state=features(a)
        e=losses(a)
        add_counts(detail,state,p,e)
        add_counts(material,0,m,e)
    hist=detail.reshape(5,35,7,2,6,8,NCUT)
    return dict(material=material[:,None],parent=hist.sum((1,2,3,4,5))[:,None],
                kind=hist.sum((2,3,4,5)),move=hist.sum(5).reshape(5,-1,NCUT),
                balance=hist.sum(4).reshape(5,-1,NCUT),detail=detail.reshape(5,-1,NCUT))


def optimum(hist,label,price):
    k=1 if label=="static"else 3
    benefit=hist[0]-price*(hist[k]+8*hist[k+1])
    # Descending thresholds: first maximizing index wins on a tie.
    gain=np.cumsum(benefit[:,::-1],axis=1)-2*price
    at=np.argmax(gain,axis=1)
    best=gain[np.arange(len(at)),at]
    return np.where(best>0,THRESHOLD[NCUT-1-at],32767).astype("<i2")


def test():
    rng=np.random.default_rng(2026122719)
    gaps=rng.integers(-850,850,size=4096)
    gaps[:2*NCUT:2]=THRESHOLD[:-1]
    gaps[1:2*NCUT:2]=THRESHOLD[:-1]-1
    cells=rng.integers(0,4,len(gaps))
    h=rng.integers(-19,130,size=len(gaps))
    end=h+rng.integers(0,16,len(gaps))
    flags=(h<0,h<-12,end<0,end<-12)
    hist=np.zeros((5,5*NCUT),dtype=np.int64)
    add_counts(hist,cells,gaps,flags)
    for label in ("static","final"):
        i=0 if label=="static"else 2
        for p in PRICE:
            t=optimum(hist.reshape(5,5,NCUT),label,p)
            for j,q in enumerate(t):
                score=lambda a:0 if a==32767 else (
                    np.sum((cells==j)&(gaps>=a))
                    -p*(np.sum((cells==j)&(gaps>=a)&flags[i])
                        +8*np.sum((cells==j)&(gaps>=a)&flags[i+1])+2))
                assert q==max(THRESHOLD,key=lambda a:(score(a),a))
    print("Independent threshold enumeration agrees, including tails and empty cells",flush=True)


def policies(hist):
    result={}
    for name,item in hist.items():
        for label in ("static","final"):
            for p in PRICE:
                result[f"{label}-{p}-{name}"]=optimum(item,label,p)
    return result


def measure(d,tables,roots=512):
    result={k:np.zeros((len(FIELDS),roots),dtype="<i4")for k in tables}
    incomplete=0
    for begin in range(0,roots,64):
        i,j=np.searchsorted(d["id"],np.array([begin,begin+64],dtype="<i2"))
        z=d[i:j]
        incomplete+=int(z["interrupted"].sum())
        z=z[z["interrupted"]==0]
        ids=z["id"].astype(np.int32)
        if not len(z):continue
        feat=features(z)
        errors=losses(z)
        calls=np.bincount(ids,minlength=roots)
        for name,table in tables.items():
            index=DESIGNS.index(name.split("-")[-1])
            cut=table[feat[index]]if index>=2 else int(table[0])
            active=feat[0 if index==0 else 1]>=cut
            ix=np.flatnonzero(active)
            out=result[name]
            out[0]+=calls.astype(np.int32)
            if not len(ix):continue
            rows=ids[ix]
            out[1]+=np.bincount(rows,minlength=roots).astype(np.int32)
            for k,v in enumerate((*errors,z["back"]>1),2):
                out[k]+=np.bincount(rows[v[ix]],minlength=roots).astype(np.int32)
            start=rows*32768+z["node"][ix]
            work=z["work"][ix]
            last=np.maximum.accumulate(start+work)
            first=np.r_[True,start[1:]>=last[:-1]]
            assert np.all(last[first]==(start+work)[first])
            out[7]+=np.bincount(rows[first],minlength=roots).astype(np.int32)
            out[8]+=np.bincount(rows[first],work[first]-1,minlength=roots).astype(np.int32)
    assert all(v[0].sum()==len(d)-incomplete for v in result.values())
    return result


def shortlist(results):
    chosen=[]
    for label in ("static","final"):
        k=2 if label=="static"else 4
        for p in PRICE:
            def score(name):
                stats=results[name].sum(1)
                return int(stats[1]-p*(stats[k]+8*stats[k+1]))
            chosen.append(max([f"{label}-{p}-{s}"for s in DESIGNS],key=score))
    return chosen


def generate():
    test()
    fit=load("fit")
    tables=policies(counts(fit))
    del fit
    valid=measure(load("valid"),tables)
    chosen=shortlist(valid)
    print("chosen on validation",chosen,flush=True)
    seen=measure(load("measure"),tables)
    save=dict(chosen=np.array(chosen))
    for group,x in (("table",tables),("valid",valid),("measure",seen)):
        save.update({group+"-"+k:v for k,v in x.items()})
    with ARCHIVE.open("xb")as f:
        np.savez_compressed(f,**save)


def report(split,all_rows):
    roots=read(SRC/f"data/{split}.jsonl.gz")
    groups=[r["cluster"]for r in roots]
    base=read(HERE/f"{split}.jsonl.gz")[1:]
    writes=np.array([v[2]for v in base])
    nodes=np.array([v[1]for v in base])
    with np.load(ARCHIVE,allow_pickle=False)as f:
        selected=f["chosen"].tolist()
        keys=[k[6:]for k in f.files if k.startswith("table-")]if all_rows else selected
        print(split,"skipped, % all writes, false static/final %, big final, top skips, extra nodes %, utility/100 writes")
        for k in keys:
            a=f[split+"-"+k].astype(float)
            n,skips,h,big_h,end,big_end,pending,top,saved=a.sum(1).astype(int)
            price=int(k.split("-")[1])
            index=2 if k.startswith("static")else 4
            value=a[1]-price*(a[index]+8*a[index+1])
            cost=value.sum()/writes.sum()
            adj=cost+(value-cost*writes)/writes.mean()
            print(f"{k:23}",skips,round(100*skips/writes.sum(),3),
                  *np.round(100*np.array([h,end])/max(1,skips),3),big_end,top,
                  round(100*saved/nodes.sum(),3),fmt(100*adj,groups))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",action="store_true")
    p.add_argument("--test",action="store_true")
    p.add_argument("--all",action="store_true")
    p.add_argument("--valid",action="store_true")
    a=p.parse_args()
    if a.test:
        test()
    else:
        if a.run:
            if ARCHIVE.exists():p.error("Evidence exists")
            generate()
        report("valid"if a.valid else "measure",a.all)
