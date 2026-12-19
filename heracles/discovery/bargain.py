#!/usr/bin/env python3
"""D48. Verify the weaker question independently; count opportunities on G."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from bargain_write import DATA, HERE, HOME, PILOT, digest, load, save, seal
from owner import GOLDEN, edit, fixtures
from threshold_trace import CC, checked
import short_roots

FIELDS = ("qtt qlist partition quiet deferred castles doubles mover_k good immediate enter "
          "need_list scans replies pawns absent kings royal_hits retries stop limit removed avoid "
          "f_list x_list witness shorter nonmin any_saved material_saved").split()
RAW = DATA/"observed.json"
RESULT = DATA/"result.json"


def pins():
    assert seal()==load(DATA/"calls.json")
    files = [Path(__file__),HERE/"bargain.h",HERE/"bargain_write.py",HERE/"short_roots.py",
             HERE/"owner.py",HERE/"census.py",HERE/"threshold_trace.py",HERE/"threshold_build.py",
             HOME/"trials/probe.c",GOLDEN/"SprintAD.json",GOLDEN/"late.json",PILOT/"package-transfer.json",
             PILOT/"threshold/G.json",DATA/"calls.json",DATA/"marks.md",DATA/"marks.json"]
    return {str(p.relative_to(HOME)):digest(p) for p in files}


def theorem():
    values = [100,320,330,500,950]
    n = yes = alternatives = edges = 0
    for res in (0,1):
        for i,v in enumerate(values):
            for swap in range(20001):
                outcomes = [w-swap < (res^1) for w in values[:i+1]]
                assert all(outcomes)==(v<=swap-res)
                assert -32768<=100-swap<=950-swap<=32767
                n += 1
                yes += all(outcomes)
                alternatives += len(outcomes)
                edges += abs(v+res-swap)<=1
    assert edges==30
    return dict(states=n,guaranteed=yes,comparisons=alternatives,neighbors=edges)


def compile_probe(dst):
    src,_ = checked("G")
    eng = dst/"engine"
    shutil.copytree(src/"heracles/engine",eng)
    shutil.copyfile(HERE/"bargain.h",eng/"bargain.h")
    path = eng/"search.c"
    code = path.read_text()
    for site,args in zip(FIELDS[:5],("tt_move, 0","m, 0","cand, 0",
                                      "m, SEE_Q_MARGIN[depth]","m, SEE_C_MARGIN[depth]"),strict=True):
        code = edit(code,f"see_ge(b, {args})",f"exchange(b, {args}, {site.upper()})")
    assert "see_ge(" not in code
    path.write_text('#include "bargain.h"\n'+code)
    p = dst/"probe.c"
    t = edit((HOME/"trials/probe.c").read_text(),"    board_init_tables();",
             '    assert(argc==3);\n    events=fopen(argv[2],"wbx");\n    assert(events);\n    board_init_tables();')
    t = edit(t,"        move_to_str(res.best_move, move);","        bargain_report();\n        move_to_str(res.best_move, move);")
    p.write_text(edit(t,"    tt_free();","    assert(!fclose(events));\n    tt_free();"))
    subprocess.run([*CC,"-I",eng,p,"-o",dst/"observer"],check=True)
    assert digest(eng/"board.c")==digest(src/"heracles/engine/board.c")
    return {f.name:digest(f) for f in (p,path,eng/"board.c",dst/"observer")}


def observe(dst,name,case):
    path = dst/name
    r = subprocess.run([dst/"observer",str(case["nodes"]),path],input="\n".join(case["lines"])+"\n",
                       text=True,capture_output=True)
    if r.returncode:
        raise RuntimeError(name,r.stderr[-500:])
    assert r.stdout.splitlines()==case["host"]
    return dict(stream=digest(path),bytes=path.stat().st_size,lines=r.stdout.splitlines(),
                rows=[list(map(int,l.split())) for l in r.stderr.splitlines()])


def block(data,case):
    assert data["lines"]==case["host"] and len(bytes.fromhex(data["stream"]))==32
    for row,line in zip(data["rows"],case["host"],strict=True):
        d = dict(zip(FIELDS,row,strict=True))
        calls = sum(row[:5])
        assert min(row)>=0 and (int(line.split()[-1])!=1 or not any(row))
        assert calls==d["immediate"]+d["enter"] and calls>=d["good"]>=d["immediate"]
        assert d["scans"]==d["enter"]+d["retries"]+d["replies"] and d["replies"]==d["kings"]
        assert d["removed"]==d["retries"]+d["avoid"]+d["kings"]
        assert d["scans"]==d["absent"]+d["royal_hits"]+d["removed"]
        assert d["avoid"]==d["stop"]+d["limit"]
        assert d["witness"]<=d["stop"] and d["nonmin"]<=d["shorter"]<=d["witness"]
        assert d["need_list"]<=d["enter"] and d["f_list"]>=d["scans"]-d["pawns"]
        assert d["f_list"]-d["x_list"]==d["material_saved"]+d["any_saved"]
    v = dict(zip(FIELDS,map(sum,zip(*data["rows"],strict=True)),strict=True))
    n = sum(v[k] for k in FIELDS[:5])
    assert data["bytes"]==n*12
    return dict(work=sum(int(x.split()[-1]) for x in data["lines"]),calls=n,stats=v,
                list_pct=100*v["need_list"]/n,avoid_pct=100*v["avoid"]/v["removed"],
                saved_pct=100*(v["f_list"]-v["x_list"])/v["f_list"],
                material_pct=100*v["material_saved"]/v["f_list"])


def score(r):
    assert pins()==r["inputs"] and r["fields"]==FIELDS and theorem()==r["theorem"]
    suites = fixtures()
    short_roots.check(suites)
    assert suites.keys()==r["suites"].keys()
    blocks = {k:block(r["suites"][k],v) for k,v in suites.items()}
    counts = sum(b["work"] for b in blocks.values())
    assert counts==20695976 and all(sum(b["stats"][s] for b in blocks.values()) for s in FIELDS[:5])
    f = all(b["list_pct"]>=25 and b["avoid_pct"]>=10 for b in blocks.values())
    x = f and all(b["saved_pct"]>=(0 if k=="late" else 1) for k,b in blocks.items())
    marks = load(DATA/"marks.json")
    complete = not load(DATA/"calls.json")["errors"]
    assert set(marks)=={"LF","Lplus","SF","Splus"}
    delta = {}
    if complete:
        assert all(len(bits)==2 and set(bits)<={0,1} for bits in marks.values())
        delta = {a:sum(marks[a+"plus"])-sum(marks[a+"F"]) for a in "SL"}
    keep = complete and min(delta.values())>=0 and sum(delta.values())>=2
    return dict(observed=digest(RAW),counts=counts,blocks=blocks,fund_F=f,fund_X=x,
                complete=complete,delta=delta,keep_question=keep)


def collect():
    t0 = time.monotonic()
    assert not RAW.exists() and not RESULT.exists() and sys.byteorder=="little"
    suites = fixtures()
    short_roots.check(suites)
    rec = dict(inputs=pins(),fields=FIELDS,theorem=theorem())
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        dst = Path(tmp)
        rec["sources"] = compile_probe(dst)
        with ThreadPoolExecutor(3) as pool:
            rec["suites"] = dict(zip(suites,pool.map(lambda k:observe(dst,k,suites[k]),suites),strict=True))
    rec["seconds"] = round(time.monotonic()-t0,3)
    save(RAW,rec)
    print(rec["theorem"],rec["seconds"],"s")


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["collect"],["result"]):
        raise SystemExit("use bargain.py [collect|result] with assertions")
    if sys.argv[1:]==["collect"]:
        collect()
    else:
        t = time.monotonic()
        s = score(load(RAW))
        if sys.argv[1:]:
            save(RESULT,s)
        assert s==load(RESULT)
        print(s,digest(RESULT),round(time.monotonic()-t,3),"s")
