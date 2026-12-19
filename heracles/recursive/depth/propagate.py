"""R19. Isolate the post-clamp choice, then measure sibling and root responses."""
from collections import Counter, defaultdict
import json
import subprocess as sp

import numpy as np

from depth_io import (HERE, OLD, OUT, SOURCE, WORK, digest, edit, jobs, lab, load,
                      pins, reduction, save, scope)
from inputs import BASE, driver
from automata import execute
from budget import ratio


def build():
    locks=pins()
    assert digest(HERE/"R19.md")=="e7d4c7ead1321ae7e6300eef4251e5e594f685e612720eb705b983348e131a21"
    marker="static SearchCtx g_ctx;"
    s=edit(BASE,marker,marker+"\n"+(HERE/"single.h").read_text())
    s=edit(s,"    int stage = STG_TT;","    int observed=0;\n    int stage = STG_TT;")
    s=edit(s,"                        int R = 0;","                        int R = 0, site=0;")
    marker="R -= (int)(hval >> 11);"
    s=edit(s,marker,"""if (armed && node_count()==goal.at)
                                    observed=site=locate(b,ply,m,legal,alpha,beta,hval,R-child_chk,depth-2);
                                """+marker)
    marker="if (R > depth - 2) R = depth - 2;"
    s=edit(s,marker,marker+"""
                            if (site) {
                                assert(R==goal.old);
                                if (replace) R=goal.next;
                            }""")
    marker="if (R > 0 && sc > alpha && !g_ctx.stopped)"
    s=edit(s,marker,"if (site) initial=sc;\n                        "+marker)
    marker="if (sc > alpha && sc < beta && !g_ctx.stopped)"
    s=edit(s,marker,"""if (site && !g_ctx.stopped) {
                            child_done=1; child_score=sc;
                            child_work=node_count()-goal.at;
                        }
                        """+marker)
    marker="    g_ctx.child_best[ply] = best_move;"
    s=edit(s,marker,"""    if (observed) {
        cutoff_done=1; parent_score=best_score; parent_best=best_move;
        parent_work=node_count()-goal.at; more=legal-ordinal;
    }
"""+marker)
    src=WORK/"single.c"
    src.write_text(driver((HERE/"continue.c").read_text(),s))
    exe=lab.compile_c("depth/single",src,SOURCE)
    return exe,locks|{p.name:digest(p) for p in (src,exe,HERE/"single.h",HERE/"continue.c",
                     HERE/"propagate.py",HERE/"R19.md",OUT/"policies.json",OUT/"check.json.gz",
                     OUT/"deployed.json.gz",SOURCE/"search.c")}


def select(samples,values):
    pool=defaultdict(list)
    targets=[]
    for v in samples:
        serial,idx,h,r,cap,at=v[:6]
        beta=v[10]
        a=reduction(h,r,cap,0)
        b=reduction(h,r,cap,values[idx][cap-1])
        if a==b:
            continue
        key=cap,a,b
        if (v[12+3*a]>=beta)!=(v[12+3*b]>=beta):
            targets.append((key,v))
        else:
            pool[key].append(v)
    for key,v in targets:
        options=pool[key]
        control=None
        if options:
            control=min(options,key=lambda x:(abs(x[5]-v[5]),x[0]))
            options.remove(control)
        yield v,control,key[1:]


def add(count,rec,old,all_sites):
    _,_,_,_,gain,_,a,b=rec
    count["n"]+=1
    count["child_stopped"]+=a[0] is None or b[0] is None
    if a[1] and b[1]:
        count["completed"]+=1
        count["parent_found"]+=a[1][1]<rec[3]<=b[1][1]
        count["parent_lost"]+=b[1][1]<rec[3]<=a[1][1]
        count["later"]+=bool((a[1][3] and a[1][1]>=rec[3]) or (b[1][3] and b[1][1]>=rec[3]))
    new=b[2]
    count["move"]+=old[0]!=new[0]
    count["score"]+=old[1]!=new[1]
    count["depth"]+=old[2]!=new[2]
    count["record"]+=old!=new
    count["repeated"]+=old[0]!=new[0]==all_sites[0]


def report(rows):
    counts={k:Counter() for k in ("all","paired","controls","corrected","regressed","split")}
    na=Counter()
    diff=Counter()
    roots=Counter()
    for i,_,_,old,all_sites,pairs in rows:
        changes=[]
        for target,control in pairs:
            add(counts["all"],target,old,all_sites)
            add(counts[("split","corrected","regressed")[target[4]]],target,old,all_sites)
            changes.append(target[7][2][0])
            if control:
                add(counts["paired"],target,old,all_sites)
                add(counts["controls"],control,old,all_sites)
                na[i]+=1
                diff[i]+=(target[7][2][0]!=old[0])-(control[7][2][0]!=old[0])
        roots["total"]+=1
        roots["isolated"]+=any(u!=old[0] for u in changes)
        roots["deployed"]+=all_sites[0]!=old[0]
        roots["repeated"]+=old[0]!=all_sites[0] and all_sites[0] in changes
    delta=ratio(np.array([diff[i] for i in na]),np.array(list(na.values())),100) if len(na)>1 else None
    return dict(groups=len(na),contrast=delta,counts=counts,roots=roots)


def run():
    exe,locks=build()
    p=load(OUT/"policies.json")["programs"]["joint"]
    d=load(OLD/"check.json.gz")
    values=[p["readout"][execute(w,p["steps"])] for w in d["words"]]
    traces=load(OUT/"check.json.gz")["rows"]
    whole=load(OUT/"deployed.json.gz")["outputs"]
    rows=[]
    for (key,cmd),prior,row,output in zip(jobs("check"),d["rows"],traces,whole,strict=True):
        assert list(key)==prior[:3]==row[:3]
        pairs=list(select(row[5],values))
        if not pairs:
            continue
        stream=[]
        for x,y,ab in pairs:
            for event in (x,y):
                if event:
                    stream.append(" ".join(map(str,(*event[5:11],*event[2:5],*ab)))+"\n")
        lines=sp.check_output([exe],input=cmd+"".join(stream),text=True).splitlines()
        assert len(lines)==len(stream)
        outputs=iter(lines)
        def match(v,a,b):
            left,right=json.loads(next(outputs))
            assert left[0]==right[0] and left[3]==prior[3]
            beta=v[10]
            for test,r in ((left,a),(right,b)):
                if v[5]+v[13+3*r]>=98304:
                    assert test[1] is None and test[2] is None
                else:
                    assert test[1]==v[11+3*r:14+3*r]
            change=int(v[12+3*b]>=beta)-int(v[12+3*a]>=beta)
            gain=0
            if change:
                gain=change*((v[-5]>=beta)+(v[-2]>=beta)-1)
            return [v[0],a,b,beta,gain,left[0],left[1:],right[1:]]
        records=[[match(x,*ab),match(y,*ab) if y else None] for x,y,ab in pairs]
        rows.append([*key,prior[3],output[0],records])
    summary=report(rows)
    print(summary,flush=True)
    tape=OUT/"impact.json.gz"
    save(tape,dict(inputs=locks,group=scope(),rows=rows))
    save(OUT/"impact.json",dict(source=digest(tape),**summary))


if __name__=="__main__":
    run()
