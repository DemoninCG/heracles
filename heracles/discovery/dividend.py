#!/usr/bin/env python3
"""D59. Hold the two played plies fixed and change only what the next turn inherits."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time

import spill
from cash_data import uci
from spill import (BLOCKS, CC, HERE, HOME, PILOT, SOURCE, checked, digest, inherit, load, save)

LOCK = PILOT/"dividend.md"
DATA = PILOT/"dividend"
RECORD = DATA/"capture.json"
OUT = DATA/"lines.gz"
LAB = HERE/"dividend.c"
ENTRY = struct.Struct("<IHhbBH")
TAGS = "0123+"


def pins():
    assert digest(LOCK)=="501248b1beb192726635991b8854d369f53bf898b4336462417f1cfe6a600eee"
    prior = spill.DATA/"result.json"
    assert digest(prior)=="28f26ce086e1dec5f21912202573eac1d0e1eac42d70fad402bcc38e221b0beb"
    assert digest(spill.SEAL)==load(prior)["seal"] and not load(prior)["fund"]
    files = [LOCK,prior,spill.SEAL,Path(__file__),LAB,HERE/"inherit.py",HERE/"cash_data.py"]
    inputs = spill.pins()
    for k,p in zip(BLOCKS,(spill.SEAL,prior),strict=True):
        f = spill.DATA/(k+".json")
        assert digest(f)==load(p)[k]["capture"] and load(f)["inputs"]==inputs
        files.append(f)
    return inputs|{str(f.relative_to(HOME)):digest(f) for f in files}


def hard(step):
    return step[1]==step[2][-1]>1


def budget(step):
    n = step[2][-1]
    return n if hard(step) else (n//64+1)*64


def tasks():
    out = []
    for k,counts in zip(BLOCKS,((158,154),(203,201)),strict=True):
        history = load(spill.DATA/(k+".json"))["records"]
        stops = pairs = 0
        for job,r in zip(spill.jobs(k),history,strict=True):
            i,c,cmd,steps = job
            assert (r["index"],r["black"],r["commands"])==(i,c,sha256(cmd).hexdigest())
            program = cmd.decode().splitlines()
            moves = [s[1:] for s in program if s.startswith("+")]
            lines = r["lines"][::2]
            assert len(lines)==len(steps)
            j = limit = 0
            for pos,s in enumerate(program):
                if not s.startswith("?"):
                    continue
                step = steps[j]
                ply,cap,ref,legal,_ = step
                assert moves[ply-1]==ref[0] and list(inherit.answer(lines[j],legal,cap))==ref
                n,d = ref[-1],ref[-2]
                # Round the depth guard to the first real poll after the finish.
                if cap!=n:
                    assert s==f"? {n+64} {d} {n}"
                    program[pos] = f"? {budget(step)} {d} {n}"
                limit+=cap
                stops+=hard(step)
                if hard(step) and j+1<len(steps):
                    b = budget(steps[j+1])
                    assert n%64==0 and steps[j+1][0]==ply+2
                    program[pos] = f"* {n} {d} {b} {moves[ply-1]} {moves[ply]}"
                    limit+=2*n+5*b
                    pairs+=1
                j+=1
            assert j==len(steps)
            command = ("\n".join([f"!{limit}",*program])+"\n").encode()
            out.append((i,c,command,limit,steps,lines))
        assert (stops,pairs)==counts
    assert len(out)==64 and sum(t[3] for t in out)==660396898<662000000
    return out


def survey(stream,legal,age):
    seen = set()
    weight = different = 0
    for j in range(len(legal)+1):
        tag,m,lo,hi,a,x,b,y = next(stream).split()
        assert tag=="P" and (m=="-" if not j else m in legal) and m not in seen
        seen.add(m)
        key = (int(lo,16)&0xffff0000)|int(hi,16)
        def probe(which,data):
            entries = list(ENTRY.iter_unpack(bytes.fromhex(data)))
            assert len(entries)==2
            hit = -1
            for i,e in enumerate(entries):
                if not e[4]:
                    assert not any(e)
                    continue
                assert e[4]&3 and 0<e[4]>>2<=age and 0<=e[3]<=64
                assert not i or (entries[0][4] and e[0]!=entries[0][0])
                if e[0]==key:
                    hit = i
            assert hit==int(which)
            return entries[hit] if hit>=0 else None
        e,f = probe(a,x),probe(b,y)
        if e!=f:
            different+=1
            weight+=(1+max(t[3] if t else -1 for t in (e,f)))**2
    return dict(weight=weight,different=different,probes=2*len(seen))


def parse(task,raw):
    idx,black,_,limit,steps,lines = task
    stream = iter(raw.decode().splitlines())
    bill = Counter()
    rows = []
    def read(tag,moves,cap):
        prefix,line = next(stream).split(" ",1)
        assert prefix==tag
        ans = inherit.answer(line,moves,cap)
        bill[tag]+=ans[-1]
        return line,ans
    for j,step in enumerate(steps):
        ply,cap,ref,moves,_ = step
        paired = hard(step) and j+1<len(steps)
        if paired:
            early,e = read("E",moves,cap)
        chrono,ans = read("C",moves,cap)
        assert chrono==lines[j] and list(ans)==ref
        if not hard(step):
            continue
        d,score,last,move = chrono.split()[-5].split(":")
        finish = (uci(int(move,16)),int(score),int(d),int(last))
        w = cap-finish[-1]
        changed = finish[0]!=ans[0]
        assert 0<w<cap and (ans[1]>=finish[1] if changed else ans[1]==finish[1])
        row = dict(idx=idx,black=black,ply=ply,tail=w,salvage=changed,paired=paired)
        rows.append(row)
        if not paired:
            continue
        assert e==finish and early.split()[:-4]==chrono.split()[:-4]
        tag,*values = next(stream).split()
        age,tt,cm,h,c = map(int,values)
        assert tag=="#" and age==j+1 and 0<=tt<=65536 and {cm,h,c}<={0,1}
        target = steps[j+1]
        b,k = budget(target),64*(w//64)
        features = survey(stream,target[3],age)
        assert tt or not features["different"]
        runs = []
        for name in TAGS:
            ceiling = b+(k if name=="+" else 0)
            line,result = read(name,target[3],ceiling)
            ends = [int(t.split(":")[2]) for t in line.split()[:-4]]
            if len(target[3])==1:
                assert not ends and result[-1]==1
            else:
                assert (not ends or ends[-1]<ceiling)
                assert result[-1]==ceiling or abs(result[1])>28872 or result[2]==63
            runs.append((line,result,ends))
        if not tt:
            assert runs[0]==runs[1] and runs[2]==runs[3]
        if not (cm or h or c):
            assert runs[0]==runs[2] and runs[1]==runs[3]
        if not k or runs[0][1][-1]<b:
            assert runs[0]==runs[4]
        assert runs[0][0].split()[:-4]==[s for s in runs[4][0].split()[:-4]
                                         if int(s.split(":")[2])<b]
        actual = lines[j+1]
        if hard(target) or target[2][-1]==1:
            assert runs[3][0]==actual
        else:
            tokens = [s for s in runs[3][0].split()[:-4]
                      if int(s.split(":")[2])<=target[2][-1]]
            assert tokens==actual.split()[:-4] and int(tokens[-1].split(":")[2])==target[2][-1]
        row.update(B=b,K=k,state=[tt,cm,h,c],**features,
                   answers=[list(r[1]) for r in runs],ends=[r[2] for r in runs])
    tag,*values = next(stream).split()
    total,*audits = map(int,values)
    assert tag=="TOTAL" and next(stream,None) is None and total==sum(bill.values())<=limit
    assert len(audits)==6 and all(0<=a<=n for n,a in zip(audits[::2],audits[1::2]))
    assert 0<sum(audits[::2])<=total
    return rows,dict(bill),audits


def run(exe,task):
    i,c,cmd,limit,_,_ = task
    p = subprocess.run([exe],input=cmd,capture_output=True)
    r = dict(idx=i,black=c,commands=sha256(cmd).hexdigest(),limit=limit,
             code=p.returncode,error=p.stderr.decode(),size=len(p.stdout),sha=sha256(p.stdout).hexdigest())
    return r,p.stdout


def verify(task,r,raw):
    i,c,cmd,limit,_,_ = task
    assert (r["idx"],r["black"],r["limit"],r["commands"])==(i,c,limit,sha256(cmd).hexdigest())
    assert r["size"]==len(raw) and r["sha"]==sha256(raw).hexdigest()
    assert r["code"]==0 and not r["error"],r["error"][-800:]
    return parse(task,raw)


def collect():
    t = time.monotonic()
    assert sys.byteorder=="little"
    rec = dict(inputs=pins(),source=SOURCE,cc=CC,records=[])
    jobs = tasks()
    path,arm = checked("P")
    assert digest(path/"manifest.json")==SOURCE and arm["uci"]==load(spill.P/"P.json")["uci"]
    assert all(digest(path/k)==h for k,h in load(path/"manifest.json")["source"].items())
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp,ThreadPoolExecutor(4) as pool:
        exe = Path(tmp)/"dividend"
        subprocess.run([*CC,"-I",path/"heracles/engine","-I",HOME/"trials",LAB,"-o",exe],check=True)
        rec["binary"] = digest(exe)
        DATA.mkdir(exist_ok=False)
        try:
            with OUT.open("xb") as f,gzip.GzipFile(fileobj=f,mode="wb",mtime=0) as stream:
                for i in range(0,len(jobs),4):
                    group = jobs[i:i+4]
                    records = list(pool.map(lambda j:run(exe,j),group))
                    for r,raw in records:
                        rec["records"].append(r)
                        stream.write(raw)
                    for job,(r,raw) in zip(group,records,strict=True):
                        verify(job,r,raw)
        except Exception:
            rec.update(lines=digest(OUT),seconds=round(time.monotonic()-t,3))
            save(DATA/"failure.json",rec)
            raise
    rec.update(lines=digest(OUT),seconds=round(time.monotonic()-t,3))
    save(RECORD,rec)
    print(len(jobs),rec["binary"],rec["seconds"],"s",digest(RECORD),rec["lines"])


def read():
    r = load(RECORD)
    assert r["inputs"]==pins() and r["lines"]==digest(OUT) and r["cc"]==CC
    assert r["source"]==SOURCE and len(bytes.fromhex(r["binary"]))==32
    with gzip.open(OUT,"rb") as stream:
        for job,rec in zip(tasks(),r["records"],strict=True):
            yield verify(job,rec,stream.read(rec["size"]))
        assert not stream.read()


if __name__=="__main__":
    if not __debug__ or sys.argv[1:]!=["collect"]:
        raise SystemExit("dividend.py collect with assertions")
    collect()
