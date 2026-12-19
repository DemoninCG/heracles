"""R05 scope, conflicts, model ledger and incremental ablations; no games."""
from common import ROOT, OUT, digest, load, save
from diagnose import interval
from learn import Batch, MODEL, gate
from proposals import calls


def profile():
    requests=[]
    picks={}
    for name in ("writers","routes","rotated"):
        for key,j,r in calls(name):
            requests.append(r)
            if name!="writers":
                mapping=load(OUT/f"order-{key[-1]}.json")
                assert list(mapping)==j["choices"]
                picks[key]=mapping[r["text"]]
    ai=dict(picks=picks,requests=len(requests),errors=sum("error" in r for r in requests),
            input_bytes=sum(r["input_bytes"] for r in requests),
            usd_reported=sum(r.get("usd") or 0 for r in requests),
            seconds=sum(r["seconds"] for r in requests))
    result=dict(ai=ai,script=digest(ROOT/"profile05.py"))
    for split in ("fit","tune"):
        b=Batch(split)
        programs=load(MODEL)["menu"]
        actions={name:gate(p,b.address(p["features"])) for name,p in programs.items()}
        by_depth={}
        for d in range(3,12):
            m=b.e[5]==d
            by_depth[str(d)]=dict(n=int(m.sum()),work=int(b.work[m].sum()),cut=int(b.cut[m].sum()),
                miss=int(b.miss[m].sum()),false=int(b.false[m].sum()),changed=int(b.change[m].sum()),
                slower=int((b.cut[m]>b.work[m]).sum()),reduced={k:int(p[m].sum()) for k,p in actions.items()})
        vs={}
        for k,p in actions.items():
            diff=actions["synth"]-p
            vs[k]=dict(different=int((diff!=0).sum()),pay_x100=interval(b.pay*diff,b.pair))
        result[split]=dict(depth=by_depth,vs=vs,beyond=int((b.e[2]+b.cut>=16384).sum()))
    path=OUT/"profiles.json"
    if path.exists():
        assert load(path)==result
    else:
        save(path,result)
    print(ai,result["tune"]["depth"])


if __name__=="__main__":
    profile()
