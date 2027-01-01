"""Optimal cheap and informed binary choices within the same input cells."""

import argparse
from value import HERE, SOURCE, EVIDENCE, observations, cells, fields, read, fmt, np

OUTCOME=HERE/"information.npz"
LEVELS=(125,250,500,1000)
SIZE=21*256


def answers(d,imp):
    x=fields(d)
    h=x["h"]>=x["beta"]
    a=x["s"]>=x["beta"]
    ch=x["ch"].astype(bool)
    y=a|x["cs"].astype(bool)
    b=h^(imp[:,2]!=0)
    assert np.array_equal(((h|ch)!=y).astype(int)-((b|ch)!=y),imp[:,0])
    return h,a,b,ch,y


def choose(d,benefit):
    codes=cells(d)
    index,gap=codes["board"],codes["gap"]
    hist=np.bincount(index,minlength=SIZE)
    buckets=np.arange(SIZE)%21
    training={}
    for model,imp in benefit.items():
        h,a,b,ch,y=answers(d,imp)
        assert np.array_equal(h,gap>=10)
        signed=(2*y.astype(int)-1)*(~ch)
        mass=[]
        for bit in (False,True):
            gain=signed*(b==bit)
            prior=np.bincount(gap,gain,minlength=21)/np.maximum(1,np.bincount(gap,minlength=21))
            mass.append((np.bincount(index,gain,minlength=SIZE)+128*prior[buckets])/(hist+128))
        m0,m1=mass
        net=m0+m1
        decision=lambda v:(v>0)|((v==0)&(buckets>=10))
        no,yes=decision(m0),decision(m1)
        base=decision(net).astype(np.uint8)
        extra=(abs(m0)+abs(m1)-abs(net))/2
        value=np.where(m0*m1<0,np.minimum(abs(m0),abs(m1)),0.)
        assert np.allclose(extra,value)
        assert np.allclose(value,np.maximum(0,m0)+np.maximum(0,m1)-np.maximum(0,net))
        # Verify the optimizer against all four policies on every cell.
        choices=np.array([np.zeros(SIZE),net,m1,m0])
        informed=np.where(value>0,np.where(yes,2,3),base).astype(np.uint8)
        assert np.allclose(choices[informed,np.arange(SIZE)],choices.max(0))
        assert np.array_equal(no[value>0],~yes[value>0])
        training[model+"-base"]=base
        order=np.argsort(-value,kind="stable")
        cumulative=np.cumsum(hist[order])
        for t in LEVELS:
            policy=base.copy()
            active=order[cumulative*1000<=t*len(d)]
            policy[active]=informed[active]
            training[model+f"-info{t}"]=policy
    assert np.array_equal(training["Guard-base"],training["Risk-base"])
    return training


def answer(codes,b):
    return np.where(codes>=2,b^(codes==3),codes==1)


def evaluate(d,benefit,policies):
    index=cells(d)["board"]
    x=fields(d)
    records={}
    with np.load(EVIDENCE,allow_pickle=False)as f:
        for model,imp in benefit.items():
            h,a,b,ch,y=answers(d,imp)
            old=((h|ch)!=y).astype(int)
            def record(name,codes):
                pred=answer(codes,b)
                gain=old-((pred|ch)!=y)
                static=(h!=a).astype(int)-(pred!=a)
                v=np.array([np.bincount(x["id"],v,minlength=512)for v in
                            (np.ones(len(h)),codes>=2,codes==3,pred!=h,gain,static)])
                records[model+"-"+name]=v.astype(np.int32)
            record("always",np.full(len(h),2))
            record("base",policies[model+"-base"][index])
            for t in LEVELS:
                record("info"+str(t),policies[model+"-info"+str(t)][index])
                if t<1000:
                    mask=f[f"policy-{model}-board-H-{t}"][index]
                    record("old"+str(t),np.where(mask,2,h))
    return records


def study():
    fit,values=observations("fit")
    policies=choose(fit,values)
    del fit,values
    storage={"policy-"+k:v for k,v in policies.items()}
    for s in ("valid","measure"):
        d,imp=observations(s)
        scores=evaluate(d,imp,policies)
        storage.update({s+"-"+k:v for k,v in scores.items()})
    with OUTCOME.open("xb")as f:
        np.savez_compressed(f,**storage)


def report(split):
    groups=[x["cluster"]for x in read(SOURCE/f"{split}.jsonl.gz")]
    with np.load(OUTCOME,allow_pickle=False)as f:
        rows={k[len(split)+1:]:f[k]for k in f.files if k.startswith(split+"-")}
    print(split,"buy, inverse, changes, reduction with H, stand, over cheap, over uniform,",
          "over random among informative bins (all per 100)")
    for key,fields_ in rows.items():
        model=key.split("-")[0]
        nn,ask,inverse,change,gain,static=fields_
        base=rows[model+"-base"][4]
        full=rows[model+"-info1000"][4]-base
        y=gain-base
        frac=ask.sum()/nn.sum()
        total=full.sum()/nn.sum()
        value=y.sum()/nn.sum()
        delta=value-frac*total
        paired=(y-value*nn)/nn.mean()
        uniform=paired-(frac*(full-total*nn)+total*(ask-frac*nn))/nn.mean()
        comparison="—"
        if "-info" in key:
            # Randomly retain the same fraction of *actual purchases* of
            # the unrestricted informed policy. It skips redundant bins too.
            available=rows[model+"-info1000"][1]
            rate=ask.sum()/available.sum()
            assert 0<=rate<=1
            effect=value-rate*total
            residual=y-rate*full-(full.sum()/available.sum())*(ask-rate*available)-effect*nn
            assert np.isclose(residual.sum(),0)
            comparison=fmt(100*(effect+residual/nn.mean()),groups)
        print(f"{key:16}",*np.round(100*fields_[1:].sum(1)/nn.sum(),3),
              fmt(100*(value+paired),groups),fmt(100*(delta+uniform),groups),comparison)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",action="store_true")
    p.add_argument("--valid",action="store_true")
    a=p.parse_args()
    if a.run:
        if OUTCOME.exists():
            p.error("Evidence exists")
        study()
    report("valid"if a.valid else "measure")
