"""Portable R13–14 reader. No engine, build, experiment or timing code is run."""
from base64 import b64decode
from collections import Counter
from pathlib import Path
import gzip
import hashlib
import json
import math
import statistics
import sys

import chess
from scipy.stats import t

HERE=Path(__file__).resolve().parent
OUT=HERE/"evidence"
PRIOR=HERE.parent/"reply"
sys.path.insert(0,str(PRIOR))
from verify import apply_exact

KEYS=["X","shadow","always","bounded-always","joint","bounded-joint","reduce","scale"]
MATCH={"shadow":"X","bounded-always":"always","bounded-joint":"joint"}
CAPS=[16384,16384,98304]
assert __debug__


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(p):
    return sha(p.read_bytes())


def get(name):
    p=OUT/name
    return json.loads(gzip.decompress(p.read_bytes()) if p.suffix==".gz" else p.read_bytes())


def inventory():
    files=set()
    for line in (HERE/"SHA256SUMS").read_text().splitlines():
        h,f=line.split("  ",1)
        assert f not in files and digest(HERE/f)==h,f
        files.add(f)
    assert digest(PRIOR/"SHA256SUMS")=="7a9a5254bd967a536b4f35829f4be77cdcccaed46695db12ce099411ac97da93"
    for line in (PRIOR/"SHA256SUMS").read_text().splitlines():
        h,f=line.split("  ",1)
        if (PRIOR/f).exists():
            assert digest(PRIOR/f)==h,f
    for f,h in get("cost.json")["inputs"].items():
        assert digest((HERE if f.endswith(".py") else OUT)/f)==h
    assert get("occupancy.json")["script"]==digest(HERE/"occupancy.py")
    print(len(files),"hashes")


def thermal():
    scopes=set()
    values=[]
    stops=0
    for p in OUT.glob("thermal-*.tsv"):
        scopes.add("heracles-recursive-job-"+p.stem.split("-")[1]+".scope")
        running=False
        low=0
        for line in p.read_text().splitlines():
            stamp,s,status=line.split()
            if s=="None":
                assert status=="missing"
                low=0
                running=False
                continue
            v=int(s)
            values.append(v)
            if v>=82000:
                assert status=="cooling"
                stops+=running
                running=False
            low=low+1 if v<=78000 else 0
            running=running or low>=3
            assert status==("running" if running else "cooling")
    print(len(values),"samples;",stops,"hot pauses;",sum(v>=82000 for v in values),"hot readings;",
          round(statistics.mean(values)/1000,2),max(values)/1000,"C")
    return scopes


def prefixes():
    d=get("prefixes.json")
    assert d["caps"]==CAPS and d["scale"]==.95
    assert d["rom"]=="dd908e2b65772a6b1f0c859c24e9a0d3dcde17b1c6a24f4abd8955846d7895e7"
    prior="../../reply/evidence/turns.json.gz"
    assert d["source"]==digest(OUT/prior)
    ids=[r[:3] for r in get(prior)["rows"] if not r[0]%16]
    assert ids==[r[:3] for r in d["histories"]]
    assert [r[:2] for r in ids]==[[i,j] for i in range(768,1024,16) for j in range(2)]
    old={tuple(r[:3]):r[3].split() for r in get("../../evidence/check.json.gz")}
    openings=[]
    legal=[]
    cmds=[]
    for i,leg,j,moves in d["histories"]:
        b=chess.Board()
        cmds.append("!"+b.fen())
        for n,cap in enumerate(CAPS):
            prefix=old[i,leg,j+2*n]
            assert j//2==8 and prefix==moves[:len(moves)-4+2*n]
            for u in prefix[len(b.move_stack):]:
                assert u!="0000"
                b.push_uci(u)
                cmds.append("+"+u)
            assert not b.is_game_over()
            cmds.append(f"? {cap} 0")
            legal.append({m.uci() for m in b.legal_moves})
            openings.append(i)
    return openings,legal,sha(("\n".join(cmds)+"\n").encode())


def equipment(k,scopes):
    disk=get(k+"-disk.json")
    m=get("linked.json")[k]
    locks=disk["inputs"]
    for p,key in [(HERE/"R13.md","R13.md"),(HERE/"disks.py","builder"),
                  (HERE/"guarded_podman.py","guard"),(PRIOR/"SHA256SUMS","SHA256SUMS")]:
        assert digest(p)==locks[key]
    for f in ("turns.json.gz","build.json","bounds.json.gz"):
        assert digest(PRIOR/"evidence"/f)==locks[f]
    for f in ("trials/build.py","trials/probe.c","match/mac_driver.py"):
        assert digest(HERE.parents[1]/f)==locks[Path(f).name]
    assert disk["manifest"]==sha(m["manifest"].encode())
    manifest=json.loads(m["manifest"])
    baseline=get("linked.json")["X"]["manifest"]
    assert sha(baseline.encode())==locks["baseline"]
    assert manifest["source"]=={**json.loads(baseline)["source"],"heracles/engine/search.c":disk["source"]}
    assert not manifest["flags"] and "C_FLAGS = -m68000 -O3 " in m["flags"] and "ASM_FLAGS = -m68000 -O3 " in m["flags"]
    assert disk["disk"]==manifest["disk"] and disk["free"]==manifest["free"]>=4096
    assert m["size"]==819200 and m["startup"]=="Heracles"
    assert m["block"]*m["available"]==disk["free"]
    assert disk["ram"]==(0 if k in ("X","scale") else 14336 if k.startswith("bounded-") else 12288)
    assert disk["symbols"]["g_ctx"][1]==0x1c2be+disk["ram"]
    assert disk["symbols"]["g_eval_tt"][1]==262144
    if k=="X":
        assert disk["disk"]==locks["mac.dsk"] and not disk["guarded"]
    else:
        assert Path(disk["guarded"]).name in scopes
    src=(PRIOR/"evidence/X01-search.c").read_text()
    for patch,h in disk["patches"].items():
        f=(OUT if patch=="shadow.patch" else PRIOR/"evidence")/patch
        assert digest(f)==h
        src=apply_exact(src,f)
    assert sha(src.encode())==disk["source"]
    if k.startswith("bounded-"):
        hashes=get("../../reply/evidence/bounds.json.gz")["arms"][MATCH[k]]["files"]
        assert disk["source"]==hashes[k+".c"]
    elif k!="shadow":
        assert disk["source"]==get("../../reply/evidence/build.json")["arms"][k]["source"]
    return disk


def memory(raw,counts):
    if not raw:
        return None
    stride=len(raw)//64
    assert stride in (192,224)
    core=b""
    counts["snapshots"]+=1
    for i in range(64):
        row=raw[i*stride:(i+1)*stride]
        core+=row[:192]
        tags=row[128:192]
        def shorts(data):
            return [int.from_bytes(data[i:i+2],"big",signed=True) for i in range(0,len(data),2)]
        values=shorts(row[:128])
        pos=[[] for _ in range(16)]
        for tag,v in zip(tags,values,strict=True):
            pc,reply=divmod(tag,16)
            assert abs(v)<=8000
            if not tag:
                assert not v
                continue
            assert 1<=pc%8<=6 and 1<=reply%8<=6 and (pc>>3)!=(reply>>3)
            if v>0:
                pos[pc].append(v)
        for k,u in enumerate(shorts(row[192:])):
            seq=sorted(pos[k])
            assert max(seq,default=0)<=u<=8000
            if u:
                counts["positive_bound"]+=1
            if seq:
                counts.update(live=1,cells=len(seq),exact=int(u==seq[-1]),
                              singleton=int(len(seq)==1),one_or_two=int(len(seq)<3),
                              one=seq[-1],two=sum(seq[-2:]),sum=sum(seq))
            elif u:
                counts["stale_positive"]+=1
    return sha(core)


def check_returns(k,disk,scopes,legal,commands):
    d=get(k+".json.gz")
    assert d["inputs"]==dict(script=digest(HERE/"bench.py"),disk_record=digest(OUT/(k+"-disk.json")),
                              histories=digest(OUT/"prefixes.json"))
    h=d["host"]
    assert h["commands"]==commands and "11/11 passed, 16675186 total nodes" in "\n".join(h["perft"])
    probe=HERE.parents[1]/"trials/probe.c"
    script=OUT/(k+"-host.c") if disk["ram"] else probe
    assert digest(script)==h["script"]
    if disk["ram"]:
        start=script.read_text().index("\n        for (unsigned i=0;i<64;i++)")
        end=script.read_text().index("        move_to_str(res.best_move, move);")
        assert script.read_text()[:start]+script.read_text()[end:]==probe.read_text()
    assert len(d["images"])==len(h["traces"])==len(h["states"])==96
    counters={str(cap):Counter() for cap in CAPS}
    for j,s in enumerate(d["images"]):
        raw=b64decode(s,validate=True)
        assert len(raw)==disk["ram"]
        assert memory(raw,counters[str(CAPS[j%3])])==h["states"][j]
        assert d["jit"]["samples"][j][2]==sha(raw)
    if disk["ram"]==14336:
        rows=get("occupancy.json")["arms"][k]
        assert rows["source"]==digest(OUT/(k+".json.gz"))
        assert {key:dict(v) for key,v in counters.items()}==rows["totals"]
    if k in MATCH:
        base=get(MATCH[k]+".json.gz")["host"]
        assert h["traces"]==base["traces"]
        assert k=="shadow" or h["states"]==base["states"]
    for core,n in (("jit",96),("interp",6)):
        v=d[core]
        assert Path(v["group"]).name in scopes
        assert v["tt"]==2097152 and v["eval_cache"]==262144
        assert len(v["turns"])==len(v["samples"])==n
        for j,(m,s,depth,nodes,ticks) in enumerate(v["turns"]):
            assert m in legal[j] and 0<nodes<=CAPS[j%3] and ticks>=0
            assert h["traces"][j].split()[-4:]==list(map(str,(m,s,depth,nodes)))
            last=0
            for it,item in enumerate(h["traces"][j].split()[:-4],1):
                level,_,work,move=item.split(":")
                assert int(level)==it and last<=int(work)<=nodes and 0<int(move,16)<=65535
                last=int(work)
            heap,slack,image=v["samples"][j]
            assert heap>=196608 and 16384<=slack<=v["stack"]
            assert image==d["jit"]["samples"][j][2]
    r=get("cost.json")["resources"][k]
    assert r["heap"]==min(x[0] for x in d["jit"]["samples"])
    assert r["slack"]==min(x[1] for x in d["jit"]["samples"])
    assert (r["app"],r["free"],r["ram"])==(disk["bytes"],disk["free"],disk["ram"])
    assert r["interp_tick_delta"]==[a[4]-b[4] for a,b in zip(d["interp"]["turns"],d["jit"]["turns"])]
    return d["jit"]["turns"]


def ratios(turns,g):
    for budget,table in get("cost.json")["budgets"].items():
        ids=[j for j in range(len(g)) if CAPS[j%3]==int(budget)]
        assert list(table)==KEYS
        for k,s in table.items():
            a=turns[k]
            assert s["n"]==len(ids)
            assert s["counts"]==sum(a[j][3] for j in ids)
            assert s["early"]==sum(a[j][3]<int(budget) for j in ids)
            assert s["ticks"]==sum(a[j][4] for j in ids)
            assert ("matched" in s)==(k in MATCH)
            for field in ("vsX","matched"):
                if field not in s:
                    continue
                b=turns["X" if field=="vsX" else MATCH[k]]
                v=s[field]
                assert v["moved"]==sum(a[j][0]!=b[j][0] for j in ids)
                x=[sum(a[j][4] for j in ids if g[j]==p) for p in sorted(set(g))]
                y=[sum(b[j][4] for j in ids if g[j]==p) for p in sorted(set(g))]
                q=statistics.mean(x)/statistics.mean(y)
                err=statistics.stdev([u-q*w for u,w in zip(x,y)])/statistics.mean(y)/math.sqrt(len(x))
                margin=t.ppf(.975,len(x)-1)*err
                assert v["groups"]==len(x)==16
                for s1,s2 in zip([v["percent"],*v["ci"]],[q,q-margin,q+margin],strict=True):
                    assert abs(s1-(s2-1)*100)<1e-9
    print("8 disks, 768 JIT + 48 interpreter submissions, state images, 16 paired openings and tick ratios")


def availability(scopes):
    path=PRIOR/"evidence"
    src=get("../../reply/evidence/check.json.gz")
    d=get("reach.json.gz")
    assert Path(d["group"]).name in scopes
    assert d["source"]==digest(path/"check.json.gz")
    assert d["inputs"]["collect.c"]==src["inputs"]["collect.c"]==digest(path/"collect.c")
    for p in (HERE/"recency.h",HERE/"R14.md",HERE/"reach.py",OUT/"reach.c"):
        assert digest(p)==d["inputs"][p.name]
    assert (HERE/"recency.h").read_text() in (OUT/"reach.c").read_text()
    want=get("availability.json")
    assert want["source"]==digest(OUT/"reach.json.gz")
    sizes=(1,2,4,8)
    cells={"all":Counter(),"positive":Counter()}
    for field in ("top","recent"):
        for width in sizes:
            for extra in ("","-move","-nonnegative","-both"):
                cells[field+str(width)+extra]=Counter()
    def target(move):
        return 8*((move>>12)&7)+((move>>8)&7)
    totals=Counter()
    assert len(d["rows"])==2037
    for r,s in zip(d["rows"],src["rows"],strict=True):
        assert r[:6]==s[:6] and len(r[6])==min(8,r[5])
        for (e,a,cm,last,pos),old in zip(r[6],s[6],strict=True):
            assert old[0]==e and old[2]==a and cm not in e[17:19]
            assert len(last)<=8 and len({(p,target(m)) for p,m in last})==len(last)
            assert len(pos)==len({t for _,t,_,_ in pos})
            for p,t,x,m in pos:
                assert 0<x<=8000 and t==target(m) and m and not m&0x8080
                assert 1<=p%8<=6 and p>>3==e[24]>>3
                for q,w in last:
                    if p==q and t==target(w):
                        assert m==w
            for p,m in last:
                assert 1<=p%8<=6 and p>>3==e[24]>>3 and m and not m&0x8080
            b=old[3]
            outcome=Counter(seen=1)
            flag=(a[1]>=e[8],b[1]>=e[8])
            assert (flag[0]!=flag[1])==(len(old)==5)
            if all(flag):
                if a[3]!=b[3]:
                    outcome["later" if b[3]>a[3] else "earlier"]=1
            elif len(old)==5 and old[4][1]>=e[8]:
                outcome["suppressed" if flag[0] else "recovered"]=1
            cells["all"].update(outcome)
            totals["n"]+=1
            if last:
                totals["has_recent"]+=1
                totals["same_cm"]+=last[0][1]==cm
            found=[z for z in pos if z[:2]==[e[24],target(e[18])]]
            assert len(found)==int(e[22]>0)
            if not found:
                continue
            totals["positive"]+=1
            cells["positive"].update(outcome)
            p,t,x,m=found[0]
            assert x==e[22]
            alias=m!=e[18]
            totals["alias"]+=alias
            rank=1+sum((v,-dest)>(x,-t) for _,dest,v,_ in pos)
            age=next((i for i,(q,w) in enumerate(last,1) if p==q and target(w)==t),9)
            nonnegative=e[19]-e[20]<4*(x-max(0,e[21]))
            for size in sizes:
                for field,num in (("recent",age),("top",rank)):
                    if size<num:
                        continue
                    base=field+str(size)
                    cells[base].update(outcome)
                    if not alias:
                        cells[base+"-move"].update(outcome)
                    if nonnegative:
                        cells[base+"-nonnegative"].update(outcome)
                        if not alias:
                            cells[base+"-both"].update(outcome)
    assert totals==want["totals"]
    assert {k:v for k,v in cells.items() if v}=={k:Counter(v) for k,v in want["cells"].items()}
    assert cells["all"]==Counter(seen=16102,earlier=601,later=424,recovered=280,suppressed=144)
    assert cells["positive"]==Counter(seen=12514,earlier=516,later=334,recovered=273,suppressed=137)
    print("2,037 original fork returns, 16,102 matched events and tails, 32 short-list comparisons")
    # Post hoc: the old, concrete winner need not be a move in this position.
    examples=get("../../reply/evidence/witnesses.json")
    views={tuple(r[:3]):r[6] for r in d["rows"]}
    for label,v in examples.items():
        e,_,cm,last,pos=views[tuple(v["key"])][v["index"]]
        assert e==v["event"]
        prev,=[m for p,t,x,m in pos if (p,t,x)==(e[24],target(e[18]),e[22])]
        sq=(prev&7)+8*((prev>>4)&7)
        saved=chess.Move(sq,target(prev)).uci()
        assert (saved,v["moves"][1])=={"recovered":("h8e8","d8e8"),
                "suppressed":("f1d1","a1d1"),"reversed":("e7d7","d6d7")}[label]
        print(label,saved,"->",v["moves"][1],"TT:",prev==e[15],"cm:",prev==cm)


if __name__=="__main__":
    inventory()
    scopes=thermal()
    g,legal,cmds=prefixes()
    ratios({k:check_returns(k,equipment(k,scopes),scopes,legal,cmds) for k in KEYS},g)
    availability(scopes)
