"""Post hoc: why did almost all the short pairs eventually diverge?

Use only the closed R05 screen: the best local rule and the game nominee.
At their first different move transplant each engine's past states into
the other's current search. This measures influence, not which move wins.
"""
import gzip
import json
import shutil
import subprocess as sp
import sys

from common import OUT, ROOT, SOURCE, TMP, digest, lab, load, pins, save


def histories(ledger):
    with gzip.open(ledger) as f:
        for i,r in enumerate(map(json.loads,f)):
            assert r["idx"]==i
            a,b=sorted(r["games"],key=lambda g:g["white"])
            j=next((j for j,(x,y) in enumerate(zip(a["turns"],b["turns"])) if x[0]!=y[0]),None)
            if j is None:
                assert len(a["turns"])==len(b["turns"])
                continue
            cmd=[]
            target=[]
            for active in (0,1):
                # Find the leg where the side due at j uses this engine.
                player,= [g for g in (a,b) if (g["white"]^(j%2))==1-active]
                cmd.append(f"! {active} 1536")
                cmd.extend("+ "+m for m in r["prefix"])
                for t,v in enumerate(player["turns"][:j]):
                    if t%2==j%2:
                        cmd.append("? "+" ".join(map(str,v)))
                    cmd.append("+ "+v[0])
                cmd.append("*")
                target.append(player["turns"][j])
            yield cmd,[i,j],target


def collect(k):
    source=TMP/k/"search.c"
    inputs=[ROOT/"carry.c",ROOT/"carry.py",ROOT/"host.c",OUT/"build.json",source]
    b=load(OUT/"build.json")
    assert digest(source)==b["arms"][k]["source"] and digest(ROOT/"host.c")==b["host"]
    folder=TMP/("carry-"+k)
    folder.mkdir(exist_ok=True)
    shutil.copyfile(SOURCE/"engine_unity.c",folder/"engine_unity.c")
    (folder/"search.c").write_text(lab.edit(source.read_text(),"if (!raised &&","if (gate_now && !raised &&"))
    exe=lab.compile_c("control/carry-"+k+"/swap",ROOT/"carry.c",folder,["-I",str(SOURCE)])
    ledger=OUT/f"screen-{k}.jsonl.gz"
    assert digest(ledger)==load(OUT/"screen-run.json")["records"][k]
    jobs=list(histories(ledger))
    commands="".join(line+"\n" for cmds,_,_ in jobs for line in cmds)
    lines=sp.check_output([exe],input=commands,text=True).splitlines()
    records=[]
    for got,(cmds,key,want) in zip(map(json.loads,lines),jobs,strict=True):
        assert len(got)==16 and want==[got[0],got[15]]
        assert sum(v.startswith("?") for v in cmds)==2*(key[1]//2)
        records.append([*key,got])
    return dict(inputs={p.name:digest(p) for p in inputs+[ledger,exe]},rows=records)


def stats(data):
    moves=[[r[0] for r in rows] for _,_,rows in data["rows"]]
    assert all(a[0]!=a[15] for a in moves)
    by_mask={str(i):dict(X=sum(a[i]==a[0] for a in moves),new=sum(a[i]==a[15] for a in moves),
                         third=sum(a[i] not in (a[0],a[15]) for a in moves)) for i in range(16)}
    relevant={name:sum(any(a[i]!=a[i^bit] for i in range(16) if i&bit) for a in moves)
              for bit,name in ((1,"now"),(2,"tt"),(4,"eval"),(8,"other"))}
    return dict(n=len(moves),warm=sum(2*(j//2) for _,j,_ in data["rows"]),
                by_mask=by_mask,relevant=relevant)


if __name__=="__main__":
    pins()
    result={}
    for k in ("synth",load(OUT/"nomination.json")["arm"]):
        path=OUT/f"carry-{k}.json.gz"
        if "collect" in sys.argv:
            save(path,collect(k))
        d=load(path)
        assert d["inputs"]["carry.py"]==digest(ROOT/"carry.py")
        result[k]=s=stats(d)
        print(k,s["n"],s["relevant"],[s["by_mask"][str(i)] for i in (1,2,4,8,14)])
    dst=OUT/"carry.json"
    if dst.exists():
        assert result==load(dst)
    else:
        save(dst,result)
