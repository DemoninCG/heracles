"""R23. Hold both sides to their own and each other's selected levels."""
import subprocess as sp
import sys

import numpy as np

from whole import ARMS, MODEL, TRACE, Trials, ratio
from paths import HERE, OUT, SOURCE, WORK, digest, edit, jobs, lab, load, save, scope
from limit import gentle
from inputs import BASE, driver

PLAN="d32c94d5ee91dc1d60425bf1df17480f6d006424e0853af54bcb13db26cd9b58"
TAPE=OUT/"reverse.json.gz"
RUN=r"""
static int target;
static void probe(void)
{
    snapshot();
    SearchLimits lim={.max_depth=target,.max_nodes=393216,.info_fn=iteration};
    SearchResult r;
    search_go(&live,&lim,&r);
    char u[8];
    move_to_str(r.best_move,u);
    printf("%s %d %d %u\n",u,r.score,r.depth,r.nodes);
    restore();
}
"""


def replay(d,locks):
    hook=(HERE/"whole.h").read_text().split("static int play")[0]
    text=edit(driver(hook+RUN,BASE),"int main(void)\n{","""int main(int argc,char **argv)
{
    assert(argc==2);
    target=atoi(argv[1]);""")
    src=WORK/"reverse.c"
    src.write_text(text)
    exe=lab.compile_c("caller/reverse",src,SOURCE)
    inputs=locks|{p.name:digest(p) for p in (exe,src,HERE/"reverse.py",HERE/"R23.md",
                     HERE/"whole.h",TRACE,SOURCE/"search.c",MODEL,OUT/"check.json.gz")}
    records=[]
    for (key,cmd),row in zip(jobs("check"),d["rows"],strict=True):
        assert list(key)==row[:3]
        visits=row[3]
        target=max(len(a[0][-1]) for a in visits[3:])
        if target<=len(visits[0][0][-1]):
            continue
        lines=sp.check_output([exe,str(target)],input=cmd,text=True).splitlines()
        u,s,depth,n=lines.pop().split()
        trace=[list(map(int,x[2:].split())) for x in lines]
        assert int(depth)==len(trace)<=target and (int(depth)==target or int(n)==393216 or abs(int(s))>30000)
        for arm in visits[:3]:
            for old in arm:
                size=min(len(trace),len(old[-1]))
                assert trace[:size]==old[-1][:size]
        records.append([*key,target,u,int(s),int(depth),int(n),trace])
    print(len(records),"replays",sum(r[7]==393216 for r in records),"count stops",
          sum(r[6]<r[3] and r[7]<393216 for r in records),"mates",flush=True)
    save(TAPE,dict(group=scope(),inputs=inputs,rows=records))


def compare(a,x,pairs,valid,projections=None):
    groups,idx=np.unique(pairs[valid],return_inverse=True)
    def measure(v):
        return ratio(np.bincount(idx,weights=v[valid]),np.bincount(idx,weights=x[valid]),100)
    result=dict(legs=int(valid.sum()),groups=len(groups),counts=[int(v[valid].sum()) for v in (a,x)],
                actual=measure(a-x))
    if projections is not None:
        result.update(projected=[measure(p) for p in projections],
                      residual=[measure(a-x-p) for p in projections])
    return result


def report(d):
    extended={tuple(r[:3]):r[-1] for r in load(TAPE)["rows"]}
    rows=d["rows"]
    inputs=load(OUT/"check.json.gz")["rows"]
    assert [r[:3] for r in inputs]==[r[:3] for r in rows]
    pairs=np.array([r[0] for r in rows])
    leg=np.repeat(np.arange(len(rows)),[len(r[-1]) for r in inputs])
    at=np.array([v[8] for r in inputs for v in r[-1]])
    data=Trials("check")
    programs=load(MODEL)["programs"]
    table={}
    for j,name in enumerate(ARMS[3:],3):
        work=np.zeros((12,len(rows)),dtype=np.int64)
        for i,(*key,visits) in enumerate(rows):
            x,a=visits[0][0],visits[j][0]
            dx,da=len(x[-1]),len(a[-1])
            if not dx:
                continue
            assert da
            def price(trace,depth):
                return trace[depth-1][2] if len(trace)>=depth else 0
            work[:6,i]=[price(trace,depth) for depth in (dx,da,min(dx,da))
                        for trace in (visits[j][-1][-1],extended.get(tuple(key),x[-1]))]
            for column,depth in enumerate((8,10,12)):
                for z,v in enumerate((a,x)):
                    work[6+2*column+z,i]=price(v[-1],depth) or (98304 if v[3]==98304 else 0)
        ax,xx,aa,xa,am,xm=work[:6]
        complete=(ax>0)&(xa>0)
        common=xm>0
        assert common.sum()==510 and np.all(am[common]>0)
        mask=at<xm[leg]
        assert np.all(at[mask]+data.initial[1,mask]<=xm[leg[mask]])
        action=data.action(name,programs[name])
        extra=(data.cost[:,data.ix,action]-data.initial)*data.w*64
        projected=np.array([np.bincount(leg[mask],weights=v[mask],minlength=len(rows))
                            for v in extra],dtype=np.int64)
        table[name]=out=dict(X=compare(ax,xx,pairs,complete),A=compare(aa,xa,pairs,complete),
                             pooled=compare(ax+aa,xx+xa,pairs,complete),
                             common=compare(am,xm,pairs,common,projected))
        out["common"]["used"]=int(mask.sum())
        for column,depth in enumerate((8,10,12)):
            a,x=work[6+2*column:8+2*column]
            use=(a>0)&(x>0)
            fixed=compare(a,x,pairs,use)
            fixed["capped"]=[int((v[use]==98304).sum()) for v in (a,x)]
            out[str(depth)]=fixed
        print(name,int(complete.sum()),{k:[round(v,3) for v in r["actual"]] for k,r in out.items()},
              out["common"]["residual"])
    save(OUT/"reverse.json",dict(source=digest(TAPE),group=scope(),table=table))


if __name__=="__main__":
    locked=gentle()
    assert digest(HERE/"R23.md")==PLAN
    d=load(TRACE)
    assert digest(TRACE)==load(OUT/"roots.json")["source"]
    assert d["arms"]==ARMS
    if sys.argv[1:]!=["summary"]:
        replay(d,locked)
    report(d)
