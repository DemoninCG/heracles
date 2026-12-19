"""R06: exercise one frozen program at training depth on the public starts."""
import gzip
import json
import shutil
import sys

from common import OUT, ROOT, TMP, digest, load, save
from compare import interval
import play


def choices(stage):
    assert stage=="transfer"
    return ["synth"],play.panel.verify()


original=play.config


def config(stage,keys):
    cfg=original(stage,keys)
    cfg["files"].update({str(f):digest(f) for f in (ROOT/"R06.md",ROOT/"transfer.py")})
    return cfg


def prepare():
    # Keep clone and probe paths private even if another match is running.
    d=TMP/"deeper"
    for arm in load(play.BUILD)["arms"]:
        dest=d/arm
        dest.mkdir(parents=True,exist_ok=True)
        for f in ("search.c","engine_unity.c","player.so"):
            if not (dest/f).exists():
                shutil.copyfile(TMP/arm/f,dest/f)
            assert digest(TMP/arm/f)==digest(dest/f)
    play.TMP=d
    play.NODES=16384
    play.config=config
    play.choices=choices


def divergence(stage,k):
    run=load(OUT/f"{stage}-run.json")
    f=OUT/f"{stage}-{k}.jsonl.gz"
    assert run["records"][k]==digest(f)
    out=[]
    with gzip.open(f) as stream:
        for r in map(json.loads,stream):
            a,b=sorted(r["games"],key=lambda g:g["white"])
            i=0
            change=0
            for j,(x,y) in enumerate(zip(a["turns"],b["turns"]),1):
                if x[0]!=y[0]:
                    i=j
                    break
                if not change and x[1:3]!=y[1:3]:
                    change=j
            p=(a["score"]+b["score"])/2
            if not i:
                assert p==.5 and len(a["turns"])==len(b["turns"])
            out.append([i,change,p])
    assert len(out)==512
    return out


def exposure(rows):
    return dict(same=sum(i==0 for i,_,_ in rows),
                within={str(n):sum(0<i<=n for i,_,_ in rows) for n in (1,10,20,40)},
                earlier_score_or_depth=sum(j!=0 for _,j,_ in rows),
                before_switch=sum(bool(i and j) for i,j,_ in rows))


def contrast():
    panels={k:divergence("screen",k) for k in load(OUT/"screen-result.json")}
    panels["deep"]=divergence("transfer","synth")
    a,b=panels["synth"],panels["deep"]
    diff=interval([y[2]-x[2] for x,y in zip(a,b,strict=True)],1)
    changes=interval([int(0<y[0]<=20)-int(0<x[0]<=20) for x,y in zip(a,b,strict=True)],1)
    result=dict(script=digest(ROOT/"transfer.py"),exposure={k:exposure(r) for k,r in panels.items()},
                interaction=diff,within20=changes)
    path=OUT/"exposure.json"
    if path.exists():
        assert result==load(path)
    else:
        save(path,result)
    print(result)


if __name__=="__main__":
    prepare()
    for arg in sys.argv[1:]:
        if arg=="contrast":
            contrast()
        else:
            play.run("transfer",int(arg))
            play.audit("transfer",int(arg))
