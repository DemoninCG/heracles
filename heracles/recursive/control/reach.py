"""Opportunity check, independent of game selection (one seeded fork per tune leg).

Deploy each entire rule over the next search. How often is it used? Do
the short screen and 98k have similar traffic? Charge counts to iteration
8 at 98k, using the submitted total if forced, interrupted or mated earlier.
Not an Elo proxy. No training, selection or rerouting on these measurements.
"""
import json
import multiprocessing as mp
import random
import subprocess as sp
import sys

from common import OUT, ROOT, SOURCE, TMP, digest, lab, load, pins, save
from price import read
from study import driver

SEED=321921
CALLS=r"""
static unsigned eight;
static void iteration(int depth, Score s, uint32_t n, uint32_t ticks, HMove m)
{
    (void)s; (void)ticks; (void)m;
    if (depth==8) eight=n;
}

static void probe(void)
{
    snapshot();
    printf("[");
    for (int i=0;i<3;i++) {
        SearchLimits lim={.max_nodes=i==0 ? 1536 : i==1 ? 16384 : 98304,.info_fn=iteration};
        SearchResult r;
        restore();
        eight=changes=calls=0;
        active=1;
        search_go(&live,&lim,&r);
        active=0;
        char u[8]; move_to_str(r.best_move,u);
        if (i) printf(",");
        printf("[\"%s\",%d,%d,%u,%u,%u,%u]",u,r.score,r.depth,r.nodes,calls,changes,eight);
    }
    puts("]");
    restore();
}
"""


def build(k,v):
    s=TMP/k/"search.c"
    assert v["source"]==digest(s)
    original=s.read_text()
    # No behavioral differences while reconstructing historical X01.
    if k=="X":
        text=original
    elif k=="retry":
        text=lab.edit(original,"if (nd > depth - 1 - R)","""if (!active) nd=depth-1;
                            if (active) { calls++; changes+=nd!=depth-1; }
                            if (nd > depth - 1 - R)""")
    elif k=="alpha":
        text=lab.edit(original,">-SCORE_MATE_IN_MAX) depth--;",
                      ">-SCORE_MATE_IN_MAX && active) { calls++; changes++; depth--; }")
    else:
        text=lab.edit(original,"if (!raised &&","if (active && !raised &&")
        text=lab.edit(text,"depth -= reduce;","calls++; changes+=reduce; depth -= reduce;")
    f=TMP/f"reach-{k}.c"
    f.write_text(driver(CALLS,"static unsigned active,calls,changes;\n"+text))
    exe=lab.compile_c("control/reach-"+k,f,SOURCE)
    return [digest(f),digest(exe)]


def jobs():
    rng=random.Random(SEED)
    for cmds,rows in lab.histories("tune"):
        if rows:
            i=rng.randrange(len(rows))
            lines=cmds.split("*\n")
            yield "".join(lines[:i+1])+"*\n"+"".join(lines[i+1:]),rows[i][:3]


def one(task):
    k,cmds=task
    return json.loads(sp.check_output([TMP/("reach-"+k)],input=cmds,text=True))


def summarize(d):
    ref=d["rows"]["X"]
    prev={tuple(r[:3]):r for r in read("tune")}
    for key,a in zip(d["keys"],ref,strict=True):
        r=prev[tuple(key)]
        assert a[0][:4]==r[4] and a[1][:4]==r[5]
    summary={}
    for k,rows in d["rows"].items():
        out={}
        for i,budget in enumerate([1536,16384,98304]):
            v=[a[i] for a in rows]
            out[str(budget)]=dict(n=len(v),used=sum(a[5]>0 for a in v),
                changed=sum(a[0]!=b[i][0] for a,b in zip(v,ref,strict=True)),
                calls=sum(a[4] for a in v),actions=sum(a[5] for a in v),
                depth=sum(a[2] for a in v)/len(v),reached8=sum(a[6]>0 for a in v),
                work8=sum(a[6] or a[3] for a in v))
        summary[k]=out
    return summary


if __name__=="__main__":
    pins()
    arms=load(OUT/"build.json")["arms"]
    builds={k:build(k,v) for k,v in arms.items()}
    cmds,keys=zip(*jobs())
    with mp.Pool(int(sys.argv[1])) as pool:
        rows={k:pool.map(one,[(k,c) for c in cmds],chunksize=2) for k in arms}
    data=dict(seed=SEED,inputs=builds,script=digest(ROOT/"reach.py"),keys=keys,rows=rows)
    summary=summarize(data)
    save(OUT/"reach.json.gz",data)
    save(OUT/"reach-stats.json",summary)
    for k,v in summary.items():
        print(k,[(a["used"],a["changed"],a["work8"]) for a in v.values()])
