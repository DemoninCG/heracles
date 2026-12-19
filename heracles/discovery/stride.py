#!/usr/bin/env python3
"""D47. Take D46 P to the three timing workloads, one presealed review per suite."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

import chess
import footprint_data as fp
import footprint_resume as resume
import footprint_score as score
from footprint_data import HERE, HOME, PILOT, digest, load, save
from owner import GOLDEN, fixtures
import short_roots

LOCK = PILOT/"stride.md"
DATA = PILOT/"stride"
SETS = ("ordinary","late","transfer")
ARMS = ("G","P","fastP")
REFERENCE = PILOT/"parcel/B-trace.json"
TICKS = PILOT/"threshold/G-jit.json"
PRIOR = fp.DATA/"result.json"
BIT = 1<<fp.ACTIVE.index("P")


def pins():
    assert digest(LOCK)=="39ad04ade474b507433333389650e0e61f9f468c07f77859b469ed48e73d1b63"
    assert digest(PRIOR)=="cc4a70b9932d57e67bdeb42c6c2070f8bc337014206fedaca3878ce6c609dada"
    assert digest(REFERENCE)=="dda329fb1a8432c380be701edb08d5b88f5cb44eee07e3fd44bd7862414f4dac"
    assert digest(TICKS)=="57e711b26c1f205b457860bf52e618d7eb0d52a94a570f6345c1f31c262f447a"
    plan = load(PRIOR)
    assert plan["advance"] and plan["nominee"]=="P" and plan["seal"]==digest(fp.DATA/"seal.json")
    assert plan["transfer"]["record"]==digest(resume.TARGET)
    assert digest(resume.PAIR)==load(resume.TARGET)["pair"]
    d = load(fp.DATA/"seal.json")["design"]
    assert d["sources"]==score.inputs() and d["prices"]==score.COST and d["clocks"]==score.UNIT
    assert load(fp.DATA/"design.json")["inputs"]==fp.pins()
    paths = (LOCK,Path(__file__),PRIOR,resume.PAIR,HERE/"footprint_resume.py",REFERENCE,TICKS,
             HERE/"owner.py",HERE/"short_roots.py",HOME/"trials/reference.py",
             GOLDEN/"SprintAD.json",GOLDEN/"late.json",PILOT/"package-transfer.json")
    return {str(p.relative_to(HOME)):digest(p) for p in paths}


def verify_builds(builds,root=None):
    expected = resume.verify()
    twins = load(resume.PAIR)["audit"]
    for k,b in builds.items():
        if k=="fastP":
            assert b==expected[k] and b["preflight"]==[1,30]
        else:
            assert k in ("G","P") and b["sources"]==expected[k]["sources"] and b["flags"]==fp.flags(k)
            info = b["identity"]
            assert info["raw"]==b["binary"] and info["canonical"]==twins[k][0]["canonical"]
            image = gzip.decompress((fp.DATA/f"normalized-{k}.gz").read_bytes())
            if root is not None:
                assert resume.canonical((root/k).read_bytes(),root)==(image,info)
            # Reconstruct even after the temporary directories are gone.
            buf = bytearray(image)
            p = info["directory"].encode()
            for i in info["paths"].values():
                buf[i:i+len(p)]=p
            buf[904:924]=bytes.fromhex(info["build_id"])
            assert resume.canonical(bytes(buf),info["directory"])==(image,info)


def capture(root,arm,name,suite):
    start = time.monotonic()
    run = subprocess.run([root/arm,str(suite["nodes"])],capture_output=True,
                         input=("\n".join(suite["lines"])+"\n").encode())
    dt = round(time.monotonic()-start,3)
    path = DATA/f"{arm}-{name}.gz"
    if run.stderr:
        with path.open("xb") as f:
            f.write(gzip.compress(run.stderr,compresslevel=4,mtime=0))
    lines = run.stdout.decode().splitlines()
    work = sum(int(l.split()[-1]) for l in lines if l and l.split()[-1].isdecimal())
    print(arm,name,run.returncode,len(lines),work,dt,flush=True)
    return dict(code=run.returncode,lines=lines,events=digest(path) if run.stderr else None,
                work=work,seconds=dt)


def collect(active):
    start = time.monotonic()
    inp = pins()
    suites = fixtures()
    short_roots.check(suites)
    assert tuple(suites)==SETS
    if active:
        audit()
    else:
        DATA.mkdir(exist_ok=False)
    arms = ARMS[1:] if active else ARMS[:1]
    f = DATA/("active.json" if active else "baseline.json")
    assert not f.exists() and all(not list(DATA.glob(a+"-*.gz")) for a in arms)
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as d:
        root = Path(d)
        builds = fp.compile_all(root,arms)
        for k in arms:
            if k!="fastP":
                builds[k]["identity"]=resume.canonical((root/k).read_bytes(),root)[1]
        verify_builds(builds,root)
        jobs = [(k,s) for k in arms for s in SETS]
        with ThreadPoolExecutor(4) as pool:
            tasks = [pool.submit(capture,root,k,s,suites[s]) for k,s in jobs]
            runs = {a:{} for a in arms}
            for (k,s),task in zip(jobs,tasks,strict=True):
                runs[k][s]=task.result()
    rec = dict(inputs=inp,seal=digest(DATA/"seal.json") if active else None,builds=builds,runs=runs,
               seconds=round(time.monotonic()-start,3))
    save(f,rec)
    records(active)
    print(f.name,digest(f),rec["seconds"])


def records(active):
    data = load(DATA/("active.json" if active else "baseline.json"))
    assert data["inputs"]==pins() and data["seal"]==(digest(DATA/"seal.json") if active else None)
    builds,runs = data["builds"],data["runs"]
    assert list(builds)==list(runs)==list(ARMS[1:] if active else ARMS[:1])
    verify_builds(builds)
    for k,t in runs.items():
        assert tuple(t)==SETS
        for name,s in fixtures().items():
            v = t[name]
            assert not v["code"] and len(v["lines"])==len(s["host"])
            assert v["work"]==sum(int(l.split()[-1]) for l in v["lines"])
            if k=="fastP":
                assert v["events"] is None and v["lines"]==runs["P"][name]["lines"]
            else:
                assert v["events"]==digest(DATA/f"{k}-{name}.gz")
            if k=="G":
                assert v["lines"]==s["host"]==load(REFERENCE)["suites"][name]["lines"]
    return runs["P" if active else "G"]


class Position(chess.Board):
    def ply(self):
        # A loaded FEN starts an empty history regardless of its fullmove field.
        return len(self.move_stack)


def positions(suite):
    for l in suite["lines"]:
        if l.startswith("+"):
            board.push_uci(l[1:])
            continue
        if not l.startswith("?"):
            board,leg = Position(l.removeprefix("!")),0
            if l.startswith("!"):
                continue
        assert board.is_valid() and 0<=leg<=2
        yield board,leg
        leg+=1


def edges():
    score.orbit_keys.read()
    moves = [set(),set()]
    for color,_,delta in score.orbit_keys.population():
        moves[color].add(delta)
    return moves


def read(name,arm,run,moves):
    suites = fixtures()
    suite = suites[name]
    forced = short_roots.check(suites)[name]
    original = score.grant
    ages = Counter()
    def grant(*args):
        event,info = original(*args)
        if event[1]&BIT:
            ages[info["old"]]+=1
        # D46 had just two turns. The C counter counts old hits, not age.
        info["old"]=int(info["old"]>0)
        return event,info
    rows = []
    with gzip.open(DATA/f"{arm}-{name}.gz","rb") as src, \
            patch.object(score,"CAPS",(suite["nodes"],)*3),patch.object(score,"grant",grant):
        for i,((pos,leg),line) in enumerate(zip(positions(suite),run["lines"],strict=True)):
            ages.clear()
            if i in forced:
                assert (pos.fen(),line)==forced[i]
                a = score.answer(pos,line,True)
                choices = fp.ACTIVE if arm=="G" else arm
                bills = {k:{f:int(k in "BJ" and f=="clear") for f in fp.FIELDS} for k in choices}
                facts = dict.fromkeys(fp.AUDIT,0)
                assert src.readline().split()==[b"R",b"0",b"1"]+[
                    str(v).encode() for d in [*bills.values(),facts] for v in d.values()]
                assert score.price("P",bills["P"])==0
                entry = a,[],bills,facts,{}
            else:
                entry = score.turn(src,arm,pos,leg,moves,line)
            assert sum(ages.values())==entry[2]["P"]["grants"]
            if arm=="P":
                assert ages[1]+ages[2]==entry[3]["old"]
            rows.append((entry,[ages[j] for j in range(3)]))
        footer = src.read().decode().splitlines()
        assert len(footer)==8 and footer[0].startswith("depth:") and footer[4].startswith("draw:")
        if arm=="G":
            assert footer==load(REFERENCE)["suites"][name]["footer"]
    return rows


def review(name,run,moves):
    turns = read(name,"G",run,moves)
    baseline = [x for x,_ in turns]
    forecast = score.forecast(baseline,"P")
    rows = []
    for (a,_,bills,_,seen),ages in turns:
        complete = [(start,end,disagree) for start,(end,stop,mask,_,disagree) in seen.items()
                    if not stop and mask&BIT]
        changes = len({a["move"],*(m for _,_,m in a["turns"][-3:])})
        flips = sum(f for _,_,f in complete)
        rows.append(dict(ages=ages,distinct=changes,volume=score.union(complete),contradictions=flips,
                         weighted=flips*changes,interrupted=bills["P"]["grants"]-len(complete)))
    for k,v in (("volume","covered"),("contradictions","contradictions"),("interrupted","interrupted")):
        assert sum(r[k] for r in rows)==forecast[v]
    assert forecast["work"]==run["work"]
    ranks = {}
    order = list(range(len(rows)))
    for field in ("volume","contradictions","weighted"):
        order.sort(key=lambda i:-rows[i][field])
        ranks[field]=order[:len(order)//4]
    return dict(forecast=forecast,ranks=ranks,rows=rows)


def seal():
    base = records(False)
    moves = edges()
    return dict(inputs=pins(),baseline=digest(DATA/"baseline.json"),
                blocks={n:review(n,base[n],moves) for n in SETS})


def audit():
    s = seal()
    assert s==load(DATA/"seal.json")
    return s


def study(name,run,plan,moves):
    stats,traffic = Counter(),Counter()
    rows = []
    suite = fixtures()[name]
    active = read(name,"P",run,moves)
    for ((b,steps,bills,facts,_),ages),g,(pos,leg) in zip(active,suite["host"],positions(suite),strict=True):
        a = score.answer(pos,g,b["nodes"]==1)
        d = min(len(a["turns"]),len(b["turns"]))
        assert d or a["nodes"]==b["nodes"]==1
        stats.update(facts)
        traffic.update(bills["P"])
        rows.append(dict(age=ages,leg=leg,move=a["move"]!=b["move"],score=a["score"]!=b["score"],
                         depth=b["depth"]-a["depth"],base=a["nodes"],new=b["nodes"],
                         last=score.milestone(a,b,steps,"P",d),prior=score.milestone(a,b,steps,"P",d-1)))
    base = plan["forecast"]["work"]
    assert sum(r["base"] for r in rows)==base and sum(r["new"] for r in rows)==run["work"]
    last = score.compare(rows,"last")
    unit = sum(load(TICKS)["ticks"][name])*123728/base
    last["repriced"]=last["gross"]-last["toll"]*score.UNIT/unit
    depth = [r["depth"] for r in rows]
    changed = [i for i,r in enumerate(rows) if r["move"]]
    yields = {k:len(set(v)&set(changed)) for k,v in plan["ranks"].items()}
    yields.update(uniform=len(changed)/4,lead=yields["weighted"]-yields["contradictions"],
                  replication=yields["contradictions"]-yields["volume"])
    gates = dict(median=last["median"]>0,pooled=last["net"]>=(1 if name=="late" else .25),
                 double=last["double"]>=0,depth=sum(depth)*20>=-len(rows))
    return dict(gates=gates,review=yields,work=run["work"],base=base,unit=unit,
                ages=[sum(r["age"][i] for r in rows) for i in range(3)],stats=stats,traffic=traffic,
                last=last,prior=score.compare(rows,"prior"),changes=changed,scores=sum(r["score"] for r in rows),
                depth=sum(depth),steps=[sum(x>0 for x in depth),depth.count(0),sum(x<0 for x in depth)],
                forced=[i for i,r in enumerate(rows) if not r["last"]],rows=rows)


def result():
    plan = audit()
    active = records(True)
    moves = edges()
    blocks = {n:study(n,active[n],plan["blocks"][n],moves) for n in SETS}
    counts = sum(b["base"]+2*b["work"] for b in blocks.values())
    assert counts<=65000000 and sum(b["base"] for b in blocks.values())==20695976
    def passes(field):
        a,b,c = (blocks[n]["review"][field] for n in SETS)
        return c>=2 and a+b>=0
    return dict(seal=digest(DATA/"seal.json"),active=digest(DATA/"active.json"),counts=counts,
                keep_weighted=passes("lead"),replicated=passes("replication"),
                advance=all(all(r["gates"].values()) for r in blocks.values()),blocks=blocks)


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["baseline"],["select"],["active"],["result"]):
        raise SystemExit("stride.py [baseline|select|active|result] with assertions")
    t = time.monotonic()
    if sys.argv[1:] in (["baseline"],["active"]):
        collect(sys.argv[1]=="active")
    else:
        if sys.argv[1:]==["select"]:
            assert not (DATA/"active.json").exists() and not list(DATA.glob("P-*.gz"))
            r,path = seal(),DATA/"seal.json"
            save(path,r)
        else:
            r,path = result(),DATA/"result.json"
            if sys.argv[1:]:
                save(path,r)
            else:
                assert r==load(path)
            print({k:v for k,v in r.items() if k!="blocks"})
        for n,b in r["blocks"].items():
            print(n,{k:v for k,v in b.items() if k not in ("rows","changes","ranks","traffic")})
        print(digest(path),round(time.monotonic()-t,3),"s")
