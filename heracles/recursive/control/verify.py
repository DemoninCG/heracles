"""Portable, read-only audit. Run from the extracted control/ tree with scipy.

Does not import the laboratory, game driver, optimizer or engine. Full legal
and probe checks are in play.py; here independently recompute scores, fitted
decisions and optima, plus principal depth and direction contrasts.
"""
from collections import Counter
from datetime import datetime
from itertools import combinations, permutations, product
from pathlib import Path
from statistics import correlation, mean, median, stdev
import gzip
import hashlib
import json
import math
import random
import sys

from scipy.stats import t

HERE=Path(__file__).resolve().parent
EV=HERE/"evidence"
OLD=HERE.parent/"evidence"
assert __debug__


def get(name,base=EV):
    path=base/name
    return json.loads(gzip.open(path).read() if name.endswith(".gz") else path.read_bytes())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def files():
    lines=(HERE/"SHA256SUMS").read_text().splitlines()
    for line in lines:
        h,s=line.split("  ",1)
        assert sha(HERE/s)==h,s
    print(len(lines),"hashes")


def cooling():
    rows=(EV/"thermal-live.tsv").read_text().splitlines()
    running=False
    cool=holds=0
    values=[]
    times=[]
    for line in rows:
        stamp,s,state=line.split()
        times.append(datetime.fromisoformat(stamp))
        if s=="None":
            assert state=="missing"
            running=False
            cool=0
            continue
        x=int(s)
        values.append(x)
        if running and x>=82000:
            holds+=1
            running=False
        if not running:
            cool=cool+1 if x<=78000 else 0
            if cool==3:
                running=True
                cool=0
        assert state==("running" if running else "cooling")
    assert holds and all(a<b for a,b in zip(times,times[1:]))
    print(len(rows),"temperature samples;",holds,"hot pauses; mean / peak °C",
          round(mean(values)/1000,2),max(values)/1000)


def requests():
    profile=get("profiles.json")["ai"]
    picks={}
    calls=[]
    contents={}
    for group in ["writers","routes","rotated"]:
        plan=get(group+"/plan.json")
        for key,job in plan["jobs"].items():
            reply=get(group+"/"+key+".json")
            calls.append(reply)
            body=dict(model=plan["models"][job["arm"]])
            if job["arm"] in ("D","G2"):
                body.update(input=[dict(type="text",text=job["text"])],questions=[
                    dict(name="pick",type="choice",instructions=job["instruction"],
                         choices=[dict(value=x) for x in job["choices"]])])
                assert reply["text"]==reply["answer"]["choice"]
            else:
                body["prompt"]=job["text"]
                if "choices" in job:
                    body["prompt"]+="\n"+job["instruction"]+"\nReturn only one of: "+", ".join(job["choices"])
            raw=json.dumps(body,ensure_ascii=False).encode()
            assert hashlib.sha256(raw).hexdigest()==reply["request_sha"] and len(raw)==reply["input_bytes"]
            if group=="writers":
                assert json.loads(reply["text"])["features"]==get("gates.json")["menu"][key]["features"]
                continue
            opts=get("order-"+key[-1]+".json")
            assert list(opts)==job["choices"]
            picks[key]=opts[reply["text"]]
            for line in job["text"].splitlines()[-5:]:
                label,data=line.split(" ",1)
                name=opts[label]
                assert contents.setdefault(name,data)==data
    assert len(contents)==5 and len(set(contents.values()))==5
    assert picks==profile["picks"] and len(calls)==profile["requests"]
    assert sum(c["input_bytes"] for c in calls)==profile["input_bytes"]
    print(len(calls),"model request hashes, choices and orders")


def estimate(rows):
    sums=Counter()
    avg=mean(x for k,x in rows)
    for k,x in rows:
        sums[k]+=x-avg
    n,k=len(rows),len(sums)
    radius=t.ppf(.975,k-1)*math.sqrt(k/(k-1)*sum(x*x for x in sums.values()))/n
    return k,(avg,avg-radius,avg+radius)


def interval(rows,ref):
    k,values=estimate(rows)
    assert len(rows)==ref["n"] and k==ref["groups"]
    for v,u in zip(values,[ref["pp"],*ref["ci"]],strict=True):
        assert abs(100*v-u)<1e-8,(v,u)


def sensitivity():
    forks=get("depth.json.gz")["rows"]
    stats=get("depth-stats.json")
    assert len(forks)==len({(r[0],r[1]) for r in forks})==1280
    common=[r for r in forks if all(len(v)==13 for v in r[3])]
    def change(v,a,b):
        return int(v[a][0]!=v[0][0] or v[b][0]!=v[0][0])
    for j,cap in enumerate(("1536","24576","98304")):
        matched=[(r[0],r[3][j]) for r in forks if len(r[3][j])==13]
        a=stats[cap]
        assert median(r[3][j][0][2] for r in forks)==a["all"]["depth"]
        for k,name in enumerate(("less","more","flat"),2):
            assert sum(change(r[3][j],k,k) for r in forks)==a["all"][name]
        for name,left,right in (("target",6,9),("small",7,8),("control",11,12)):
            assert sum(change(v,left,right) for _,v in matched)==a["matched"][name]
            if j:
                interval([(r[0],change(r[3][j],left,right)-change(r[3][0],left,right)) for r in common],
                         a["common"]["delta"][name])
        interval([(k,change(v,6,9)-change(v,11,12)) for k,v in matched],a["matched"]["excess"])
    print(len(forks),"common warm starts;",len(common),"three-way matched")


def reach():
    arms=get("reach.json.gz")
    old={tuple(r[:3]):r[4:6] for r in get("tune.json.gz",OLD)}
    ref=arms["rows"]["X"]
    for key,base in zip(arms["keys"],ref,strict=True):
        assert [v[:4] for v in base[:2]]==old[tuple(key)]
    for k,stats in get("reach-stats.json").items():
        for i,cap in enumerate((1536,16384,98304)):
            xs=[r[i] for r in arms["rows"][k]]
            v=stats[str(cap)]
            assert len(xs)==v["n"]==256 and all(0<x[3]<=cap and x[4]>=x[5] for x in xs)
            assert sum(x[5]>0 for x in xs)==v["used"]
            assert sum(x[0]!=y[i][0] for x,y in zip(xs,ref,strict=True))==v["changed"]
            assert sum(x[6] or x[3] for x in xs)==v["work8"]
            assert sum(x[6]>0 for x in xs)==v["reached8"]
    print(len(ref),"matched warm choices per player per budget")


def direction():
    ref=get("direction-stats.json")
    cross={key:[] for key in ref["both"] if key!="ties"}
    for split in ("fit","tune","check"):
        scores=get("fit-leaf.json.gz",OLD) if split=="fit" else get("direction.json.gz")
        costs=get(split+"-price.json.gz",OLD)["values"]
        sums={k:[] for k in cross}
        ties=0
        for r in get(split+".json.gz",OLD):
            if len(r)==7:
                continue
            lo,hi=r[12][0][0],r[12][6][0]
            root,deep=r[4][0],r[5][0]
            leaf=r[7][7]
            d=scores["values"][r[8]][0]-leaf
            ties+=d==0
            def choose(delta):
                return hi if delta>0 else lo if delta<0 else root
            def value(move):
                stem="moves "+r[3]+" "
                return costs[stem+root][1]-costs[stem+move][1] if move!=root else 0.
            a,b,c=map(choose,(d,-d,-leaf))
            x,y,z=map(value,(a,b,c))
            for name,v in dict(toward=x,away=y,shrink=z,contrast=x-y,vs_shrink=x-z,
                               agreement_contrast=int(a==deep)-int(b==deep)).items():
                sums[name].append((r[0],v))
        if split=="fit":
            interval(sums["contrast"],get("proxy-stats.json")["fit"]["toward_minus_away"]["48"])
        else:
            assert ties==ref[split]["ties"]
            for name,rows in sums.items():
                interval(rows,ref[split][name])
                cross[name].extend(rows)
    for name,rows in cross.items():
        interval(rows,ref["both"][name])
    print(len(cross["contrast"]),"cross-engine sign and scale contrasts plus fit")


def proxy():
    ref=get("proxy-stats.json")
    for split in ("fit","tune"):
        rows=get(split+".json.gz",OLD)
        prices=get(split+"-price.json.gz",OLD)["values"]
        def cost(r,move):
            if move==r[4][0]:
                return 0.
            prefix="moves "+r[3]+" "
            return prices[prefix+r[4][0]][1]-prices[prefix+move][1]
        groups=[[],[],[]]
        corr={"ever":[],"distinct":[]}
        for r in rows:
            if len(r)==7:
                continue
            base,deep=r[4][0],r[5][0]
            for m,*_ in r[12]:
                if m!=base:
                    groups[0 if m==deep else 1 if base==deep else 2].append((r[0],cost(r,m)))
            lo,hi=r[12][0][0],r[12][6][0]
            values=(cost(r,lo),cost(r,hi))
            if any(values):
                corr["ever"].append(values)
                if lo!=hi:
                    corr["distinct"].append(values)
        for k,v in corr.items():
            assert len(v)==ref[split][k]["n"]
            assert abs(correlation(*zip(*v))-ref[split][k]["corr"])<1e-9
        for k,vals in zip(("to","away","third"),groups,strict=True):
            interval(vals,ref[split][k])
        if split=="fit":
            prior=[mean(v for _,v in group) for group in groups]
    mu=mean(v for group in groups for _,v in group)
    err=lambda pred:sum((v-y)**2 for y,g in zip(pred,groups,strict=True) for _,v in g)
    assert abs(1-err(prior)/err([mu]*3)-ref["tune_explained"])<1e-9
    jitter=HERE.parents[1]/"review/recursive/jitter-tune.json.gz"
    assert sha(jitter)==get("extra.json.gz")["sources"][jitter.name]
    prices.update(get("tune-more.json.gz",OLD)["values"])
    prices.update(get("extra.json.gz")["values"])
    deployed=get("tune-all.json.gz",OLD)
    moves={}
    for r,j,obs in zip(rows,get(jitter.name,jitter.parent),deployed["rows"],strict=True):
        assert r[:3]==j[:3] and obs[0]==r[4] and j[3][2][0]==r[4][0]
        for i,k in enumerate(("1408","1472","1536","1600","1664")):
            if k!="1536":
                moves.setdefault(k,[]).append(j[3][i][0])
        for k in ("flat","raw"):
            moves.setdefault(k,[]).append(obs[1+deployed["arms"].index(k)][0])
    for k,m in moves.items():
        result=ref["jitter"]["all"][k]
        assert sum(r[4][0]!=v for r,v in zip(rows,m,strict=True))==result["changed"]
        interval([(r[0],cost(r,v)) for r,v in zip(rows,m,strict=True)],result)
    public=get("public.json.gz")
    source=get("extra.json.gz")["sources"]
    assert public["source"]==source["games.jsonl.gz"] and public["script"]==sha(HERE/"public.py")
    assert source["timed.jsonl.gz"]==sha(OLD/"timed.jsonl.gz")
    with gzip.open(OLD/"timed.jsonl.gz") as f:
        prior=[[r["prefix"],[[g["white"],[t["move"] for t in g["turns"][:2]]]
                             for g in r["games"]]] for r in map(json.loads,f)]
    for name,records in (("X01-S",public["first"]),("R02-X01",prior)):
        turns=[[],[]]
        for i,(prefix,legs) in enumerate(records):
            history=list(prefix)
            for side in (0,1):
                submitted={color^side:line[side] for color,line in legs if side<len(line)}
                if len(submitted)!=2:
                    break
                new,old=submitted[0],submitted[1]
                val=0.
                if new!=old:
                    stem="moves "+" ".join(history)+" "
                    val=prices[stem+old][1]-prices[stem+new][1]
                turns[side].append((i,val,new!=old))
                if new!=old:
                    break
                history.append(new)
        for label,cases in zip(("white","black","all"),[*turns,sum(turns,[])],strict=True):
            r=ref["first"][name][label]
            assert sum(changed for _,_,changed in cases)==r["changed"]
            interval([(i,x) for i,x,_ in cases],r)
    print(len(rows),"tune grades per budget/offset and agreement-category predictions")


def facts(e):
    _,_,_,_,_,d,p,j,_,check,up,tact,tt,phase,s,a,b,v,x,_=e
    def bin(z,*cuts):
        return sum(z>=k for k in cuts)
    return {"depth":min(3,d-3),"ply":min(3,p-1),"order":min(3,j-1),
            "source":2*tt+tact,"state":3 if check else up,"reply":2*check+tact,
            "phase":min(3,phase//6),"raise":bin(s-a,8,24,64),"room":bin(b-s,8,24,64),
            "abs":bin(abs(s),32,96,256),"swing":3 if check else bin(s-x,-48,48),
            "surprise":3 if check else bin(abs(s-v),24,80),
            "ahead":3 if check else bin(s-v,-24,24),"cache":2*tt+up}


def index(g,addr):
    if "inner" in g:
        addr=g["inner"][addr//4]*4+addr%4
    return g["outer"][addr]


def optimum(g,totals,nums):
    n=4**len(g["features"])
    gain=[totals[i]-1.5 if nums[i]>=24 else -math.inf for i in range(n)]
    actual=sum(gain[i] for i in range(n) if index(g,i))
    if "inner" not in g:
        assert len(g["outer"])==n
        best=sum(max(0,s) for s in gain)
    else:
        assert g["outer"][:4]==[0]*4 and len(g["inner"])==16
        pay=[[sum(gain[i+j] for j in range(4) if mask & (1<<j)) for mask in range(16)]
             for i in range(0,n,4)]
        best=max(sum(max(row[a],row[b],row[c],0.) for row in pay)
                 for a,b,c in combinations(range(1,16),3))
    assert abs(actual-best)<1e-7


def models():
    d=get("gates.json")
    assert get("build.json")["model"]==sha(EV/"gates.json")
    all_gates=get("enumeration.json.gz")
    assert len(all_gates)==d["tested"]==1197
    for n,k in enumerate(("single","pair","synth"),1):
        top=max((g for g in all_gates if len(g["features"])==n),key=lambda g:g["fold"]["pay"])
        if k in d["menu"]:
            assert d["menu"][k]["features"]==top["features"]
    for split in ("fit","tune"):
        rows=get(split+"-tail.json.gz")["rows"]
        cases=[(facts(r[6]),*r[6:9]) for r in rows if r[5]]
        for k,g in d["menu"].items():
            totals,nums,report=Counter(),Counter(),Counter()
            for x,e,(m,s,w),(u,v,z) in cases:
                addr=0
                for f in g["features"]:
                    addr=addr*4+x[f]
                change=abs(min(s,e[16])-min(v,e[16]))
                val=(w-z)/(w+z+32)-.75*(m!=u)-min(1,change/48)
                totals[addr]+=val
                nums[addr]+=1
                if index(g,addr):
                    report.update(reduce=1,saved=w-z,changed=int((m,s)!=(u,v)),big=int(change>=24),
                                  miss=int(m!=e[19]==u),false=int(u!=e[19]==m),pay=val/len(cases))
            if split=="fit":
                optimum(g,totals,nums)
            report.update(n=len(cases),work=sum(a[2] for _,_,a,b in cases))
            assert all(abs(report[key]-v)<1e-8 for key,v in g[split].items()),k
        print(split,len(cases),"completed tail comparisons,",len(d["menu"]),"gates")


def reuse():
    lib=get("library.json")
    result=get("reuse.json")
    assert result["library"]==sha(EV/"library.json") and result["check"]==sha(EV/"check-tail.json.gz")
    assert len(lib["menu"])==36
    programs=lib["programs"]
    winner=max(lib["menu"],key=lambda r:r["fold"]["pay"])
    assert winner["features"]==programs["grow"]["features"]
    parent=get("gates.json")["menu"]["synth"]
    assert programs["synth"]["inner"]==parent["inner"]
    levels={"depth":["depth"],"raise":["depth","raise"],"W":["depth","W"],"both":parent["features"]}
    counts,misses=Counter(),Counter()
    errors={k:[] for k in levels}
    for split in ("fit","check"):
        def address(fields):
            a=0
            for key in fields:
                a=a*4+signal[key]
            return a
        trials={k:[] for k in programs}
        values={k:Counter() for k in programs}
        freq={k:Counter() for k in programs}
        counts_by_program={k:Counter() for k in programs}
        for r in get(split+"-tail.json.gz")["rows"]:
            if not r[5]:
                continue
            e,(m,s,w),(u,v,z)=r[6:9]
            signal=facts(e)
            signal["W"]=parent["inner"][4*signal["raise"]+signal["room"]]
            delta=abs(min(s,e[16])-min(v,e[16]))
            pay=(w-z)/(w+z+32)-.75*(m!=u)-min(1,delta/48)
            base=index(parent,address(parent["features"]))
            for k,p in programs.items():
                a=address(p["features"])
                actions=index(p,a)
                freq[k][a]+=1
                values[k][a]+=pay
                if actions:
                    counts_by_program[k].update(reduce=1,changed=int((m,s)!=(u,v)),saved=w-z,
                                                 miss=int(m!=e[19]==u),big=int(delta>=24))
                trials[k].append((r[0],pay*actions,pay*(actions-base)))
            for k,f in levels.items():
                j=(k,address(f))
                lost=(m!=e[19]==u)
                if split=="fit":
                    counts[j]+=1
                    misses[j]+=lost
                else:
                    p=(1+misses[j])/(2+counts[j])
                    errors[k].append((p-lost)**2)
        for k,p in programs.items():
            if split=="fit":
                optimum(p,values[k],freq[k])
                stats=lib["fit"][k]
            else:
                stats=result["stats"][k]
                interval([(j,d) for j,y,d in trials[k]],stats["delta_x100"])
            assert abs(mean(y for j,y,d in trials[k])-stats["pay"])<1e-10
            assert all(stats[name]==v for name,v in counts_by_program[k].items())
    for k,v in errors.items():
        assert abs(mean(v)-result["risks"][k]["brier"])<1e-10
        if k!="W":
            interval([(a,x-y) for (a,_,_),x,y in zip(trials["grow"],errors["W"],v,strict=True)],
                     result["W_minus_x100"][k])
    print(len(errors["W"]),"check cases, 5 programs and 4 suppression predictors")
    # Secondary comparisons after looking at the primary result. Use the
    # paired rows rather than differencing endpoints versus synth.
    for k in ("raise_only","drop","flat"):
        diff=[]
        for (a,x,_),(b,y,_) in zip(trials["grow"],trials[k],strict=True):
            assert a==b
            diff.append((a,x-y))
        print("grow minus",k,*(round(v,6) for v in estimate(diff)[1]))


def shared():
    data=get("shared.json")
    prog=data["programs"]
    for name in ("R08.md","shared.py","split.c","learn.py","reuse.py"):
        assert data["inputs"][name]==sha(HERE/name)
    parent=get("library.json")["programs"]
    assert prog["W"]["third"]==parent["grow"]
    assert all(prog["W"][s]==parent["synth"][s] for s in ("inner","outer"))
    for split in ("fit","tune","check"):
        f=split+"-tail.json.gz"
        assert data["inputs"][f]==sha(EV/f)
        cases=[]
        for r in get(f)["rows"]:
            if not r[5]:
                continue
            e,(m,s,w),(u,v,z)=r[6:9]
            x=facts(e)
            pay=(w-z)/(w+z+32)-.75*(m!=u)-min(1,abs(min(e[16],s)-min(e[16],v))/48)
            cases.append((r[0],4*x["raise"]+x["room"],x["depth"],x["swing"],pay,m!=e[19]==u))
        rows={}
        for k,p in prog.items():
            stat=data[split][k]
            assert set(p["inner"])==set(range(16 if k=="raw" else 4))
            freq,hits,amount=Counter(),Counter(),Counter()
            counts,benefit=Counter(),Counter()
            cols=rows[k]={"risk":[]}
            if "outer" in p:
                cols.update(action=[],third=[])
                assert p["outer"][:4]==[0]*4 and p["third"]["features"]==["W","swing","depth"]
            for i,x,d,s,v,y in cases:
                a=p["inner"][x]
                j=4*a+d
                cols["risk"].append((i,(y-p["byte"][j]/256)**2))
                if split=="fit":
                    freq[j]+=1
                    hits[j]+=y
                    amount[4*x+d]+=1
                if "outer" in p:
                    addr=16*a+4*s+d
                    cols["action"].append((i,v*p["outer"][j]))
                    cols["third"].append((i,v*index(p["third"],addr)))
                    if split=="fit":
                        counts[addr]+=1
                        benefit[addr]+=v
            assert abs(mean(y for _,y in cols["risk"])-stat["brier"])<1e-12
            if split=="fit":
                for j,q in enumerate(p["byte"]):
                    assert q==min(255,math.floor(.5+256*(hits[j]+1)/(freq[j]+2)))
                if "outer" in p:
                    active=[j for j in range(64) if index(p,j)]
                    assert all(amount[j]>=24 for j in active)
                    test=data["tests"][k]
                    rate=test["weight"]
                    objective=sum(y for _,y in cols["action"])-1.5*len(active)
                    loss=sum(y for _,y in cols["risk"])+sum((q/256)**2+(1-q/256)**2 for q in p["byte"])
                    score=-loss if rate is None else objective-rate*loss
                    assert abs(test["objective"]-score)<1e-7
                    optimum(p["third"],benefit,counts)
        for k,cols in rows.items():
            for label,values in cols.items():
                stat=data[split][k]
                if label!="risk":
                    stat=stat[label]
                    assert abs(mean(v for _,v in values)-stat["pay"])<1e-12
                for other in (("W","raise") if label=="risk" else ("W",)):
                    diffs=[(i,x-y) for (i,x),(_,y) in zip(values,rows[other][label],strict=True)]
                    interval(diffs,stat[f"vs_{other}_x100"])
        print(split,len(cases),"rows; joint, byte-risk and later-use checks")
        if split!="fit":
            # Post hoc resource control: the raise signal is already
            # computed to build W. Routing it to the risk table costs
            # exactly as many table bytes as the joint path.
            for baseline in ("W","raise"):
                deltas=[]
                for a,b,c,d in zip(rows["eight"]["action"],rows["W"]["action"],
                                   rows["eight"]["risk"],rows[baseline]["risk"],strict=True):
                    assert a[0]==b[0]==c[0]==d[0]
                    deltas.append((a[0],a[1]-b[1]-8*(c[1]-d[1])))
                print("joint vs W +",baseline,"risk:",*(round(x,7) for x in estimate(deltas)[1]))


def certificate(symbols,program,axes,record):
    matrix=[[None]*16 for _ in range(16)]
    for x in product(range(4),repeat=4):
        a,b,c,d=[x[t] for t in axes]
        addr=symbols[x[0]*4+x[1]]*16+x[2]*4+x[3]
        matrix[a*4+b][c*4+d]=index(program,addr)
    assert record["rows"]==len(set(map(tuple,matrix)))
    assert record["columns"]==len(set(zip(*matrix)))
    if "cross" in record:
        a,b,c,d=record["cross"]
        assert matrix[a][c]==matrix[b][d]==1 and matrix[a][d]==matrix[b][c]==0
    else:
        for i,j in product(range(16),repeat=2):
            assert matrix[i][j]==(record["rank"][i]>record["cut"][j])


def ordinal():
    obj=get("ordinal.json")
    for name,h in obj["inputs"].items():
        assert h==sha((EV if ".json" in name else HERE)/name)
    raw=get("shared.json")["programs"]
    axes={"window":(0,1,2,3),"raise_swing":(0,2,1,3),"raise_depth":(0,3,1,2)}
    for name in ("W","one","eight","more","risk"):
        p=raw[name]
        for k,order in axes.items():
            certificate(p["inner"],p["third"],order,obj["cases"][name][k])
    model=obj["model"]
    assert model["serial"]==raw["W"]["third"] and model["symbols"]==raw["W"]["inner"]
    assert obj["cases"]["W"]["window"]==model["nested"]
    rank,cut=model["nested"]["rank"],model["nested"]["cut"]
    assert rank[8:12]==rank[12:] and set(rank)==set(cut)==set(range(4))
    table=rank[:12]+cut
    packed=bytes(sum(table[i+j]<<(6-2*j) for j in range(4)) for i in range(0,len(table),4))
    assert len(packed)==7
    for a,b,c,d in product(range(4),repeat=4):
        x=packed[min(a,2)]>>(6-2*b)&3
        y=packed[3+c]>>(6-2*d)&3
        assert (x>y)==index(model["serial"],16*model["symbols"][a*4+b]+4*c+d)
    print("R09: 15 partitions; exact 256-context comparison, packed hex",packed.hex())
    library=get("library.json")
    assert [m["symbols"] for m in obj["folds"]]==library["fold_symbols"]
    for p in obj["folds"]:
        certificate(p["symbols"],p["serial"],axes["window"],p["nested"])
    for split in ("fit","tune","check"):
        cases=[]
        for r in get(split+"-tail.json.gz")["rows"]:
            if not r[5]:
                continue
            e,(m,s,w),(u,v,z)=r[6:9]
            f=facts(e)
            y=(w-z)/(w+z+32)-.75*(m!=u)-min(1,abs(min(e[16],s)-min(e[16],v))/48)
            cases.append((r[0]%4,4*f["raise"]+f["room"],4*f["swing"]+f["depth"],y))
        if split=="fit":
            for fold,p in enumerate([*obj["folds"],model]):
                for name in ("ordered","raise_only"):
                    n,total=Counter(),Counter()
                    for i,window,j,y in cases:
                        if i!=fold:
                            x=p["symbols"][window] if name=="ordered" else window//4
                            n[x*16+j]+=1
                            total[x*16+j]+=y
                    value=[total[a]-1.5 if n[a]>=24 else -math.inf for a in range(64)]
                    if name=="ordered":
                        optimum(p["serial"],total,n)
                        assert [int(v>0) for v in value]==p["flat"]
                    # For each ordering add one symbol at a time, from
                    # most willing to least, keeping at least one out.
                    best=-math.inf
                    for order in permutations(range(4)):
                        score=0.
                        for j in range(16):
                            x,y,z=[value[16*i+j] for i in order[:3]]
                            score+=max(0.,x,x+y,x+y+z)
                        best=max(best,score)
                    q=p[name]
                    assert set(q["rank"])==set(range(4)) and set(q["cut"])<=set(range(4))
                    used=sum(v for a,v in enumerate(value) if q["rank"][a//16]>q["cut"][a%16])
                    assert abs(used-best)<1e-7 and abs(best-q["objective"])<1e-7
        for label in (("fit","fold") if split=="fit" else (split,)):
            outputs=[]
            for i,window,j,y in cases:
                p=model if label!="fold" else obj["folds"][i]
                w=p["symbols"][window]
                a=w*16+j
                row={"serial":index(p["serial"],a),"flat":p["flat"][a]}
                for name,x in (("ordered",w),("raise_only",window//4)):
                    row[name]=p[name]["rank"][x]>p[name]["cut"][j]
                outputs.append((row,y))
            for name,r in obj["stats"][label].items():
                assert r["n"]==len(cases) and r["reduce"]==sum(row[name] for row,_ in outputs)
                assert sum(row[name]!=row["serial"] for row,_ in outputs)==r["different"]
                assert abs(mean(y*row[name] for row,y in outputs)-r["pay"])<1e-10
            print(label,len(cases),"ordered and serial actions")


def openings():
    import chess
    public=get("public.json.gz")
    seen=set(public["keys"])
    assert len(seen)==21477
    for folder,n in ((OLD,512),(EV,3328)):
        data=get("openings.json.gz",folder)
        locks=dict(public["excluded"])
        if folder==EV:
            locks["R02"]=sha(OLD/"openings.json.gz")
        assert data["excluded"]==locks and len(data["rows"])==n
        assert len({(r["issue"],r["game"]) for r in data["rows"]})==n
        for r in data["rows"]:
            assert len(r["moves"])==10
            b=chess.Board()
            keys=[]
            for j,m in enumerate(r["moves"],1):
                assert b.push_uci(m)
                if j in (6,8,10):
                    assert b.turn==chess.WHITE
                    flipped=chess.square_file(b.king(chess.WHITE))>=4
                    key=(b.transform(chess.flip_horizontal) if flipped else b).board_fen()
                    assert key not in seen
                    seen.add(key)
                    keys.append(key)
            assert keys==r["keys"] and b.outcome(claim_draw=True) is None
    assert len(seen)==32997
    print("3,840 opening histories; 32,997 unique keys including earlier exclusions")


def legal(moves,g):
    import chess
    board=chess.Board()
    # Count positions incrementally, separate from the game driver's
    # retrospective outcome() scan. A legal next move could claim a draw.
    positions=Counter()
    def identity():
        return (board.pawns,board.knights,board.bishops,board.rooks,board.queens,
                board.kings,*board.occupied_co,board.turn,board.castling_rights,
                board.ep_square if board.has_legal_en_passant() else None)
    doubled=False
    def push(m):
        nonlocal doubled
        assert board.push_uci(m)
        if board.halfmove_clock==0:
            positions.clear()
            doubled=False
        key=identity()
        positions[key]+=1
        doubled|=positions[key]>=2
    positions[identity()]=1
    for m in moves:
        push(m)
    for m,*_ in g["turns"]:
        assert not board.is_insufficient_material() and not board.can_claim_fifty_moves()
        if doubled:
            assert positions[identity()]<3
            for candidate in board.generate_legal_moves():
                board.push(candidate)
                assert positions[identity()]<2
                board.pop()
        push(m)
    end=board.outcome(claim_draw=True)
    if not end:
        assert (g["end"],g["score"],len(g["turns"]))==("CAP",.5,400)
        return
    assert end.termination.name==g["end"]
    white=.5 if end.winner is None else int(end.winner)
    assert g["score"]==(white if g["white"]==0 else 1-white)


def carry():
    for k,stats in get("carry.json").items():
        data=get("carry-"+k+".json.gz")
        ledger="screen-"+k+".jsonl.gz"
        assert data["inputs"][ledger]==sha(EV/ledger)
        records={i:(j,v) for i,j,v in data["rows"]}
        totals=[Counter() for _ in range(16)]
        relevant=Counter()
        warm=0
        with gzip.open(EV/ledger) as f:
            for row in map(json.loads,f):
                a,b=sorted(row["games"],key=lambda g:g["white"])
                pair=zip(a["turns"],b["turns"])
                i=row["idx"]
                for j,(x,y) in enumerate(pair):
                    if x[0]==y[0]:
                        continue
                    when,choices=records.pop(i)
                    warm+=2*(j//2)
                    assert when==j and len(choices)==16
                    assert [choices[15],choices[0]]==([x,y] if j%2==0 else [y,x])
                    moves=[v[0] for v in choices]
                    for mask,m in enumerate(moves):
                        totals[mask]["X" if m==moves[0] else "new" if m==moves[15] else "third"]+=1
                    for bit,name in enumerate(["now","tt","eval","other"]):
                        if any(m!=moves[h^(1<<bit)] for h,m in enumerate(moves)):
                            relevant[name]+=1
                    break
                else:
                    assert i not in records
        assert not records and warm==stats["warm"] and stats["n"]==len(data["rows"])
        assert relevant==Counter(stats["relevant"])
        for j,c in enumerate(totals):
            assert c==Counter(stats["by_mask"][str(j)])
        print(k,len(data["rows"]),"first differences with all state combinations")


def history():
    ref=get("history.json")
    factors=[1,2,4,8,16,32,64,56]
    assert list(ref["parts"].values())==factors
    matches={}
    for k in ("synth","L","deep"):
        d=get(f"history-{k}.json.gz")
        masks=d["masks"]
        assert masks==[0,*factors,*(127-m for m in factors),127]
        ledger="transfer-synth.jsonl.gz" if k=="deep" else f"screen-{k}.jsonl.gz"
        for f in ("history.md","carry.py","carry.c"):
            assert d["inputs"][f]==sha(HERE/f)
        if "history.py" in d["inputs"]:
            assert d["inputs"]["history.py"]==sha(EV/"history.py.orig")
            old=(EV/"history.py.orig").read_text().partition("def summarize()")[0]
            new=(HERE/"state_swap.py").read_text().partition("def summarize()")[0]
            assert old==new.replace("state_swap.py","history.py")
        else:
            assert d["inputs"]["state_swap.py"]==sha(HERE/"state_swap.py")
        assert d["inputs"][ledger]==sha(EV/ledger)
        rec=iter(d["rows"])
        n=0
        with gzip.open(EV/ledger) as f:
            for row in map(json.loads,f):
                a,b=sorted(row["games"],key=lambda g:g["white"])
                for t,(x,y) in enumerate(zip(a["turns"],b["turns"])):
                    if x[0]!=y[0]:
                        i,j,v=next(rec)
                        assert (row["idx"],t)==(i,j) and len(v)==len(masks)
                        assert [v[-1],v[0]]==([x,y] if j%2==0 else [y,x])
                        assert all(0<r[3]<=d["cap"] for r in v)
                        if j<2:
                            assert all(r==v[-(m&1)] for m,r in zip(masks,v,strict=True))
                        n+=1
                        break
        assert next(rec,None) is None
        stats=ref["stats"][k]
        assert n==stats["all"]["n"] and stats["replays"]==sum(j-j%2 for _,j,_ in d["rows"])
        for subset,start in (("all",0),("warm",2)):
            rows=[v for _,j,v in d["rows"] if j>=start]
            assert len(rows)==stats[subset]["n"]
            for idx,mask in enumerate(masks):
                x,y=[sum(v[idx][0]==v[end][0] for v in rows) for end in (0,-1)]
                assert [x,y,len(rows)-x-y]==stats[subset]["by_mask"][str(mask)]
        for mask in (1,126):
            matches[k,mask]={i for i,j,v in d["rows"] if v[masks.index(mask)][0]==v[-1][0]}
        print(k,n,"first differences with 18 state exchanges")
        warm={i for i,j,v in d["rows"] if j>=2}
        x,y=matches[k,1]&warm,matches[k,126]&warm
        print("warm, now only, past only, both, neither:",len(warm),len(x-y),len(y-x),len(x&y),len(warm-x-y))
    for mask in (1,126):
        x,y=matches["synth",mask],matches["deep",mask]
        interval([(i,int(i in y)-int(i in x)) for i in range(512)],
                 dict(ref["changes"][str(mask)],n=512,groups=512))


def consumers():
    # Recompute all single-consumer transplants. With no previous
    # search for this side even the non-endpoint runs must agree.
    orig=EV/"consumers.py.orig"
    def hook(path):
        return path.read_text().split('SHADOW="""',1)[1].split("def collect(",1)[0]
    assert hook(orig)==hook(HERE/"consumers.py")
    for key in ("synth","L","deep"):
        k="synth" if key=="deep" else key
        ledger="transfer-synth.jsonl.gz" if key=="deep" else f"screen-{k}.jsonl.gz"
        name=f"history-{key}.json.gz"
        ref=get(name)
        data=get(f"reads-{key}.json.gz")
        hashes=data["inputs"]
        for f in ("host.c","carry.c","carry.py"):
            assert hashes[f]==sha(HERE/f)
        assert hashes[ledger]==sha(EV/ledger) and hashes[name]==sha(EV/name)
        assert hashes["search.c"]==get("build.json")["arms"][k]["source"]
        if "state_swap.py" in hashes:
            assert hashes["state_swap.py"]==sha(HERE/"state_swap.py")
            assert hashes["consumers.py"]==sha(HERE/"consumers.py")
        else:
            assert hashes["consumers.py"]==sha(orig)
        totals=Counter()
        for (i,j,rows),(idx,ply,old) in zip(data["rows"],ref["rows"],strict=True):
            assert i==idx and j==ply and len(rows)==16
            assert all(0<v[3]<=ref["cap"] for v in rows)
            for a,b in ((0,0),(7,8),(8,119),(15,127)):
                assert rows[a]==old[ref["masks"].index(b)]
            if j<2:
                assert all(v==rows[0 if r<8 else 15] for r,v in enumerate(rows))
            moves=[r[0] for r in rows]
            for b in (1,2,4,7):
                totals[b,"forward"]+=moves[b]==moves[15]
                totals[b,"reverse"]+=moves[15-b]==moves[0]
                totals[b,"affects"]+=any(moves[s]!=moves[s^b] for s in range(16))
                totals[b,"output"]+=any(rows[s]!=rows[s^b] for s in range(16))
                totals[b,"both"]+=moves[b]==moves[7]==moves[15]
        for b in (1,2,4,7):
            print(key,b,"forward, reverse, any move, any output, also full quiet:",
                  *(totals[b,t] for t in ("forward","reverse","affects","output","both")))


def games(check_moves=False):
    if check_moves:
        openings()
    choice=get("nomination.json")
    assert choice["rules"]==sha(HERE/"play.md") and choice["build"]==sha(EV/"build.json")
    assert choice["fresh"]==sha(EV/"openings.json.gz") and choice["screen"]==sha(EV/"screen-result.json")
    build=get("build.json")
    assert build["source"]==sha(HERE/"emit.py") and build["host"]==sha(HERE/"host.c")
    for name,r in build["arms"].items():
        if name!="X":
            assert sha(EV/(name+".patch"))==r["patch"]
    report=get("exposure.json")
    assert report["script"]==sha(HERE/"transfer.py")
    seen=set()
    scores={}
    early={}
    histories={}
    for stage,n,cap in (("screen",512,1536),("fresh",3328,1536),("transfer",512,16384)):
        rec=get(stage+"-run.json")
        assert rec["plan"]==sha(EV/(stage+"-plan.json"))
        assert rec["symmetry"]==sha(EV/(stage+"-control.json.gz"))
        cfg=get(stage+"-plan.json")
        assert cfg["stage"]==stage and cfg["nodes"]==cap and cfg["seed"]==321919
        for path,h in cfg["files"].items():
            f=Path(path)
            if f.name in ("play.md","play.py","R06.md","transfer.py"):
                assert sha(HERE/f.name)==h
            elif f.name in ("openings.json.gz","nomination.json","build.json"):
                assert sha((EV if f.parent.parent.name=="control" else OLD)/f.name)==h
        control=get(stage+"-control.json.gz")
        assert set(control)==set(cfg["keys"])|{"X"}
        for k,r in control.items():
            a,b=r["games"]
            assert a["turns"]==b["turns"] and a["score"]+b["score"]==1 and a["end"]==b["end"]
        result=get(stage+"-result.json")
        starts=get("openings.json.gz",EV if stage=="fresh" else OLD)["rows"]
        families={s for r in starts for s in r["keys"]}
        assert len(starts)==n and len(families)==3*n
        if stage!="transfer":
            assert not families.intersection(seen)
            seen.update(families)
        assert set(rec["records"])==set(result)==set(cfg["keys"])
        assert rec["dispatched"]==n*len(result)
        for k,h in rec["records"].items():
            p=EV/f"{stage}-{k}.jsonl.gz"
            assert sha(p)==h
            points,penalized,ends,turns,probed=[],[],Counter(),0,0
            work=[[0,0,0],[0,0,0]]
            colors=[0,0]
            switch=[]
            prior=before=0
            if stage=="screen":
                histories[k]=[]
            rng=random.Random(321919)
            with gzip.open(p) as f:
                for i,(row,opening) in enumerate(zip(map(json.loads,f),starts,strict=True)):
                    assert (row["idx"],row["arm"],row["prefix"])==(i,k,opening["moves"])
                    white=rng.randrange(2)
                    assert [g["white"] for g in row["games"]]==[white,1-white]
                    a,b=row["games"]
                    switch.append(next((j for j,(x,y) in enumerate(zip(a["turns"],b["turns"]),1)
                                        if x[0]!=y[0]),0))
                    limit=switch[-1]-1 if switch[-1] else len(a["turns"])
                    changed=any(x[1:3]!=y[1:3] for x,y in zip(a["turns"][:limit],b["turns"][:limit]))
                    prior+=changed
                    before+=int(changed and switch[-1]!=0)
                    if not switch[-1]:
                        assert a["score"]+b["score"]==1 and len(a["turns"])==len(b["turns"])
                    for g in row["games"]:
                        assert g["score"] in (0,.5,1) and 0<len(g["turns"])<=400
                        if check_moves:
                            legal(row["prefix"],g)
                        for j,(_,_,depth,count) in enumerate(g["turns"]):
                            assert 0<count<=cap
                            seat=(j+g["white"])%2
                            work[seat][0]+=1
                            work[seat][1]+=depth
                            work[seat][2]+=count
                        points.append(g["score"])
                        penalized.append(0 if g["end"]=="CAP" else g["score"])
                        if stage=="screen":
                            histories[k].append(tuple(t[0] for t in g["turns"]))
                        colors[g["white"]]+=g["score"]
                        ends[g["end"]]+=1
                        turns+=len(g["turns"])
                        if i%64==0:
                            probed+=len(g["turns"])
            v=result[k]
            assert ends==v["ends"] and [points.count(x) for x in (1,.5,0)]==v["wdl"]
            assert sum(points)==v["points"] and colors==v["colors"] and work==v["work"]
            assert probed==v["replayed"] and len(points)==2*v["pairs"]==2*n
            pairs=[(a+b)/2 for a,b in zip(points[::2],points[1::2],strict=True)]
            assert [pairs.count(j/4) for j in range(5)]==v["bins"]
            if stage!="fresh":
                key=k if stage=="screen" else "deep"
                scores[key]=pairs
                early[key]=[int(0<j<=20) for j in switch]
                exposure=report["exposure"][key]
                assert switch.count(0)==exposure["same"]
                assert prior==exposure["earlier_score_or_depth"] and before==exposure["before_switch"]
                for width,num in exposure["within"].items():
                    assert num==sum(0<j<=int(width) for j in switch)
            for label,points_ in (("main",points),("cap_loss",penalized)):
                total=[(a+b)/2 for a,b in zip(points_[::2],points_[1::2],strict=True)]
                mu=mean(total)
                se=stdev(total)/math.sqrt(n)
                e=t.ppf(.975,n-1)*se
                r=v[label]
                assert abs(se-r["se"])<1e-10
                for y,w,z in zip([mu,mu-e,mu+e],[r["score"],*r["ci"]],[r["elo"],*r["elo_ci"]],strict=True):
                    assert abs(y-w)<1e-10 and abs(400*math.log10(y/(1-y))-z)<1e-7
            print(stage,k,len(pairs),"pairs,",turns,"turns, Elo",round(v["main"]["elo"],2))
        if stage=="screen":
            assert min(result,key=lambda k:(-result[k]["points"],k))==choice["arm"]
            assert set(result)==set(get("build.json")["arms"])-{"X"}
        elif stage=="transfer":
            assert list(result)==["synth"]
        else:
            assert list(result)==[choice["arm"]]
            plan=get("precision.json")
            assert plan["source"]==sha(EV/"fresh-result.json") and plan["arm"]==choice["arm"]
            factor=1600/math.log(10)*v["main"]["se"]
            assert abs(plan["detectable80"]-2.802*factor)<1e-8
            assert plan["games5"]==math.ceil(n*(factor*2.802/5)**2)*2
    for label,series in (("interaction",scores),("within20",early)):
        diff=[a-b for a,b in zip(series["deep"],series["synth"],strict=True)]
        interval(list(enumerate(diff)),dict(report[label],n=512,groups=512))
    panel=get("panel.json")
    assert panel["source"]==choice["screen"] and panel["family_size"]==12
    for pair,count in panel["identical_games"].items():
        a,b=pair.split("-")
        assert count==sum(x==y for x,y in zip(histories[a],histories[b],strict=True))
    for group in ("screen_vs_X","synth_minus"):
        for k,r in panel[group].items():
            rows=([a-.5 for a in scores[k]] if group=="screen_vs_X" else
                  [a-b for a,b in zip(scores["synth"],scores[k],strict=True)])
            interval(list(enumerate(rows)),dict(r,n=512,groups=512))
            half=100*t.ppf(1-.025/12,511)*stdev(rows)/math.sqrt(512)
            for x,sign in zip(r["simultaneous"],(-1,1),strict=True):
                assert abs(x-r["pp"]-sign*half)<1e-8


if __name__=="__main__":
    for cmd in sys.argv[1:] or ["files","cooling","requests","sensitivity","direction","proxy","models",
                               "reach","reuse","shared","ordinal","carry","history","consumers","games"]:
        dict(files=files,requests=requests,sensitivity=sensitivity,direction=direction,reach=reach,
             proxy=proxy,models=models,reuse=reuse,shared=shared,carry=carry,history=history,openings=openings,
             consumers=consumers,ordinal=ordinal,cooling=cooling,games=games,legal=lambda: games(True))[cmd]()
