#!/usr/bin/env python3
"""D33. Account for overlapping reduced moves before valuing their retries."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from itertools import combinations, product
import json
from pathlib import Path
import subprocess
import sys
import time

import numpy as np
from audit import verify_request
from reply_score import ARMS, IDS, ORDERS
from round import MODELS, generate, sha
from scout_data import DATA, HERE, LOCK, TESTS, digest, load, read, save

MODES = ("cheap","verified")
FAMILIES = ["H","K","L","M","N"]
TASK = "Choose the ID for highest verified net per 100 search counts on new roots. If none is worthwhile, select the pass ID."
FACTS = ["depth<=4","reduced depth=1","reduction>=3","move number>=6",
         "prior quiet slots>=3","history<=0","history<0","not improving",
         "static<=alpha-64","nonpawn","running best<=alpha-32",
         "previous eligible scout<=alpha-32","previous eligible scout cost<=2",
         "any earlier eligible retry"]


def catalog():
    groups = {"H":["*"],**{f:[] for f in FAMILIES[1:]}}
    for size in range(4):
        for letters in combinations(TESTS[:10],size):
            for signed in product(*[(k,k.lower()) for k in letters]):
                prefix = "".join(signed)
                if size:
                    groups["H"].append(prefix)
                if size<3:
                    for f in FAMILIES[1:]:
                        groups[f].extend([prefix+f,prefix+f.lower()])
    return groups


def mask(rule):
    if rule=="*":
        return 0,0
    # The high bit never occurs in a real observation.
    if not rule:
        return 16384,16384
    bits = [1<<TESTS.index(k.upper()) for k in rule]
    return sum(bits),sum(b for b,k in zip(bits,rule) if k.isupper())


def price(x,mode):
    if mode=="cheap":
        end,sc,stop = (x[k] for k in ("mid","scout","first_stop"))
    else:
        end,sc,stop = (x[k] for k in ("end","final","stop"))
    cut = (stop==0)&(sc>x["alpha"])
    low = (stop==0)&~cut
    raised = low&(sc>x["best"])
    work = low*(end-x["start"])
    credit = np.minimum(work,64)
    penalty = cut*(128<<(x["depth"]-3))
    return dict(work=work,credit=credit,raised=raised,cuts=cut,penalty=penalty,stops=stop,
                net=credit-8*raised-penalty)


def solve(rows):
    # For a fixed subset of letters only one assignment can fire per
    # event. Reject it iff ANY enclosing move has the same masked bits.
    # Most events have no ancestors: aggregate those by bits just once.
    flat = np.zeros((2,16384),np.int64)
    nested = []
    for row in rows:
        x = row["x"]
        bits = x["bits"]
        values = np.array([price(x,m)["net"] for m in MODES])
        parents = np.full(len(bits)+1,len(bits),np.int32)
        after = np.searchsorted(x["start"],x["end"])
        for i in np.flatnonzero(after>np.arange(1,len(bits)+1)):
            parents[i+1:after[i]] = i
        first = parents[:-1]==len(bits)
        for out,w in zip(flat,values):
            np.add.at(out,bits[first],w[first])
        idx = np.flatnonzero(~first)
        while len(idx):
            # Bucket paths by length so a padding sentinel cannot match "*".
            j = parents[idx]
            length = 1
            while (j<len(bits)).all():
                length += 1
                j = parents[j]
            leaf = j==len(bits)
            seq = [idx[leaf]]
            for _ in range(length-1):
                seq.append(parents[seq[-1]])
            nested.append((length,bits[seq],values[:,seq[0]]))
            idx = idx[~leaf]
    active = np.flatnonzero(np.any(flat!=0,axis=0))
    paths = []
    for k in sorted({p[0] for p in nested}):
        path,net = [np.concatenate([p[t] for p in nested if p[0]==k],axis=1) for t in (1,2)]
        paths.append((path,net))
    rules = catalog()
    masks = {}
    for group in rules.values():
        for rule in group:
            need,required = mask(rule)
            masks.setdefault(need,[]).append((required,rule))
    totals = {m:{"":0} for m in MODES}
    for need,options in masks.items():
        prices = np.zeros_like(flat)
        for col,out in zip(flat,prices):
            np.add.at(out,active&need,col[active])
        for path,net in paths:
            keys = path&need
            use = (keys[1:]!=keys[0]).all(axis=0)
            for col,out in zip(net,prices):
                np.add.at(out,keys[0,use],col[use])
        for required,rule in options:
            for m,v in zip(MODES,prices[:,required]):
                totals[m][rule] = int(v)
    assert len(totals["cheap"])==2770
    return totals


def choose(t,options=None):
    def key(k):
        return -t[k],len(k.replace("*","")),k
    return min(t if options is None else options,key=key)


def selected(row,rule):
    # Independent linear sweep. Even a nested trigger's full end cannot
    # extend the maximum past the enclosing trigger's end.
    x = row["x"]
    need,required = mask(rule)
    hit = (x["bits"]&need)==required
    frontier = np.maximum.accumulate(hit*x["end"])
    hit[1:] &= frontier[:-1]<=x["start"][1:]
    return hit


def report(rows,rule,mode):
    sums = [Counter() for _ in range(5)]
    by_depth = Counter()
    for row in rows:
        x = row["x"]
        hit = selected(row,rule)
        c = Counter({k:int(v[hit].sum()) for k,v in price(x,mode).items()})
        c.update(counts=row["work"],actions=int(hit.sum()),positive=int(c["net"]>0),roots=1,
                 retries=int((hit&(x["mid"]<x["end"])).sum()))
        assert c["work"]<=row["work"] and c["net"]==c["credit"]-8*c["raised"]-c["penalty"]
        for j in (0,1 if row["warm"] else 2,3 if 40<=row["ply"]<=120 else 4):
            sums[j].update(c)
        by_depth.update(map(str,x["depth"][hit&(x["stop"]==0)&(x["final"]>x["alpha"])]))
    r = dict(sums[0])
    for k,part in zip(("warm","cold","middle","outside"),sums[1:]):
        r[k] = dict(part)
    r.update(score=100*r["net"]/r["counts"],gross=100*r["work"]/r["counts"],
             verified_cuts_by_depth=dict(sorted(by_depth.items())))
    return r


def inventory(rows):
    total = Counter()
    for row in rows:
        x = row["x"]
        retry = x["mid"]<x["end"]
        cut = (x["final"]>x["alpha"])&(x["stop"]==0)
        assert np.all(~cut|retry)
        total.update(roots=1,warm=row["warm"],work=row["work"],offers=len(retry),samples=row["samples"],
                     reduced_stops=int(x["first_stop"].sum()),retries=int(retry.sum()),
                     retry_stops=int((retry&(x["stop"]>0)).sum()),confirmed=int(cut.sum()))
    total["counts"] = total["warm"]+total["work"]
    return dict(total)


def study(half,rules=()):
    rows = read(half)
    t = solve(rows)
    options = catalog()
    n = {m:{"H":choose(v,["",*options["H"]]),"G":choose(v)} for m,v in t.items()}
    menu = [choose(t["cheap"],options[f]) for f in FAMILIES]+[""]
    show = list(dict.fromkeys([*rules,*menu,"*",*(r for s in n.values() for r in s.values())]))
    prices = {m:{k:report(rows,k,m) for k in show} for m in MODES}
    assert all(r["net"]==t[m][k] for m,p in prices.items() for k,r in p.items())
    return dict(data=digest(DATA/(half+".json")),inventory=inventory(rows),winners=n,menu=menu,
                top={m:choose(v,menu) for m,v in t.items()},prices=prices,nets=t)


def jobs(d):
    if d["top"]["cheap"]==d["top"]["verified"]:
        return []
    return [[a,i,m] for i in range(2) for j,a in enumerate(ARMS)
            for m in (MODES if (i+j)%2==0 else MODES[::-1])]


def prompt(d,i,mode):
    mapping = {k:d["menu"][j] for k,j in zip(IDS,ORDERS[i],strict=True)}
    def describe(rule):
        if not rule:
            return "do not skip anything"
        if rule=="*":
            return "skip every eligible"
        return " AND ".join(("" if c.isupper() else "NOT ")+FACTS[TESTS.index(c.upper())] for c in rule)
    text = """Choose a pruning rule for a chess search. A late, nonchecking legal quiet
move at a depth 3-7 zero-window node gets a reduced scout. A score above
alpha triggers a full-depth retry. Only a retry still above alpha cuts
off. We are considering skipping some scouts. Score the skipped work
on the original trace; no double counting nested moves. A completed
fail-low earns up to 64 counts of search avoided, minus 8 if it improved
the running best. Lost cutoff costs 128 * 2^(depth-3), no work credit.
Unfinished costs and earns zero. Verified pricing uses both searches'
work and the FINAL result. Cheap pricing stops after the reduced scout,
charging even a false alarm as a lost cutoff. All rules were optimized
on the cheap price within different feature sets. History is a move
ordering score. Prior scout and retry facts only refer to earlier
eligible siblings of this parent; missing prior tests are false.
Higher net is better. New block: 128 different roots, same procedure.
Design block: 128 roots. ID: skip condition | actions cheap_cuts cheap_net"""
    if mode=="verified":
        text += " verified_cuts verified_net"
    lines = [text]
    for ident,rule in mapping.items():
        v = d["prices"]["cheap"][rule]
        numbers = [v["actions"],v["cuts"],v["net"]]
        if mode=="verified":
            r = d["prices"]["verified"][rule]
            numbers.extend([r["cuts"],r["net"]])
        lines.append(f"{ident}: {describe(rule)} | "+" ".join(map(str,numbers)))
    return "\n".join(lines),mapping


def issue(d):
    assert not any((DATA/n).exists() for n in ("seal.json","routes.plan","transfer.json","transfer.gz"))
    plan = jobs(d)
    if plan:
        save(DATA/"routes.plan",dict(design=sha(json.dumps(d)),jobs=plan,models=MODELS,
                                     started=datetime.now(timezone.utc).isoformat(),
                                     client=subprocess.check_output(["opencode","--version"],text=True).strip()))
        def one(job):
            arm,i,mode = job
            text,mapping = prompt(d,i,mode)
            log = generate(arm,text,IDS,TASK)
            save(DATA/f"{arm}-{i}-{mode}.json",dict(input=text,ids=mapping,question=TASK,response=log))
            print(job,log.get("text",log.get("error")),log["seconds"],flush=True)
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(one,plan))
    save(DATA/"seal.json",seal(d))


def seal(d):
    files = {p.name:digest(p) for p in (LOCK,Path(__file__),HERE/"round.py",HERE/"reply_score.py",
                                         HERE/"audit.py")}
    result = dict(design=d,files=files,choices={},errors=[])
    if not jobs(d):
        return result
    plan = load(DATA/"routes.plan")
    assert plan["design"]==sha(json.dumps(d)) and plan["models"]==MODELS and plan["jobs"]==jobs(d)
    files["routes.plan"] = digest(DATA/"routes.plan")
    picks = {m:{a:[] for a in ARMS} for m in MODES}
    for arm,i,m in jobs(d):
        path = DATA/f"{arm}-{i}-{m}.json"
        files[path.name] = digest(path)
        rec = load(path)
        text,mapping = prompt(d,i,m)
        assert rec["input"]==text and rec["question"]==TASK and rec["ids"]==mapping
        reply = rec["response"]
        k = reply.get("text")
        if arm in ("D","G2") and k not in mapping:
            raw = json.dumps(dict(model=MODELS[arm],input=[dict(type="text",text=text)],
                                  questions=[dict(name="pick",type="choice",instructions=TASK,
                                                  choices=[dict(value=v) for v in IDS])]),ensure_ascii=False)
            assert reply["request_sha"]==sha(raw) and reply["input_bytes"]==len(raw.encode())
        else:
            verify_request(MODELS,arm,reply,text,IDS,TASK)
        if k not in mapping or "error" in reply:
            result["errors"].append(path.name)
            k = None
        picks[m][arm].append(mapping.get(k,""))
    result["choices"] = picks
    return result


def audit():
    result = seal(study("design"))
    assert result==load(DATA/"seal.json")
    return result


def routing(plan,target):
    if not plan["choices"]:
        return None
    menu = plan["design"]["menu"]
    best = choose(target["nets"]["verified"],menu)
    score = target["prices"]["verified"]
    gap = {k:score[best]["score"]-score[k]["score"] for k in menu}
    r = {m:{a:sum(gap[k] for k in picks)/len(picks) for a,picks in items.items()}
         for m,items in plan["choices"].items()}
    old,new = [r[m] for m in MODES]
    return dict(best=best,uniform=sum(gap.values())/len(menu),regret=r,
                keep=sum(new.values())<sum(old.values()) and all(new[a]<=old[a] for a in ARMS))


def result():
    plan = audit()
    d = plan["design"]
    picks = d["winners"]
    k = picks["verified"]["G"]
    t = study("transfer",d["prices"]["verified"])
    v = t["prices"]["verified"]
    primary = v[k]
    def compare(rival):
        a,b = primary,v[rival]
        lead = a["net"]-b["net"]
        risk = a["cuts"]*max(1,b["actions"])<=b["cuts"]*max(1,a["actions"])
        return dict(rival=rival,delta=100*lead/a["counts"],risk=risk,keep=risk and 400*lead>=a["counts"])
    def gate(r):
        return dict(gross=100*r["work"]>=3*r["counts"],net=200*r["net"]>=3*r["counts"],
                    risk=500*r["cuts"]<=r["actions"],spread=r["positive"]>=64,
                    strata=all(r[s]["net"]>0 for s in ("warm","cold","middle")))
    gates = {h:gate(part["prices"]["verified"][k]) for h,part in (("design",d),("transfer",t))}
    return dict(seal=digest(DATA/"seal.json"),nominations=picks,primary=k,transfer=t,gates=gates,
                retries=compare(picks["cheap"]["G"]),siblings=compare(picks["verified"]["H"]),
                routing=routing(plan,t),advance=all(all(g.values()) for g in gates.values()))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["issue"],["result"]):
        raise SystemExit("use scout_score.py [issue|result] with assertions")
    start = time.monotonic()
    if sys.argv[1:]==["issue"]:
        d = study("design")
        print(d["inventory"],d["winners"],d["menu"],d["top"],len(jobs(d)),"requests",flush=True)
        issue(d)
        print(load(DATA/"seal.json")["choices"])
    else:
        r = result()
        output = DATA/"result.json"
        if len(sys.argv)==2:
            save(output,r)
        else:
            assert r==load(output)
        print({k:v for k,v in r.items() if k!="transfer"})
        print(r["transfer"]["inventory"],r["transfer"]["prices"]["verified"][r["primary"]])
    print(round(time.monotonic()-start,3),"s")
