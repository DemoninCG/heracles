#!/usr/bin/env python3
"""D35. Separate probe-time null barriers from the D12 whole-path exclusion."""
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
from owner import PILOT, fixtures
from refusals import GOLDEN, HERE, OUT, ROOT, digest, edit, instrument, load, save, verify

LOCK = PILOT/"bridge.md"
FOOTER = PILOT/"bridge-footer.md"
DIFF = PILOT/"pre-footer.diff"
DATA = PILOT/"bridge"
BASE = OUT/"d03-ref"
SETS = ("ordinary","late","transfer")
PLANS = ("Z","T","B","W1","W23","W4")
DETAIL = "src dst source target raw saved span draw own hit bits single reason test stored_depth"
COLUMNS = ("start end stop kind ply depth flag key score alpha beta "+DETAIL).split()


def extend(eng):
    shutil.copyfile(HERE/"bridge.h",eng/"bridge.h")
    proof = eng/"proofcheck.h"
    s = edit(proof.read_text(),"static int audit_probe(","static int last_reason;\nstatic int audit_probe(")
    proof.write_text(edit(s,"    stats[reason]++;","    last_reason = reason;\n    stats[reason]++;"))
    path = eng/"refusals.h"
    s = edit(path.read_text(),"    uint64_t path[MAX_PLY];","    unsigned raw,low;\n    uint64_t path[MAX_PLY];")
    s = edit(s,"} Writer;","""} Writer;
typedef struct {
    int from,to,source,target,raw,saved,span,draw,own,hit,bits,single,reason,test,depth;
} Detail;""")
    s = edit(s,"} Refusal;","    Detail detail;\n} Refusal;")
    s = edit(s,"    w->epoch = epoch;","    w->raw = tt_proof[ply];\n    w->low = b->hash;\n    w->epoch = epoch;")
    s = edit(s,"static void refused(",'#include "bridge.h"\nstatic void refused(')
    s = edit(s,"if (pv || !ply || e->depth < depth)","if (depth && (pv || !ply || e->depth < depth))")
    s = edit(s,",s,alpha,beta};",",s,alpha,beta,classify(b,e)};")
    s = edit(s,'    fprintf(stderr,"E %u',"""    detail_line(r->at,&r->detail);
    fprintf(stderr,"%c %u""")
    path.write_text(edit(s,"            r->at,now,","            r->depth?'E':'Q',r->at,now,"))
    path = eng/"search.c"
    sig = "static Score qsearch(Board *b, Score alpha, Score beta, int ply, int q_in_chk)"
    inner = sig.replace("qsearch(","q_seen(Refusal *event, ")
    s = edit(path.read_text(),sig+"\n{",f"""{inner};
{sig}
{{
    Refusal event = {{0}};
    Score result = q_seen(&event,b,alpha,beta,ply,q_in_chk);
    refused_end(&event,g_ctx.nodes,g_ctx.stopped);
    return result;
}}
{inner}
{{""")
    mark = "    }\n#ifdef TT_PROJECT\n    else if (tte &&"
    path.write_text(edit(s,mark,"""    }
    else if (tte) refused(event,b,tte,g_ctx.nodes,ply,0,0,alpha,beta);
#ifdef TT_PROJECT
    else if (tte &&"""))


def pins():
    assert digest(LOCK)=="06d5732a4fef852b4ef5942aec82a29c28740d6ca8b432418b0d48ebe41ab768"
    assert digest(FOOTER)=="f3ec3ce8c04c98e2086f8fc82809857e14f8badad121c902c9ccf9ebcf3b0ba6"
    return {p.name:digest(p) for p in (LOCK,Path(__file__),HERE/"bridge.h",HERE/"refusals.h",
            HERE/"refusals.py",HERE/"owner.py",HERE/"census.py",HERE.parent/"trials/proofcheck.h",
            HERE.parent/"trials/probe.c",GOLDEN/"SprintAD.json",GOLDEN/"late.json",
            PILOT/"package-transfer.json",PILOT/"refusals.json",PILOT/"joint/result.json")}


def observe(exe,name,meta):
    start = time.monotonic()
    data = fixtures()[name]
    p = subprocess.run([exe,str(data["nodes"])],input=("\n".join(data["lines"])+"\n").encode(),
                       capture_output=True)
    if p.returncode:
        raise RuntimeError(p.stderr[-900:])
    seconds = time.monotonic()-start
    lines = p.stdout.decode().splitlines()
    assert lines==data["host"]
    path = DATA/(name+".gz")
    with path.open("xb") as f:
        f.write(gzip.compress(p.stderr,compresslevel=5,mtime=0))
    record = dict(inputs=pins(),binary=digest(exe),sources=meta,lines=lines,seconds=round(seconds,3),
                  events=digest(path),columns=COLUMNS)
    if name=="transfer":
        record["seal"] = digest(DATA/"seal.json")
    save(DATA/(name+".json"),record)


def collect(names):
    if names==SETS[:2]:
        DATA.mkdir(exist_ok=False)
    else:
        audit()
        assert names==SETS[2:] and not (DATA/"transfer.gz").exists()
    pins()
    subprocess.run(["sha256sum","-c","--quiet","heracles/trials/golden/sources.sha256"],cwd=ROOT,check=True)
    verify(BASE.name,"SprintAD")
    with tempfile.TemporaryDirectory(dir=OUT) as root:
        tmp = Path(root)
        instrument(BASE,tmp,extend)
        files = [tmp/"probe.c",*(tmp/"engine"/k for k in ("search.c","tt.c","refusals.h","proofcheck.h"))]
        meta = {p.name:digest(p) for p in files}
        if names==SETS[2:]:
            assert meta==load(DATA/"ordinary.json")["sources"]
        with ThreadPoolExecutor(len(names)) as pool:
            list(pool.map(lambda n:observe(tmp/"observe",n,meta),names))


def parse(name):
    rec = load(DATA/(name+".json"))
    expected = pins()
    if rec["inputs"]["bridge.py"]!=expected["bridge.py"]:
        assert name in SETS[:2]
        with tempfile.TemporaryDirectory() as temp:
            src = Path(temp)/"bridge.py"
            shutil.copyfile(__file__,src)
            subprocess.run(["git","apply","-p0","--unidiff-zero",DIFF],cwd=temp,check=True)
            expected["bridge.py"] = digest(src)
            assert expected["bridge.py"] in FOOTER.read_text()
    assert rec["inputs"]==expected and rec["lines"]==fixtures()[name]["host"]
    assert rec["columns"]==COLUMNS and rec["sources"]==load(DATA/"ordinary.json")["sources"]
    if name=="transfer":
        assert rec["seal"]==digest(DATA/"seal.json")
    log = DATA/(name+".gz")
    assert digest(log)==rec["events"]
    previous = hashlib.sha256()
    details = entries = None
    rows = []
    trailer = []
    with gzip.open(log,"rb") as f:
        for line in f:
            if line.startswith(b"V "):
                assert details is None
                details = line.split()[1:]
                continue
            if not line.startswith(b"Q "):
                previous.update(line)
            if line[:2] in (b"E ",b"Q "):
                e = line.split()[1:]
                assert e[0]==details[0] and (line[0]==69)==(e[5]!=b"0")
                e[7] = str(int(e[7],16)).encode()
                if entries is None:
                    entries = []
                entries.append(b" ".join(e+details[1:]))
                details = None
            elif line.startswith(b"R "):
                assert int(line.split()[1])==len(rows)+1 and details is None
                a = np.fromstring(b" ".join(entries or []),sep=" ",dtype=np.int64).reshape(-1,len(COLUMNS))
                assert len(a)==len(entries or [])
                rows.append(a[a[:,0].argsort()])
                entries = None
            else:
                trailer.append(line)
    assert len(trailer)==8 and trailer[0].startswith(b"depth:") and trailer[4].startswith(b"draw:")
    for i,tag in enumerate((b"0:",b"1-3:",b"4+:"),1):
        prefix,*cells = trailer[i].split()
        assert prefix==tag
        for section in (cells,trailer[4+i].split()):
            assert len(section)==8 and all(c.isdigit() for c in section)
    assert not entries and details is None and len(rows)==len(rec["lines"])
    if name!="transfer":
        assert previous.hexdigest()==load(PILOT/"refusals.json")[name]["raw_sha256"]
    return rows,previous.hexdigest()


def groups(x,n):
    def fields(names):
        return [x[k] for k in names.split()]
    a,b,stop,p,d,flag,score,alpha,beta = fields("start end stop ply depth flag score alpha beta")
    assert np.all((a>0)&(a<=b)&(b<=n)&((stop==0)|((stop==1)&(b==n))))
    assert np.all(np.diff(a)>0) and np.all((p>0)|(d==0))
    assert np.all((d==0)|((beta==alpha+1)&(x["stored_depth"]>=d)))
    assert np.all((flag==1)|((flag==2)&(score>=beta))|((flag==3)&(score<=alpha)))
    f,t,c,h,m,s,w,draw,own,hit,bits,single,r,test,_ = fields(DETAIL)
    v = (f|t)!=0
    assert np.all((f==0)|(s==0xf200+c)) and np.all((c<100)&(h<100))
    assert np.array_equal(v,r==1)
    span = np.where(m==0,0,np.maximum(1,m>>12))
    idx = x["key"]&15
    self_bit = 1<<np.where(idx>=12,idx-12,idx)
    collision = np.where((m>>12)==1,single!=0,(bits&m)!=0)
    allow = (v & (m<0xf000) & (span+c<100) & (span+h<100) &
             ((f==0)|(span<4)|((self_bit&m)==0)) & ((t!=0)|~collision))
    expected = allow*np.where(span==0,3,np.where(span<4,2,1))
    assert np.array_equal(test,expected)
    assert np.all(~allow|((draw==0)&(w<=span)&(own==0)&(hit==0)))
    pending = ~v&(draw!=0)
    clock = ~v&~pending&(w+h>=100)
    overlap = ~v&~pending&~clock&(hit!=0)
    wide = ~v&~pending&~clock&~overlap
    assert np.all(~wide|((r>=5)&(w>=1)))
    assert np.all((r!=4)|overlap) and np.all((r!=3)|clock) and np.all((r!=2)|pending)
    assert np.all(v.astype(int)+pending+clock+overlap+wide==1)
    kind = x["kind"]
    result = dict(all=np.ones(len(a),bool),ab=d>0,q=d==0,older=kind==1,current=kind!=1,
                  virtual=v,into=(f==0)&(t==1),out=(f==1)&(t==0),both=(f&t)!=0,
                  pending=pending,clock=clock,overlap=overlap,W=wide,
                  W1=wide&(w==1),W23=wide&(w>=2)&(w<=3),W4=wide&(w>=4),
                  Z=test==3,T=test>=2,B=allow,other=~(allow|wide),combined=allow|wide)
    for k in ("virtual","W","B","other"):
        for suite in ("ab","q","older","current"):
            result[k+"_"+suite] = result[k]&result[suite]
    for j in range(1,7):
        result["kind"+str(j)] = kind==j
        result["ab_kind"+str(j)] = (kind==j)&(d>0)
    result["ab_reset_virtual"] = (kind==3)&v&(d>0)
    return result


def study(name):
    data,prior = parse(name)
    counts = [int(s.split()[-1]) for s in fixtures()[name]["host"]]
    old = load(PILOT/"refusals.json").get(name)
    examples,rows = {},[]
    for i,(arr,n) in enumerate(zip(data,counts,strict=True)):
        x = dict(zip(COLUMNS,arr.T,strict=True))
        row = {}
        for k,g in groups(x,n).items():
            a,b = x["start"][g],x["end"][g]
            # Prefix maximum prices each count at most once, including
            # when a larger selected interval contains smaller ones.
            prev = np.maximum.accumulate(np.r_[0,b])[:-1]
            covered = int(np.maximum(0,b-np.maximum(a,prev)).sum())
            assert 0<=covered<=n
            row[k] = [len(a),covered,int((a==b).sum()),int(x["stop"][g].sum())]
            if len(a):
                j = int((b-a).argmax())
                if k not in examples or b[j]-a[j]>examples[k]["work"]:
                    examples[k] = dict(root=i,work=int(b[j]-a[j]),event=arr[g][j].tolist())
        if old:
            assert [n,*row["ab"][:2]]==old["per_root"][i][:3]
        rows.append(row)
    totals = {}
    n = sum(counts)
    ticks = load(PILOT/"joint/result.json")["suites"][name]["J"]["ticks"]
    for k in rows[0]:
        events,covered,zero,stops = map(sum,zip(*(r[k] for r in rows)))
        totals[k] = dict(events=events,covered=covered,zero=zero,stops=stops,pct=100*covered/n,
                         gross_clocks_per_remaining=123728*ticks/n*covered/(n-covered))
    if old:
        for j,k in enumerate(old_labels(),1):
            assert totals["ab_kind"+str(j)]["covered"]==old["totals"]["all"][k+"_covered"]
    return dict(record=digest(DATA/(name+".json")),ab_digest=prior,work=n,totals=totals,
                examples=examples,fields=["events","covered","zero","stops"],counts=counts,rows=rows)


def old_labels():
    return load(PILOT/"refusals.json")["kinds"]


def plan():
    ordinary = study("ordinary")
    late = study("late")
    winners = {k:max(PLANS,key=lambda x:ordinary["totals"][x][k]) for k in ("events","covered")}
    return dict(ordinary=ordinary,late=late,choices=winners,reader=digest(Path(__file__)),
                recovery=digest(FOOTER),diff=digest(DIFF))


def audit():
    p = plan()
    assert p==load(DATA/"seal.json")
    return p


def result():
    d = audit()
    second = study("transfer")
    assert sum(r["work"] for r in (d["ordinary"],d["late"],second))==20695976
    v = second["totals"]
    a,b = (d["choices"][k] for k in ("events","covered"))
    late = d["late"]["totals"]
    delta = v[b]["covered"]-v[a]["covered"]
    keep = 400*delta>=second["work"] and late[b]["covered"]>=late[a]["covered"]
    ordinary = [d["ordinary"]["totals"],v]
    bridge = min(r["B"]["pct"] for r in ordinary)>=1 and late["B"]["pct"]>=.5
    full = min(r["B"]["pct"]-r["T"]["pct"] for r in ordinary)>=.1
    w = min(r["W"]["pct"] for r in ordinary)
    wide = w>=2 or (late["W"]["pct"]>=5 and w>=.75)
    return dict(seal=digest(DATA/"seal.json"),choices=d["choices"],transfer=second,
                lead=100*delta/second["work"],keep_union=keep,bridge=bridge,prefer="B" if full else "T",wide=wide)


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["design"],["resume"],["transfer"]):
        raise SystemExit("use bridge.py [design|resume|transfer] with assertions")
    if sys.argv[1:] in (["design"],["resume"]):
        if sys.argv[1]=="design":
            collect(SETS[:2])
        else:
            assert all(digest(DATA/(k+".json")) in FOOTER.read_text() for k in SETS[:2])
        assert not any((DATA/f).exists() for f in ("seal.json","transfer.gz","transfer.json"))
        p = plan()
        save(DATA/"seal.json",p)
        print(p["choices"])
    else:
        if len(sys.argv)>1:
            collect(SETS[2:])
        r = result()
        if len(sys.argv)>1:
            save(DATA/"result.json",r)
        else:
            assert r==load(DATA/"result.json")
        print({k:v for k,v in r.items() if k!="transfer"})
        p = {"transfer":r["transfer"]}
    for s in SETS:
        if s in p:
            print(s,p[s]["work"],{k:round(p[s]["totals"][k]["pct"],5) for k in
                  ("all","virtual","pending","clock","overlap","W",*PLANS)})
