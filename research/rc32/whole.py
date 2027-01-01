"""Fixed follow-up to the writer pilot. Run without options to regenerate."""
import argparse
import gzip
import json
import random
from frozen import OUT, R, sha
from host import replay
from judge import grade, judge


def trial(run):
    with gzip.open(R/"referee/starts.jsonl.gz","rt") as f:
        groups={r["id"]:r["cluster"] for r in map(json.loads,f) if r["id"]<32}
    families=sorted({groups[i] for i in range(4,32)})
    assert len(families)==27 and not set(families).intersection(groups[i] for i in range(4))
    assert sha(OUT/"route-65-0-4.tsv").startswith("0dfec1cc745305a7")
    assert sha(OUT/"route-65-0-4.labels").startswith("3f2cec5c0479ab6c")
    print("Fit",grade(0,4,fit=True),"families",len(families),flush=True)
    if run: replay("whole",65,4,28)
    src=OUT/"whole-65-4-28.tsv"
    assert sha(src).startswith("f6a69f94475d122c"),"held-out disagreements changed"
    rows=[]
    for line in src.read_text().splitlines():
        g,d,b,v,fen=line.split("\t")
        rows.append((groups[4+(int(g)-1)//2],max(5,int(d)+3),int(b),int(v),fen,"RFP" if int(d) else "Q"))
    requests=dict.fromkeys((d,fen) for _,d,_,_,fen,_ in rows)
    if run: labels=judge(requests,src)
    else: labels=dict(zip(requests,src.with_suffix(".labels").read_text().splitlines(),strict=True))
    assert sha(src.with_suffix(".labels")).startswith("a12fbb9128539b01"),"held-out labels changed"
    errors={k:[0]*7 for k in families}
    breakdown={kind:[[0,0] for _ in range(7)] for kind in ("Q","RFP")}
    # Interpretation only, after the primary test. These readers were selected
    # on disagreement; an always-cut answer here is not a policy for all nodes.
    diagnostic={kind:[0]*5 for kind in breakdown}
    resolved=0
    for family,d,beta,choices,fen,kind in rows:
        x,y,_=labels[d,fen].split()
        if x=="x" or (int(x)>=beta)!=(int(y)>=beta): continue
        resolved+=1
        truth=int(x)>=beta
        old,fit=choices&1,(choices>>6)&1
        adds=(1,fit,fit and not old,fit and not old and not truth,not truth)
        diagnostic[kind]=[v+int(inc) for v,inc in zip(diagnostic[kind],adds)]
        for i in range(7):
            if (choices>>i&1)!=truth:
                errors[family][i]+=1
                breakdown[kind][i][int(truth)]+=1
    print("Differ",len(rows),"resolved",resolved,"unresolved",len(rows)-resolved)
    rng=random.Random(20261230)
    boots=[rng.choices(families,k=len(families)) for _ in range(4000)]
    for i,name in enumerate(("apply","fixed","half","3/4","5/4","shuffled","fit")):
        diff={f:v[i]-v[-1] for f,v in errors.items()}
        draws=sorted(sum(diff[f] for f in keys) for keys in boots)
        total=sum(e[i] for e in errors.values())
        assert total==sum(sum(t[i]) for t in breakdown.values())
        print(name,total,"errors, fit prevents",sum(diff.values()),draws[99],draws[3900],
              "false/missed", {kind:b[i] for kind,b in breakdown.items()})
    print("Disputed cases only: resolved, fitted cuts, additional cuts, false additional, always-cut errors",diagnostic)
    (OUT/"family-errors.json").write_text(json.dumps(errors,indent=1))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--recount",action="store_true")
    trial(not p.parse_args().recount)
