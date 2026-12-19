"""Split carry.py's residual state into persistent move-ordering tables."""
import json
import shutil
import subprocess as sp
import sys

from common import OUT, ROOT, SOURCE, TMP, digest, lab, load, pins, save
from carry import histories

PARTS={"now":1,"tt":2,"eval":4,"quiet":8,"capture":16,"counter":32,"rest":64,"ordering":56}
MASKS=[0,*PARTS.values(),*(127^m for m in PARTS.values()),127]
PANELS={"synth":("screen","synth",1536),"L":("screen","L",1536),
        "deep":("transfer","synth",16384)}


def harness():
    # Use the original restore for caches, rule and residual. Override the
    # three persistent tables explicitly before search_go ages quiet history.
    helper="""
static void transplant(int mask)
{
    mix((mask&7) | ((mask&64) ? 8 : 0));
    memcpy(g_ctx.history,before[!!(mask&8)].ctx.history,sizeof g_ctx.history);
    memcpy(g_ctx.cap_hist,before[!!(mask&16)].ctx.cap_hist,sizeof g_ctx.cap_hist);
    memcpy(g_ctx.countermove,before[!!(mask&32)].ctx.countermove,sizeof g_ctx.countermove);
}
"""
    text=lab.edit((ROOT/"carry.c").read_text(),"int main(void)",helper+"\nint main(void)")
    text=lab.edit(text,"cap==1536","(cap==1536 || cap==16384)")
    text=lab.edit(text,"j<16",f"j<{len(MASKS)}")
    values=",".join(map(str,MASKS))
    return lab.edit(text,"mix(j);",f"transplant((const int[]){{{values}}}[j]);")


def collect(key):
    stage,k,cap=PANELS[key]
    src=TMP/k/"search.c"
    build=load(OUT/"build.json")
    assert digest(src)==build["arms"][k]["source"] and digest(ROOT/"host.c")==build["host"]
    ledger=OUT/f"{stage}-{k}.jsonl.gz"
    result=OUT/f"{stage}-result.json"
    assert load(result)[k]["pairs"]==512 and digest(ledger)==load(OUT/f"{stage}-run.json")["records"][k]
    inputs=[ROOT/f for f in ("host.c","carry.c","carry.py","state_swap.py","history.md")]
    work=TMP/("history-"+key)
    work.mkdir(exist_ok=True)
    shutil.copyfile(SOURCE/"engine_unity.c",work/"engine_unity.c")
    (work/"search.c").write_text(lab.edit(src.read_text(),"if (!raised &&","if (gate_now && !raised &&"))
    test=work/"replay.c"
    test.write_text(harness())
    exe=lab.compile_c("control/history-"+key+"/swap",test,work,["-I",str(ROOT),"-I",str(SOURCE)])
    jobs=list(histories(ledger))
    commands="".join((f"! {line.split()[1]} {cap}" if line.startswith("!") else line)+"\n"
                     for cmds,_,_ in jobs for line in cmds)
    lines=sp.check_output([exe],input=commands,text=True).splitlines()
    records=[]
    if stage=="screen":
        old=OUT/f"carry-{k}.json.gz"
        inputs.append(old)
        prev={(i,j):rows for i,j,rows in load(old)["rows"]}
    for got,(cmds,ident,want) in zip(map(json.loads,lines),jobs,strict=True):
        assert len(got)==len(MASKS) and want==[got[0],got[-1]]
        assert sum(c.startswith("?") for c in cmds)==2*(ident[1]//2)
        if stage=="screen":
            reference=prev.pop(tuple(ident))
            for mask,v in zip(MASKS,got,strict=True):
                if (mask&120) in (0,120):
                    assert reference[mask&15]==v
        records.append([*ident,got])
    assert stage!="screen" or not prev
    inputs.extend((src,test,exe,ledger,result,OUT/"build.json"))
    return dict(inputs={f.name:digest(f) for f in inputs},cap=cap,masks=MASKS,rows=records)


def stats(data):
    cases=data["rows"]
    def count(rows):
        by_mask={}
        for j,m in enumerate(MASKS):
            x=sum(v[j][0]==v[0][0] for i,t,v in rows)
            y=sum(v[j][0]==v[-1][0] for i,t,v in rows)
            by_mask[str(m)]=[x,y,len(rows)-x-y]
        return dict(n=len(rows),by_mask=by_mask)
    return dict(all=count(cases),warm=count([r for r in cases if r[1]>=2]),
                replays=sum(2*(j//2) for _,j,_ in cases))


def summarize():
    from compare import interval
    data={k:load(OUT/f"history-{k}.json.gz") for k in PANELS}
    for d in data.values():
        assert d["masks"]==MASKS
        if "history.py" in d["inputs"]:
            assert d["inputs"]["history.py"]==digest(OUT/"history.py.orig")
        else:
            assert d["inputs"]["state_swap.py"]==digest(ROOT/"state_swap.py")
    changes={}
    for mask in (1,126):
        def matched(k):
            return {i for i,j,v in data[k]["rows"] if v[MASKS.index(mask)][0]==v[-1][0]}
        a,b=matched("synth"),matched("deep")
        changes[str(mask)]=interval([int(i in b)-int(i in a) for i in range(512)],1)
    result=dict(parts=PARTS,stats={k:stats(d) for k,d in data.items()},changes=changes)
    path=OUT/"history.json"
    if path.exists():
        assert load(path)==result
    else:
        save(path,result)
    print(changes)


if __name__=="__main__":
    pins()
    for key in sys.argv[1:]:
        if key=="summary":
            summarize()
        else:
            d=collect(key)
            save(OUT/f"history-{key}.json.gz",d)
            print(key,stats(d))
