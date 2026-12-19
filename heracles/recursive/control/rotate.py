"""Post hoc R05 order check. Reversing five options left synth at T8 both times.

Rotate by two positions. Preserve labels and task; change only which
program appears in each slot. Keep the first two trials, no voting on
game eligibility. This is an order diagnostic, not independent replication.
"""
from common import OUT, load, save
from proposals import calls, run


if __name__=="__main__":
    ref=load(OUT/"order-0.json")
    names=list(ref.values())
    keys=list(ref)
    assert names==["single","pair","synth","S","L"]
    rotated=dict(zip(keys,names[2:]+names[:2],strict=True))
    save(OUT/"order-2.json",rotated)
    jobs={}
    for k,j,_ in calls("routes"):
        if k.endswith("-0"):
            head,*rows=j["text"].rsplit("\n",5)
            text={ref[line.split()[0]]:line.split(" ",1)[1] for line in rows}
            prompt="\n".join([head]+[key+" "+text[v] for key,v in rotated.items()])
            jobs[k[:-1]+"2"]=dict(j,text=prompt)
    run("rotated",jobs)
