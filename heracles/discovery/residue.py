#!/usr/bin/env python3
"""D61. Play the real source moves, cross the order tables at an external budget."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import dividend as d
from dividend import CC, HERE, HOME, PILOT, SOURCE, checked, digest, load, save

LOCK = PILOT/"residue.md"
DATA = PILOT/"residue"
RECORD = DATA/"capture.json"
OUT = DATA/"lines.gz"
MIX = HERE/"residue.h"
PRIOR = d.DATA/"result.json"
CAP = 102400
FOUR = (8,0,9,7)  # D59 order EE FE EF FF
TAGS = "0123456789"


def pins():
    assert digest(LOCK)=="e82b58aa858c2553065479b03301e91121b928f1e0df0c7b067a4e9249f3e174"
    assert digest(PRIOR)=="79b9f5d4f6dad6b95eab6b1a2e41752013d41981d5c0f03aac6d65baa23ce134"
    last = PILOT/"forecast/result.json"
    assert digest(last)=="cf98b43041ff89d4d7884acc5560f6a6cf443b8fa2d6debf4ad53a9c91f6112c"
    assert not load(last)["fund"]
    old = load(PRIOR)
    assert digest(d.RECORD)==old["capture"] and digest(d.OUT)==old["lines"]
    assert digest(HERE/"dividend_score.py")==old["scorer"]
    inherited = d.pins()
    assert load(d.RECORD)["inputs"]==inherited
    files = [LOCK,last,PRIOR,d.RECORD,d.OUT,MIX,Path(__file__),HERE/"dividend_score.py"]
    return inherited|{str(p.relative_to(HOME)):digest(p) for p in files}


def driver():
    """Replace only the D59 successor loop; keep its control and restore paths."""
    source = d.LAB.read_text()
    start = source.index("    unsigned credit=")
    end = source.index("    resume_at(b,3);",start)
    source = source[:start]+"    compare_histories(b,next,move,reply);\n"+source[end:]
    mark = "static void paired("
    return d.spill.edit(source,mark,'#include "residue.h"\n\n'+mark)


def tasks():
    jobs = []
    with gzip.open(d.OUT,"rb") as stream:
        for task,rec in zip(d.tasks(),load(d.RECORD)["records"],strict=True):
            i,c,cmd,_,steps,_ = task
            raw = stream.read(rec["size"])
            rows,_,_ = d.verify(task,rec,raw)
            cases = {r["ply"]:r for r in rows if r["paired"]}
            commands = cmd.decode().splitlines()
            limit = 0
            for j,s in enumerate(commands):
                if s.startswith("?"):
                    limit+=int(s.split()[1])
                elif s.startswith("*"):
                    mark,n,depth,_,move,reply = s.split()
                    commands[j] = f"{mark} {n} {depth} {CAP} {move} {reply}"
                    limit+=2*int(n)+len(TAGS)*CAP
            commands[0] = "!"+str(limit)
            new = ("\n".join(commands)+"\n").encode()
            jobs.append((i,c,new,limit,steps,(cases,raw.decode().splitlines())))
        assert not stream.read()
    assert sum(t[3] for t in jobs)==768820176<769000000
    assert sum(len(t[-1][0]) for t in jobs)==355
    return jobs


def overlap(current,previous,old_cap):
    """A shorter run can salvage a different move. Only compare completed prefixes."""
    common = min(CAP,old_cap)
    def prefix(line):
        return [s for s in line.split()[:-4] if int(s.split(":")[2])<common]
    assert prefix(current)==prefix(previous)
    if CAP==old_cap or min(int(line.split()[-1]) for line in (current,previous))<common:
        assert current==previous


def verify(job,rec,raw):
    i,c,cmd,limit,steps,(cases,baseline) = job
    assert (i,c,limit,sha256(cmd).hexdigest())==(rec["idx"],rec["black"],rec["limit"],rec["commands"])
    assert rec["size"]==len(raw) and rec["sha"]==sha256(raw).hexdigest()
    assert not rec["code"] and not rec["error"],rec["error"][-800:]
    old = iter(baseline)
    new = iter(raw.decode().splitlines())
    bill = Counter()
    rows = []

    def shared(tag):
        line = next(new)
        assert line.startswith(tag+" ") and line==next(old)
        if tag in ("C","E"):
            bill[tag]+=int(line.split()[-1])

    for j,(ply,*_) in enumerate(steps):
        if ply not in cases:
            shared("C")
            continue
        r = cases[ply]
        for tag in ("E","C","#"):
            shared(tag)
        tag,q,a = next(new).split()
        tt,k,quiet,cap = r["state"]
        assert tag=="H" and 0<=int(a)<=int(q)<=8192 and bool(int(q))==bool(quiet)
        legal = steps[j+1][3]
        for _ in range(len(legal)+1):
            shared("P")
        active = bool(int(a)) | (cap<<1) | (k<<2) | (bool(tt)<<3)
        same = {}
        lines,answers,ends = [],[],[]
        for z,name in enumerate(TAGS):
            tag,line = next(new).split(" ",1)
            assert tag==name
            mask = (z|8 if z<8 else (7 if z==9 else 0)) & active
            assert line==same.setdefault(mask,line)
            ans = d.inherit.answer(line,legal,CAP)
            finish = [int(s.split(":")[2]) for s in line.split()[:-4]]
            assert not finish or finish[-1]<CAP
            assert ans[-1] in (1,CAP) or abs(ans[1])>28872 or ans[2]==63
            bill[name]+=ans[-1]
            lines.append(line)
            answers.append(list(ans))
            ends.append(finish)
        for name,z in zip(d.TAGS,(*FOUR,8),strict=True):
            tag,line = next(old).split(" ",1)
            assert tag==name
            overlap(lines[z],line,r["B"]+(r["K"] if name=="+" else 0))
        rows.append(dict(idx=i,black=c,ply=ply,salvage=r["salvage"],tail=r["tail"],weight=r["weight"],
                         B=r["B"],quiet=int(q),decayed=int(a),answers=answers,ends=ends,
                         old_ends=r["ends"][:4],old_answers=r["answers"][:4]))
    assert next(old).startswith("TOTAL ") and next(old,None) is None
    tag,n,*stats = next(new).split()
    audits = list(map(int,stats))
    assert tag=="TOTAL" and next(new,None) is None and int(n)==sum(bill.values())<=limit
    assert len(audits)==6 and all(0<=ok<=n for n,ok in zip(audits[::2],audits[1::2]))
    assert 0<sum(audits[::2])<=sum(bill.values()) and len(rows)==len(cases)
    return rows,dict(bill),audits


def collect():
    start = time.monotonic()
    rec = dict(inputs=pins(),source=SOURCE,cc=CC,driver=sha256(driver().encode()).hexdigest(),records=[])
    jobs = tasks()
    path,arm = checked("P")
    assert digest(path/"manifest.json")==SOURCE and arm["uci"]==load(d.spill.P/"P.json")["uci"]
    assert all(digest(path/k)==v for k,v in load(path/"manifest.json")["source"].items())
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp,ThreadPoolExecutor(4) as pool:
        exe = Path(tmp)/"residue"
        exe.with_suffix(".c").write_text(driver())
        subprocess.run([*CC,"-I",path/"heracles/engine","-I",HOME/"trials","-I",HERE,
                        "residue.c","-o",exe],cwd=tmp,check=True)
        rec["binary"] = digest(exe)
        DATA.mkdir(exist_ok=False)
        try:
            with OUT.open("xb") as out,gzip.GzipFile(fileobj=out,mode="wb",mtime=0) as stream:
                for j in range(0,len(jobs),4):
                    group = jobs[j:j+4]
                    batch = list(pool.map(lambda t:d.run(exe,t),group))
                    for r,raw in batch:
                        stream.write(raw)
                        rec["records"].append(r)
                    for job,(r,raw) in zip(group,batch,strict=True):
                        verify(job,r,raw)
        except Exception:
            rec.update(lines=digest(OUT),seconds=round(time.monotonic()-start,3))
            save(DATA/"failure.json",rec)
            raise
    rec.update(lines=digest(OUT),seconds=round(time.monotonic()-start,3))
    save(RECORD,rec)
    print(rec["binary"],rec["seconds"],"s",digest(RECORD),rec["lines"])


def read():
    r = load(RECORD)
    assert r["inputs"]==pins() and r["lines"]==digest(OUT) and r["cc"]==CC
    assert r["source"]==SOURCE and r["driver"]==sha256(driver().encode()).hexdigest()
    assert len(bytes.fromhex(r["binary"]))==32
    with gzip.open(OUT,"rb") as stream:
        for job,rec in zip(tasks(),r["records"],strict=True):
            yield verify(job,rec,stream.read(rec["size"]))
        assert not stream.read()


if __name__=="__main__":
    if not __debug__ or sys.argv[1:]!=["collect"]:
        raise SystemExit("residue.py collect with assertions")
    collect()
