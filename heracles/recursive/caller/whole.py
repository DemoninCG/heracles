"""R22. Deploy eight controls on matched histories and test single-edit accounting."""
from collections import Counter
from itertools import product
import subprocess as sp
import sys

import numpy as np

# Resolve this directory's fitter before lab.py puts the R01 lab on sys.path.
from fit import MODEL, Trials, code, ratio
from paths import (HERE, OLD, OUT, PRIOR, SOURCE, WORK, digest, edit, jobs, lab,
                   load, save, scope)
from limit import gentle
from encode import tables
from inputs import driver
from policy import compact

PLAN="8759f42669a0a92fde49d049996069abda5350d3a91bc84721c24bb6ef2eb318"
ARMS=["X","minus","plus","CC-curve","CS-curve","CS-history","CS-state",
      "PS-curve","PS-history","PS-HS","PS-HK"]
PAIRS=[("CS-curve","CC-curve"),("PS-curve","CC-curve"),("PS-curve","CS-curve"),
       ("CS-state","CS-curve"),("CS-state","CS-history"),("PS-HS","PS-HK")]
TRACE=OUT/"roots.json.gz"


def emit(programs,steps):
    kinds=["curve","history","state","HS","HK"]
    def braces(x):
        return "{"+",".join(map(braces,x))+"}" if isinstance(x,list) else str(x)
    def array(t,name,rows):
        return "static const "+t+" "+name+"="+braces(rows)+";\n"
    raw=[dict(family="curve",masks=[],readout=[[0]*4])]*3+[programs[arm] for arm in ARMS[3:]]
    truth=[]
    for p in raw:
        truth.append([p["readout"][code(p["family"],p["masks"],0,h,s,k)][d]
                      for h,s,k,d in product(range(4),repeat=4)])
    assert steps[4]==[1]*4
    return (f"enum {{ ARMS={len(ARMS)} }};\n"
            +array("uint8_t","transition[5][4]",steps)
            +array("uint8_t","kind[ARMS]",[kinds.index(p["family"]) for p in raw])
            +array("uint8_t","left[ARMS]",[(p["masks"] or [0,0])[0] for p in raw])
            +array("uint8_t","right[ARMS]",[(p["masks"] or [0,0])[1] for p in raw])
            +array("int16_t","readout[ARMS][4][4]",[p["readout"] for p in raw])
            +array("int16_t","expanded[ARMS][256]",truth))


def build():
    locks=gentle()
    assert digest(HERE/"R22.md")==PLAN
    models=load(MODEL)
    assert digest(HERE/"fit.py")==models["inputs"]["fit.py"]
    steps=load(PRIOR/"policies.json")["programs"]["joint"]["steps"]
    # Read a logical symbol from the packed R17 machine. An owner
    # mismatch is state 1, which can now emit a NONZERO number.
    packed=tables(dict(steps=steps,decode=range(4)))
    packed=edit(packed,"delta<4 ? rc_number[delta] : 0","delta<4 ? rc_number[delta] : 1")
    header=emit(models["programs"],steps)+(HERE/"match.h").read_text()
    s=edit(compact(),(OLD/"byte.h").read_text(),packed+header)
    s=edit(s,"if (row) rc_write(","if (row) update_both(g_ctx.reply,",2)
    reset="rc_age(g_ctx.reply);"
    s=edit(s,reset,reset+"\n        memset(shadow_tag,0,sizeof shadow_tag);")
    s=edit(s,"int d_idx = (depth < 64)","int expected=-1;\n                            int d_idx = (depth < 64)")
    s=edit(s,"rc_read(row[MV_TO64(m)], prior, moved_pc)",
           "lookup(g_ctx.reply,&row[MV_TO64(m)],prior,moved_pc,depth,hval,R-child_chk,&expected)")
    clamp="if (R > depth - 2) R = depth - 2;"
    s=edit(s,clamp,clamp+"\n                            if (eligible) assert(expected==R);")
    src=WORK/"whole.c"
    src.write_text(driver((HERE/"whole.h").read_text(),s))
    exe=lab.compile_c("caller/whole",src,SOURCE)
    return exe,locks|{p.name:digest(p) for p in (HERE/"R22.md",HERE/"whole.py",HERE/"whole.h",
              HERE/"match.h",MODEL,OUT/"check.json.gz",SOURCE/"search.c",src,exe)}


def run():
    exe,inputs=build()
    history=load(OLD/"check.json.gz")
    rows=[]
    for (key,cmd),prior in zip(jobs("check"),history["rows"],strict=True):
        assert list(key)==prior[:3]
        trace=[]
        visits=[[] for _ in ARMS]
        for line in sp.check_output([exe],input=cmd,text=True).splitlines():
            if line.startswith("@"):
                trace.append(list(map(int,line[2:].split())))
                continue
            arm,d,m,*end=line.split()
            fields=[m,*map(int,end)]
            if prior[3][3]==1:
                # X01 returns depth 1 for a forced reply before iterative deepening.
                assert not trace and fields==prior[3]+[0,0,0]
            else:
                assert [v[0] for v in trace]==list(range(1,fields[2]+1)),(key,arm,fields,trace)
            if int(d):
                orig,=visits[int(arm)]
                assert int(d)==visits[0][0][2] and trace[:len(orig[-1])]==orig[-1]
            visits[int(arm)].append(fields+[trace])
            trace=[]
        assert visits[0][0][:4]==prior[3] and visits[0][0][4]==prior[4]+sum(v[-1] for v in prior[5])
        assert all(len(v)==1+(v[0][2]<prior[3][2]) for v in visits)
        rows.append([*key,visits])
    assert len(rows)==512
    save(TRACE,dict(inputs=inputs,group=scope(),arms=ARMS,rows=rows))


def summary():
    data=Trials("check")
    models=load(MODEL)["programs"]
    d=load(TRACE)
    assert d["arms"]==ARMS
    legs=d["rows"]
    rows=load(OUT/"check.json.gz")["rows"]
    assert [r[:3] for r in legs]==[r[:3] for r in rows]
    root=np.repeat(np.arange(len(legs)),[len(r[-1]) for r in rows])
    at=np.array([e[8] for r in rows for e in r[-1]])
    pairs=np.array([r[0] for r in rows])
    target=np.array([len(r[3][0][0][-1]) for r in legs])
    count=np.zeros((len(ARMS),len(legs)),dtype=np.int64)
    assert [r[:3] for i,r in enumerate(legs) if not target[i]]==[[823,0,16],[1021,0,17]]
    table={}
    moves=[]
    projected={}
    for j,name in enumerate(ARMS):
        tally=Counter()
        subs=[]
        for i,(_,_,_,visits) in enumerate(legs):
            old=visits[0][0]
            new=visits[j][0]
            subs.append(new[0])
            trace=visits[j][-1][-1]
            if 0<target[i]<=len(trace):
                count[j,i]=trace[target[i]-1][2]
            tally.update(move=new[0]!=old[0],score=new[1]!=old[1],depth=new[2]!=old[2],
                         shallower=new[2]<old[2],deeper=new[2]>old[2],iterations=len(new[-1]),
                         queries=new[4],less=new[5],more=new[6],extra=len(visits[j])-1,
                         missing=not count[j,i],cap_hit=visits[j][-1][3]==393216,
                         forced=not target[i],
                         mate_stop=bool(target[i]) and not count[j,i] and visits[j][-1][3]<393216)
        moves.append(subs)
        if not j:
            use=at<count[0,root]
            assert all(at[use]+data.initial[1,use]<=count[0,root[use]])
        if name in models:
            a=data.action(name,models[name])
            delta=(data.cost[:,data.ix,a]-data.initial)*data.w*64
            projected[name]=np.zeros((2,len(legs)),dtype=np.int64)
            for k in range(2):
                np.add.at(projected[name][k],root[use],delta[k,use])
        else:
            projected[name]=np.zeros((2,len(legs)),dtype=np.int64)
        table[name]=dict(tally)
    comparisons={}
    for a,b in [(name,"X") for name in ARMS[1:]]+PAIRS:
        j,k=ARMS.index(a),ARMS.index(b)
        valid=(count[j]>0)&(count[k]>0)
        groups,idx=np.unique(pairs[valid],return_inverse=True)
        def rel(x,y):
            def agg(z):
                return np.bincount(idx,weights=z[valid])
            return ratio(agg(x),agg(y),100)
        changes=sum(x!=y for x,y in zip(moves[j],moves[k]))
        metrics=dict(available=int(valid.sum()),groups=len(groups),moves=changes,
                     counts=[int(v[valid].sum()) for v in (count[j],count[k])],
                     actual=rel(count[j]-count[k],count[k]))
        if a in models and b=="X":
            metrics["child"],metrics["suffix"]=[rel(x,count[0]) for x in projected[a]]
            # Same openings and denominator. The two marginal intervals
            # alone don't tell how well a projection tracked actual work.
            metrics["residual"]=[rel(count[j]-count[0]-x,count[0]) for x in projected[a]]
        comparisons[a+"/"+b]=metrics
        print(a,b,changes,metrics["counts"],*[[round(q,3) for q in metrics[t]]
                                            for t in ("actual","child","suffix") if t in metrics])
    save(OUT/"roots.json",dict(source=digest(TRACE),group=scope(),table=table,
                               contrasts=comparisons,used=int(use.sum())))


if __name__=="__main__":
    if sys.argv[1:]==["summary"]:
        gentle()
    else:
        assert not sys.argv[1:]
        run()
    summary()
