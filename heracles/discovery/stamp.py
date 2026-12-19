#!/usr/bin/env python3
"""D55. Exact writer differential, and the cost of sampling physical writes from sparse snapshots."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np

from owner import GOLDEN, edit, fixtures
import relay
import short_roots
from stamp_proof import theorem
from stamp_write import DATA, HERE, HOME, PILOT, digest, load, save, seal

FIELDS = ("reads hit writes empty one two match0 match1 protect zero carried mate "
          "reset pass dirty way1").split()
RAW = DATA/"observed.json"
RESULT = DATA/"result.json"
PREV = PILOT/"parcel/B-trace.json"


def pins():
    assert load(DATA/"calls.json")==seal()
    prior = load(relay.DATA/"result.json")
    assert prior["retain"] and all(digest(relay.DATA/f)==h for f,h in prior["evidence"].items()
                                   if not f.endswith(".py"))
    assert relay.pins()==load(relay.stage_file("plain"))["inputs"]
    files = [Path(__file__),HERE/"stamp.h",HERE/"stamp.c",HERE/"stamp_proof.py",
             HERE/"stamp_write.py",HERE/"relay_score.py",HERE/"owner.py",HERE/"short_roots.py",
             HOME/"trials/probe.c",GOLDEN/"SprintAD.json",GOLDEN/"late.json",
             PILOT/"package-transfer.json",PREV,DATA/"marks.json",DATA/"marks.md",DATA/"calls.json"]
    return {str(p.relative_to(HOME)):digest(p) for p in files}


def build(dst):
    src,_ = relay.checked("Y")
    manifest = src/"manifest.json"
    assert digest(manifest)==relay.old.pace.BUILD
    assert all(digest(src/k)==v for k,v in load(manifest)["source"].items())
    eng = dst/"engine"
    shutil.copytree(src/"heracles/engine",eng)
    f = eng/"search.c"
    s = f.read_text()
    assert s.count("tt_store(")==4 and s.count("tt_probe(")==3
    f.write_text('#include "stamp.h"\n'+s.replace("tt_store(","stamp_write(").replace("tt_probe(","stamp_read("))
    p = dst/"probe.c"
    s = edit((HOME/"trials/probe.c").read_text(),"    board_init_tables();","""    assert(argc==3);
    stamp_events=fopen(argv[2],"wbx");
    assert(stamp_events);
    board_init_tables();""")
    s = edit(s,"        move_to_str(res.best_move, move);","        stamp_report();\n        move_to_str(res.best_move, move);")
    p.write_text(edit(s,"    tt_free();","    assert(!fclose(stamp_events));\n    tt_free();"))
    header = dst/"stamp_relay.h"
    header.write_text((HERE/"relay.c").read_text().split("int main(")[0])
    for source,target in ((p,"suite"),(HERE/"stamp.c","pairs")):
        subprocess.run([*relay.CC,"-DPLAIN","-I",eng,"-I",dst,"-I",HERE,source,"-o",dst/target],check=True)
    return {a.name:digest(a) for a in (manifest,f,p,header,dst/"suite",dst/"pairs")}


def jobs():
    suites = fixtures()
    short_roots.check(suites)
    for name,s in suites.items():
        yield name,("\n".join(s["lines"])+"\n").encode(),s["nodes"],s["host"],[]
    plain = load(relay.stage_file("plain"))["records"]
    blocks = relay.packs(gzip.decompress(relay.PACK.read_bytes()),load(relay.stage_file("collect"))["records"])
    for i,(case,record,block) in enumerate(zip(relay.cases(),plain,blocks,strict=True)):
        assert relay.sha(block)==record["pack"]
        (_,_,_,moves,legal,turns),_,warm,_ = case
        cmd,refs,targets = [],[],[]
        earlier = iter(warm)
        for j,t in enumerate(turns):
            def query(k,ref):
                n,d = relay.stop(t[k-10])
                cmd.append(f"? {n} {d}")
                refs.append(ref)
            cmd.append("!")
            for k,m in enumerate(moves):
                if k in legal:
                    query(k,next(earlier))
                cmd.append("+"+m)
            cmd.append("*")
            targets.append(len(refs))
            for _ in range(2):
                query(len(moves),record["lines"][2*j:2*j+2])
        assert next(earlier,None) is None
        yield str(i),("\n".join(cmd)+"\n").encode(),block,refs,targets


def differences(a,b):
    assert a.shape==b.shape and np.array_equal(a[:,:10],b[:,:10])
    delta = a[:,10]^b[:,10]
    return dict(same=hashlib.sha256(a[:,:10].tobytes()).hexdigest(),
                destination=int((delta&1).sum()),action=int((delta>>1).sum()),
                inherited=int(np.count_nonzero(a[:,11]!=b[:,11])))


def execute(dst,job):
    name,cmd,inp,refs,targets = job
    stream = dst/(name+".raw")
    if targets:
        f = dst/(name+".pack")
        f.write_bytes(inp)
        args = [dst/"pairs",f,stream]
    else:
        args = [dst/"suite",str(inp),stream]
    r = subprocess.run(args,input=cmd,capture_output=True)
    raw = stream.read_bytes()
    stream.unlink()
    rec = dict(input=relay.sha(cmd),code=r.returncode,lines=r.stdout.decode().splitlines(),
               stats=r.stderr.decode().splitlines(),trace=relay.sha(raw),bytes=len(raw))
    if r.returncode:
        return rec
    stats = [list(map(int,s.split())) for s in rec["stats"]]
    events = np.frombuffer(raw,dtype="<u2").reshape(-1,12)
    parts = []
    pos = 0
    for row in stats:
        n = row[0]+row[2]
        parts.append(events[pos:pos+n])
        pos+=n
    rec.update(stats=stats,cases=[hashlib.sha256(a).hexdigest() for a in parts])
    assert pos==len(events)
    rec["diff"] = []
    for k in targets:
        try:
            rec["diff"].append(differences(parts[k],parts[k+1]))
        except AssertionError:
            rec["mismatch"] = k
            break
    return rec


def collect():
    t = time.monotonic()
    assert not RAW.exists() and not RESULT.exists() and sys.byteorder=="little"
    designs = list(jobs())
    estimate = sum(int((ref[0] if isinstance(ref,list) else ref).split()[-1])
                   for _,_,_,refs,_ in designs for ref in refs)
    assert estimate==135086564<136000000
    rec = dict(inputs=pins(),theorem=theorem(),fields=FIELDS,observations={})
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp, ThreadPoolExecutor(4) as pool:
        dst = Path(tmp)
        rec["build"] = build(dst)
        for i in range(0,len(designs),4):
            batch = designs[i:i+4]
            running = [(j,pool.submit(execute,dst,j)) for j in batch]
            try:
                for j,f in running:
                    rec["observations"][j[0]] = f.result()
                for j in batch:
                    verify(j,rec["observations"][j[0]])
            except Exception:
                rec["seconds"] = round(time.monotonic()-t,3)
                save(DATA/"failure.json",rec)
                raise
    rec["seconds"] = round(time.monotonic()-t,3)
    save(RAW,rec)
    print(estimate,rec["seconds"],"s",digest(RAW))


def verify(job,r):
    _,cmd,_,refs,targets = job
    assert r["input"]==relay.sha(cmd) and r["code"]==0 and len(bytes.fromhex(r["trace"]))==32
    assert len(r["lines"])==(2 if targets else 1)*len(refs) and len(targets)==len(r["diff"])
    rows = []
    for i,(ref,stats,sha) in enumerate(zip(refs,r["stats"],r["cases"],strict=True)):
        if targets:
            lines = r["lines"][2*i:2*i+2]
            assert lines==ref if isinstance(ref,list) else lines[0]==ref
        else:
            assert r["lines"][i]==ref
        assert len(bytes.fromhex(sha))==32 and min(stats)>=0
        d = dict(zip(FIELDS,stats,strict=True))
        n = d["work"] = int((ref[0] if isinstance(ref,list) else ref).split()[-1])
        assert d["writes"]==d["empty"]+d["one"]+d["two"]<=d["reads"]<=n+1
        assert d["hit"]<=d["reads"] and d["carried"]<=d["zero"]<=d["writes"]
        assert d["protect"]<=d["match0"]+d["match1"]<=d["writes"]-d["empty"]
        assert d["way1"]<=d["writes"]-d["empty"] and d["mate"]<=d["writes"]-d["protect"]
        rows.append(d)
    for k,x in zip(targets,r["diff"],strict=True):
        a,b = rows[k:k+2]
        assert len(bytes.fromhex(x["same"]))==32
        assert all(a[z]==b[z] for z in ("reads","writes","hit","zero","work"))
        assert abs(a["way1"]-b["way1"])<=x["destination"]<=a["writes"]
        assert abs(a["protect"]-b["protect"])<=x["action"]<=a["writes"]
        assert abs(a["carried"]-b["carried"])<=x["inherited"]<=a["zero"]
    assert r["bytes"]==24*sum(d["reads"]+d["writes"] for d in rows)
    return rows


def total(rows):
    return {k:sum(row[k] for row in rows) for k in (*FIELDS,"work")}


def contrast(records):
    d,s = [total([r[i] for r in records]) for i in (0,1)]
    n = d["writes"]
    delta = {k:sum(r[2][k] for r in records) for k in ("destination","action","inherited")}
    return dict(dense=d,sparse=s,**delta,both_pp=100*(s["two"]-d["two"])/n,
                way_pct=100*delta["destination"]/n,
                dense_required=20*max(abs(s["two"]-d["two"]),delta["destination"])>n)


def score(rec):
    assert rec["inputs"]==pins() and rec["fields"]==FIELDS and rec["theorem"]==theorem()
    prior = load(PREV)["suites"]
    suites,warm,pairs = {},[],[]
    for job,(name,r) in zip(jobs(),rec["observations"].items(),strict=True):
        assert name==job[0]
        rows = verify(job,r)
        targets = job[-1]
        if targets:
            warm.extend(v for k,v in enumerate(rows) if all(k not in (j,j+1) for j in targets))
            pairs.extend((rows[j],rows[j+1],x) for j,x in zip(targets,r["diff"],strict=True))
        else:
            s = total(rows)
            # D39's publish() records full slot overwrites only.
            assert s["writes"]-s["protect"]==prior[name]["counts"]["stores"]
            s["rate"] = s["writes"]/s["work"]
            s["eligible"] = (s["empty"]+s["match0"]+s["match1"])/s["writes"]
            suites[name] = s
    assert len(warm)==876 and len(pairs)==128 and set(suites)==set(prior)
    halves = [contrast(pairs[:64]),contrast(pairs[64:])]
    both = contrast(pairs)
    assert total(warm)["work"]==86460114 and both["dense"]["work"]==13965237
    counts = sum(s["work"] for s in suites.values())+total(warm)["work"]+2*both["dense"]["work"]
    assert counts==135086564
    complete = not load(DATA/"calls.json")["errors"]
    marks = load(DATA/"marks.json")
    assert sorted(marks)==["LF","Lplus","SF","Splus"]
    delta = {}
    if complete:
        assert all(len(bits)==2 and set(bits)<={0,1} for bits in marks.values())
        delta = {k:sum(marks[k+"plus"])-sum(marks[k+"F"]) for k in "SL"}
    keep = complete and min(delta.values())>=0 and sum(delta.values())>=2
    return dict(raw=digest(RAW),counts=counts,suites=suites,warm=total(warm),halves=halves,pooled=both,
                dense_required=any(h["dense_required"] for h in halves),complete=complete,delta=delta,
                keep_question=keep,fund_writer=all(s["rate"]>=.15 for s in suites.values()),
                fund_shortcut=all(s["eligible"]>=.20 for s in suites.values()))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["collect"],["result"]):
        raise SystemExit("stamp.py [collect|result] with assertions")
    if sys.argv[1:]==["collect"]:
        collect()
    else:
        t = time.monotonic()
        r = score(load(RAW))
        if sys.argv[1:]:
            save(RESULT,r)
        assert r==load(RESULT)
        print([(k,v["rate"],v["eligible"]) for k,v in r["suites"].items()])
        print([(v["both_pp"],v["way_pct"]) for v in r["halves"]])
        print({k:v for k,v in r.items() if k not in ("halves","pooled","warm","suites")})
        print(digest(RESULT),round(time.monotonic()-t,3),"s")
