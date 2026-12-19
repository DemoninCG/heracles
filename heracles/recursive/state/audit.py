"""Independent portable reader for R15–16. No engine, collector or fitter imports."""
from base64 import b64decode
from collections import Counter
from functools import lru_cache
from itertools import product
from pathlib import Path
import gzip
import hashlib
import json
import math
import re
import statistics
import sys

import chess
import numpy as np
from scipy.stats import t

HERE=Path(__file__).resolve().parent
E=HERE/"evidence"
OLD=HERE.parent/"reply/evidence"
COST=HERE.parent/"cost/evidence"
sys.path.insert(0,str(OLD.parent))
from verify import apply_exact
MAG=[1,4,16,32,64,96,144,256,400,576,784,1024,1600,2400,4000,8000]
OPTIONS=np.array([0,*(-x for x in MAG),*MAG],dtype=np.int64)
assert __debug__


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def get(f):
    path=E/f
    s=path.read_bytes()
    return json.loads(gzip.decompress(s) if path.suffix==".gz" else s)


def checks():
    files=set()
    for n,row in enumerate((HERE/"SHA256SUMS").read_text().splitlines(),1):
        h,f=row.split("  ",1)
        assert digest(HERE/f)==h and f not in files,f
        files.add(f)
    assert digest(HERE.parent/"SHA256SUMS")=="abefd40892eea9dd07d4772d664ec7df83f3f22375286f2a61cdc2416ffa45b5"
    assert digest(OLD.parent/"SHA256SUMS")=="7a9a5254bd967a536b4f35829f4be77cdcccaed46695db12ce099411ac97da93"
    assert digest(HERE.parent/"cost/SHA256SUMS")=="7ed589c3cd69562bd7787ff8e779be89404111cfd68194af4ef9bb72ac8a33bd"
    for sub in (".","reply","cost"):
        base=HERE.parent/sub
        for line in (base/"SHA256SUMS").read_text().splitlines():
            h,f=line.split("  ",1)
            if (base/f).exists():
                assert digest(base/f)==h,f
    print(n,"hashes")


def thermal():
    readings=[]
    hot=0
    seen=set()
    for log in sorted(E.glob("thermal-*.tsv")):
        seen.add("heracles-recursive-job-"+log.stem.split("-")[1]+".scope")
        on=False
        low=0
        for line in log.read_text().splitlines():
            _,s,action=line.split()
            if s=="None":
                assert action=="missing"
                on=False
                low=0
                continue
            x=int(s)
            readings.append(x)
            if x>=82000:
                hot+=on
                on=False
            low=low+1 if x<=78000 else 0
            on=on or low>=3
            assert action==("running" if on else "cooling")
    print(len(readings),"samples",hot,"hot pauses",sum(x>=82000 for x in readings),
          "held",round(statistics.mean(readings)/1000,2),max(readings)/1000,"C")
    return seen


def interpret(word):
    c=0
    text=bytearray()
    for letter in word:
        if letter==".":
            c=math.trunc(c/4)
            text.append(4)
            continue
        magnitude=(16,64,144,256,400,576,784,1024,1200)["abcdefghi".index(letter.lower())]
        bonus=magnitude if letter.islower() else -magnitude
        c=max(-8000,min(8000,c+bonus-math.floor(c*magnitude/8192)))
        text.append((2 if bonus>0 else 0)+int(abs(bonus)>64))
    return c,bytes(text)


def grammar():
    # Reject invalid maps directly, independently of the generating algorithm.
    candidates=sorted(p for p in product(range(4),repeat=4) if list(p)==sorted(p))
    def le(a,b):
        return all(x<=y for x,y in zip(a,b))
    losses=[a for a in candidates if not a[1] and le(a,range(4))]
    wins=[a for a in candidates if a[1]>1 and le(range(4),a)]
    age=((1,1,1,1),(1,1,1,2))
    tables=[(l,d,w,u,a) for l,d,w,u,a in product(losses,losses,wins,wins,age) if le(d,l) and le(w,u)]
    assert len(tables)==3680
    for weak,strong,a in product((2,3),(2,3),age):
        if weak<=strong:
            tables.append(((0,)*4,(0,)*4,(weak,)*4,(strong,)*4,a))
    return np.array(tables,dtype=np.uint8)


def optimum(letters,ids,lo,hi,c,freq,models):
    """Group by suffix-equivalent binned histories, solve the decoder by suffix minima."""
    tables=grammar()
    full=get("optima.json.gz")
    types=sorted(set(letters))
    assert len(types)==full["words"]
    addr={s:i for i,s in enumerate(types)}
    ids=np.array([addr[s] for s in letters])[ids]
    cost=np.empty((len(types),66),dtype=np.int64)
    for j,y in enumerate(OPTIONS):
        for offset,delta in ((0,(4*y<lo)|(4*y>=hi)),(33,np.abs(c-y))):
            cost[:,j+offset]=np.bincount(ids,weights=delta*freq,minlength=len(types)).astype(np.int64)
    assert int(freq.sum())*16000<2**53
    mm=len(tables)
    # Map all four possible inputs through the word from right to left.
    # Pack each suffix map in a byte: f(0)+4*f(1)+16*f(2)+64*f(3).
    totals=np.zeros((mm,4,66),dtype=np.int64)
    maps=np.arange(256)[:,None]//np.array([1,4,16,64])%4
    compose=np.sum(maps[:,maps]*np.array([1,4,16,64]),axis=2).astype(np.uint8)
    opcodes=tables@np.array([1,4,16,64],dtype=np.uint8)
    @lru_cache(maxsize=8192)
    def prepend(suffix,op):
        return compose[np.frombuffer(suffix,dtype=np.uint8),opcodes[:,op]].tobytes()
    step=1024
    order=sorted(range(len(types)),key=lambda i:types[i][::-1])
    for at in range(0,len(types),step):
        group=order[at:at+step]
        states=np.empty((mm,len(group)),dtype=np.uint8)
        for j,i in enumerate(group):
            suffix=bytes([228])*mm
            for op in reversed(types[i]):
                suffix=prepend(suffix,op)
            states[:,j]=maps[np.frombuffer(suffix,dtype=np.uint8),1]
        for s in range(4):
            totals[:,s]+=((states==s).astype(float)@cost[group].astype(float)).astype(np.int64)
    assert np.all(totals.sum(axis=1)==cost.sum(axis=0))
    indices={}
    for objective,decoder,offset in (("action","decode",0),("value","median",33)):
        loss=totals[:,:,offset:offset+33]
        neg=loss[:,0,1:17]
        high=loss[:,3,17:]
        suffix=np.minimum.accumulate(high[:,::-1],axis=1)[:,::-1]
        low=loss[:,2,17:]+suffix
        best=loss[:,1,0]+neg.min(1)+low.min(1)
        assert best.tolist()==full[objective]
        for i,j in enumerate(low.argmin(1)):
            k=j+high[i,j:].argmin()
            assert full[decoder][i]==[-MAG[neg[i].argmin()],0,MAG[j],MAG[k]]
        indices[objective]=int(best[:3680].argmin())
        if not offset:
            indices["last"]=int(best[3680:].argmin())+3680
    indices["recode"]=indices["value"]
    for name,p in models.items():
        i=indices[name]
        assert p["id"]==i and p["steps"]==tables[i].tolist()
        assert p["decode"]==full["median" if name=="value" else "decode"][i]
    print(len(types),"symbol strings, both losses and decoders on",mm,"transition programs")


def verify_data(split,scopes,models):
    path=E/(split+".json.gz")
    d=get(path)
    locks=d["inputs"]
    for p in (HERE/"R15.md",HERE/"inputs.py",HERE/"record.py",HERE/"words.h",E/"words.c",
              HERE.parent/"cost/SHA256SUMS",HERE.parent/"trace.c",OLD/"turns.json.gz",OLD/"programs.json"):
        assert digest(p)==locks[p.name],p
    assert Path(d["group"]).name in scopes
    ref={tuple(r[:3]):r[3] for r in get(HERE.parent/"evidence"/(split+".json.gz")) if r[2]//2==8}
    assert [tuple(r[:3]) for r in d["rows"]]==list(ref)
    words=d["words"]
    assert len(set(words))==len(words) and all(w and w[0]!="." and "......." not in w for w in words)
    values,letters=zip(*(interpret(w) for w in words))
    den=Counter()
    data=[]
    for i,leg,j,endpoint,blank,records in d["rows"]:
        b=chess.Board()
        for u in ref[i,leg,j].split():
            b.push_uci(u)
        assert chess.Move.from_uci(endpoint[0]) in b.legal_moves and 0<endpoint[3]<=98304
        den[i]+=blank+sum(x[-1] for x in records)
        assert len({tuple(row[:4]) for row in records})==len(records)
        data.extend([i,*row] for row in records)
    idx,ids,h,r,cap,freq=np.asarray(data,dtype=np.int64).T
    assert set(ids)==set(range(len(words)))
    c=np.array(values)[ids]
    assert freq.min()>0 and abs(h).max()<=8000 and 1<=cap.min()<=cap.max()<=4
    n=sum(den.values())
    assert n==d["total"] and freq.sum()==d["nonempty"]
    base=np.clip(r-np.floor_divide(h,2048),0,cap)
    target=np.clip(r-np.floor_divide(h+4*c,2048),0,cap)
    lo=np.where(target==cap,-100000,(r-target)*2048-h)
    hi=np.where(target==0,100000,(r-target+1)*2048-h)
    assert np.all((lo<=4*c)&(4*c<hi))
    if split=="fit":
        optimum(letters,ids,lo,hi,c,freq,models)
    report=get(split+"-loss.json")
    assert report["model"]==digest(E/"machines.json") and report["trace"]==digest(path)
    assert [report[f] for f in ("queries","blank","pairs","forks")]==[n,n-freq.sum(),len(den),len(ref)]
    err={}
    for name in report["counts"]:
        if name=="neutral":
            x=np.zeros_like(c)
        elif name=="oracle":
            x=np.zeros_like(c)
            errval=np.full_like(c,10**8)
            for y in OPTIONS:
                loss=abs(c-y)+(((4*y<lo)|(4*y>=hi))*50000)
                x[loss<errval]=y
                errval=np.minimum(loss,errval)
        else:
            decoder=[]
            m=models[name]
            for w in letters:
                state=1
                for bit in w:
                    state=m["steps"][bit][state]
                decoder.append(m["decode"][state])
            x=np.array(decoder)[ids]
        different=np.clip(r-np.floor_divide(h+4*x,2048),0,cap)!=base
        failures=(4*x<lo)|(4*x>=hi)
        delta=target!=base
        err[name]=np.bincount(idx,weights=freq*failures,minlength=max(den)+1)
        def count(mask):
            return int((freq*mask).sum())
        assert report["counts"][name]==dict(errors=count(failures),missed=count(~different&delta),
            added=count(different&~delta),other=count(different&delta&failures),
            different=count(different),abs_c=count(np.abs(x-c)))
    for name,contrast in report["contrasts"].items():
        diffs=[int(err["action"][i]-err[name][i]) for i in den]
        avg=sum(diffs)/n
        residual=[z-avg*v for z,v in zip(diffs,den.values())]
        radius=t.ppf(.975,len(den)-1)*statistics.stdev(residual)*math.sqrt(len(den))/n
        assert np.allclose(contrast,[avg,avg-radius,avg+radius],rtol=0,atol=1e-12)
    print(split,len(ref),n,"queries",len(words),"words",report["counts"]["action"])


def packing(p):
    pins=get("byte.json")
    for f in (E/"byte.h",E/"machines.json",HERE/"encode.py",E/"test-byte.c"):
        assert pins[f.name]==digest(f)
    code=(E/"byte.h").read_text()
    assert code in (E/"test-byte.c").read_text() and code in (E/"reuse.c").read_text()
    arrays={k:list(map(int,s.split(","))) for k,s in re.findall(r"(rc_\w+)\[\] = \{([^}]+)\};",code)}
    keys=set()
    order=[1,0,2,3]
    for a in (1,2,3,4,5,6,9,10,11,12,13,14):
        for kind in range(1,7):
            b=kind+(8 if a<8 else 0)
            key=arrays["rc_first"][a]+arrays["rc_second"][b]
            keys.add(key)
            for cell in range(217):
                state=1 if not key<cell<=key+3 else order[cell-key]
                off=(cell-key)%256
                offset=off if off<4 else 0
                assert arrays["rc_number"][offset]==p["decode"][state]
                for op in range(4):
                    assert order[arrays["rc_next"][4*op+offset]]==p["steps"][op][state]
    assert keys==set(range(0,216,3))
    age=arrays.get("rc_aged",[0]*217)
    assert age[0]==0
    for cell in range(1,217):
        k,s=divmod(cell-1,3)
        off=order.index(p["steps"][4][order[s+1]])
        assert age[cell]==(3*k+off if off else 0)
    print("all 217 cell values and 72 owners")


def ordering(scopes):
    data=get("reuse.json.gz")
    assert Path(data["group"]).name in scopes
    for p in (HERE/"reuse.py",HERE/"order.h",E/"reuse.c",E/"byte.h",E/"machines.json",OLD/"programs.json",E/"check.json.gz"):
        assert digest(p)==data["inputs"][p.name]
    joint=get(OLD/"programs.json")["menu"]["joint"]
    assert joint["features"]==["pull","near","tried","phase"]
    old=get(OLD/"turns.json.gz")
    forks={tuple(r[:3]):r[3][1][old["keys"].index("X")][0][:4] for r in old["rows"]}
    rows={tuple(r[:3]):r for r in get("check.json.gz")["rows"]}
    count={k:Counter() for k in ("always","joint")}
    origins=Counter()
    queries=empty=offers=0
    assert len(forks)==len(data["rows"])==128
    for i,l,j,total,union in data["rows"]:
        row=rows[i,l,j]
        assert row[3]==forks.pop((i,l,j)) and total>=len(union)
        queries+=row[4]+sum(r[-1] for r in row[5])
        empty+=row[4]
        offers+=total
        for v in union:
            a,h,c,x,tried,phase=v[:6]
            both=[v[6:13],v[13:]]
            assert len(v)==20 and any(r[0] for r in both)
            for y,top in enumerate(both):
                value=(c,x)[y]
                choices=[(m[2]+4*m[3+y],-m[1],m[0]) for m in both if m[0]]
                score,_,move=max(choices+[(h+4*value,0,0)])
                assert top[0]==move and move!=a
                if not move:
                    assert top==[0]*7
                    continue
                assert top[1]>=1 and top[2]<=h and score==top[2]+4*top[3+y]
                assert bool(top[5])==(top[3]>0)
                if top[5]:
                    assert (top[0]^top[5])&0x7700==0
                def bin4(val,edges):
                    return sum(val>=edge for edge in edges)
                addr=4*bin4(-value,[0,1,64])+bin4(top[2]-h,[-127,-15,0])
                test=4*min(tried,3)+bin4(phase,[6,12,18])
                assert top[-1]==(joint["rank"][addr]>joint["threshold"][test])
            for key,votes in count.items():
                m,n=[r[0] if r[-1] or key=="always" else 0 for r in both]
                live=m!=0 and both[0][3]>0
                shared=live and m!=both[0][5]
                if shared and (m^both[0][5])&0x77:
                    origins[key]+=1
                    origins["same_"+key]+=m==n
                votes.update(dense=bool(m),compact=bool(n),miss=bool(m and not n),
                    new=bool(n and not m),same=bool(m and m==n),rival=bool(m and n and m!=n),
                    positive=live,same_positive=live and m==n,shared=shared,same_shared=shared and m==n)
    assert get("reuse.json")==dict(source=digest(E/"reuse.json.gz"),offers=offers,queries=queries,
                                   blank=empty,counts=count)
    print(offers,"ordering offers",queries,"repeated reduction queries",dict(origins))


def feedback(scopes,model):
    d=get("feedback.json.gz")
    assert Path(d["group"]).name in scopes
    for f in (HERE/"feedback.h",HERE/"feedback.py",E/"feedback.c",E/"standalone.c",E/"reuse.json",
              OLD/"turns.json.gz",HERE/"policy.py",HERE/"R16.md",E/"byte.patch",E/"byte.h",E/"machines.json"):
        assert d["inputs"][f.name]==digest(f)
    assert (HERE/"feedback.h").read_text() in (E/"feedback.c").read_text()
    old=get(OLD/"turns.json.gz")
    ledger={tuple(r[:3]):r[3][1] for r in old["rows"]}
    check=get("check.json.gz")
    rows={tuple(r[:3]):r for r in check["rows"]}
    positions={tuple(r[:3]):r[3] for r in get(HERE.parent/"evidence/check.json.gz")}
    values=[]
    for word in check["words"]:
        c,symbols=interpret(word)
        s=1
        for op in symbols:
            s=model["steps"][op][s]
        values.append((0,c,model["decode"][s]))
    pairs=[(0,1),(0,2),(1,2)]
    keys=["dense-X","byte-X","byte-dense"]
    totals={k:dict(queries=0,shifts=[[0,0] for _ in pairs]) for k in ("X","dense","byte")}
    effects={name:Counter() for name in keys}
    first={name:[[],[]] for name in keys}
    concordance=Counter()
    def reductions(h,r,cap,triplet):
        return [max(0,min(cap,r-math.floor((h+4*v)/2048))) for v in triplet]
    assert len(ledger)==len(d["rows"])==128
    for i,l,j,runs,solo in d["rows"]:
        key=i,l,j
        b=chess.Board()
        for m in positions[key].split():
            b.push_uci(m)
        dense=ledger.pop(key)
        assert len(runs)==3 and solo==runs[2][0]
        for k,name in enumerate(("X","reduce")):
            z=dense[old["keys"].index(name)][0]
            assert z[:5]==runs[k][0]
            if k:
                assert z[8:11]==[runs[k][1],*runs[k][2][:2]]
        _,_,_,endpoint,cold,obs=rows[key]
        assert endpoint==runs[0][0][:4]
        shifts=np.zeros((3,2),dtype=np.int64)
        assert runs[0][1]==cold+sum(x[4] for x in obs)
        for idx,h,r,cap,freq in obs:
            result=reductions(h,r,cap,values[idx])
            for k,(u,v) in enumerate(pairs):
                if result[u]!=result[v]:
                    shifts[k,int(result[u]<result[v])]+=freq
        assert shifts.tolist()==[x[:2] for x in runs[0][2:]]
        for (out,q,*tests),summary in zip(runs,totals.values(),strict=True):
            assert chess.Move.from_uci(out[0]) in b.legal_moves and 0<=out[4]<=out[3]<=98304
            summary["queries"]+=q
            for k,(low,high,f) in enumerate(tests):
                assert 0<=low+high<=q and bool(f)==bool(low+high)
                summary["shifts"][k][0]+=low
                summary["shifts"][k][1]+=high
                if f:
                    seq,node,lo,hi,ply,m,h,r,cap,c,x,*after=f
                    assert 1<=seq<=q and 1<=node<=out[3] and 0<m<65536 and ply>0
                    assert 0<=lo<2**32 and 0<=hi<2**32 and -8000<=c<=8000 and x in model["decode"]
                    assert 1<=cap<=4 and -8000<=h<=8000 and reductions(h,r,cap,(0,c,x))==after
                    u,v=pairs[k]
                    assert after[u]!=after[v] and (low if after[v]<after[u] else high)
        for k,((u,v),name) in enumerate(zip(pairs,keys)):
            f=runs[u][k+2][-1]
            assert f==runs[v][k+2][-1]
            a,z=runs[u][0],runs[v][0]
            changed=a[0]!=z[0]
            if f:
                first[name][int(changed)].append(f[1])
            else:
                assert runs[u]==runs[v]
            effects[name].update(move=changed,score=a[1]!=z[1],depth=a[2]!=z[2],
                                 record=a[:4]!=z[:4],diverged=bool(f))
        x,c,a=[r[0][0] for r in runs]
        concordance["same" if x==c==a else "byte only" if x==c else "dense only" if x==a
                    else "both alike" if c==a else "three moves"]+=1
    for name,(same,diff) in first.items():
        effects[name]=dict(effects[name],unchanged=statistics.median(same) if same else None,
                           changed=statistics.median(diff) if diff else None)
    assert get("feedback.json")==dict(source=digest(E/"feedback.json.gz"),totals=totals,effects=effects)
    print("384 warm searches, 128 standalone checks, first divergences",dict(concordance))


def linked(scopes):
    disk=get("byte-disk.json")
    locks=disk["inputs"]
    for f in (HERE/"linked.py",COST/"prefixes.json",COST/"X.json.gz",COST/"reduce.json.gz",COST/"X-disk.json"):
        assert digest(f)==locks[f.name]
    earlier=get("feedback.json.gz")["inputs"]
    for key in ("R16.md","byte.h","byte.patch","policy.py","machines.json","compact","logical"):
        assert earlier[key]==locks[key]
    sha=lambda x:hashlib.sha256(x).hexdigest()
    code=apply_exact((OLD/"X01-search.c").read_text(),E/"byte.patch")
    assert sha(code.encode())==locks["compact"] and (E/"byte.h").read_text() in code
    assert code.replace("eligible = row &&","eligible = started && row &&") in (E/"standalone.c").read_text()
    assert digest(E/"logical.c")==locks["logical"]
    m=json.loads(disk["manifest"])
    base=get(COST/"linked.json")["X"]
    assert sha(base["manifest"].encode())==get(COST/"X-disk.json")["inputs"]["baseline"]
    assert m["source"]=={**json.loads(base["manifest"])["source"],"heracles/engine/search.c":locks["compact"]}
    assert not m["flags"] and disk["flags"]==base["flags"] and "C_FLAGS = -m68000 -O3 " in disk["flags"]
    assert disk["disk"]==m["disk"] and disk["free"]==m["free"]==disk["block"]*disk["available"]>=4096
    assert disk["size"]==819200 and disk["startup"]=="Heracles" and Path(disk["guarded"]).name in scopes
    assert disk["symbols"]["g_eval_tt"][1]==262144
    assert disk["ram"]==4096 and disk["symbols"]["g_ctx"][1]==0x1c2be+4096
    spec=get(COST/"prefixes.json")
    assert spec["source"]==digest(OLD/"turns.json.gz") and spec["scale"]==.95
    assert spec["rom"]=="dd908e2b65772a6b1f0c859c24e9a0d3dcde17b1c6a24f4abd8955846d7895e7"
    assert spec["caps"]==[16384,16384,98304]
    prefixes={tuple(r[:3]):r[3].split() for r in get(HERE.parent/"evidence/check.json.gz")}
    groups=[]
    cmds=[]
    legal=[]
    for i,leg,j,hist in spec["histories"]:
        b=chess.Board()
        cmds.append("!"+b.fen())
        for turn,cap in enumerate(spec["caps"]):
            seq=prefixes[i,leg,j+2*turn]
            assert j//2==8 and seq==hist[:len(hist)-4+2*turn]
            for u in seq[len(b.move_stack):]:
                b.push_uci(u)
                cmds.append("+"+u)
            legal.append({m.uci() for m in b.legal_moves})
            groups.append(i)
            cmds.append(f"? {cap} 0")
    assert groups==[g for g in range(768,1024,16) for _ in range(6)]
    data=get("byte.json.gz")
    assert data["disk"]==digest(E/"byte-disk.json")
    host=data["host"]
    for f in (E/"byte-host.c",HERE.parents[1]/"trials/probe.c"):
        assert digest(f)==host["inputs"][f.name]
    assert "11/11 passed, 16675186 total nodes" in "\n".join(host["perft"])
    assert host["logical"]==sha(("\n".join(host["traces"])+"\n").encode())
    assert host["commands"]==sha(("\n".join(cmds)+"\n").encode())
    assert len(host["traces"])==len(data["images"])==96
    for core,n in (("jit",96),("interp",6)):
        v=data[core]
        assert Path(v["group"]).name in scopes
        assert v["tt"]==2097152 and v["eval_cache"]==262144 and len(v["turns"])==len(v["samples"])==n
        for j,(move,score,depth,count,ticks) in enumerate(v["turns"]):
            assert count==spec["caps"][j%3] and move in legal[j] and ticks>0
            fields=host["traces"][j].split()
            assert fields[-4:]==list(map(str,(move,score,depth,count)))
            work=0
            for it,token in enumerate(fields[:-4],1):
                number,_,nodes,best=token.split(":")
                assert int(number)==it and work<=int(nodes)<=count and 0<int(best,16)<65536
                work=int(nodes)
            heap,slack,image=v["samples"][j]
            raw=b64decode(data["images"][j],validate=True)
            assert len(raw)==4096 and max(raw)<=216 and sha(raw)==image
            assert heap>=196608 and 16384<=slack<=v["stack"]
    summary=get("linked.json")
    assert summary["source"]==digest(E/"byte.json.gz")
    jit=data["jit"]["turns"]
    assert summary["delta"]==[x[4]-y[4] for x,y in zip(data["interp"]["turns"],jit)]
    assert [summary["heap"],summary["slack"]]==[min(s[i] for s in data["jit"]["samples"]) for i in (0,1)]
    for cap in (16384,98304):
        part=summary["budgets"][str(cap)]
        pick=[j for j in range(96) if spec["caps"][j%3]==cap]
        assert part["ticks"]==sum(jit[j][4] for j in pick) and part["nodes"]==len(pick)*cap
        for k in ("X","reduce"):
            ref=get(COST/(k+".json.gz"))
            assert ref["host"]["commands"]==host["commands"]
            old=ref["jit"]["turns"]
            v=part["contrasts"][k]
            assert v["moved"]==sum(jit[j][0]!=old[j][0] for j in pick)
            def sums(rows):
                return [sum(rows[j][4] for j in pick if groups[j]==g) for g in range(768,1024,16)]
            x,y=sums(jit),sums(old)
            q=sum(x)/sum(y)
            radius=t.ppf(.975,15)*statistics.stdev(a-q*b for a,b in zip(x,y))*4/sum(y)
            assert v["groups"]==16
            assert np.allclose([v["percent"],*v["ci"]],(np.array([q,q-radius,q+radius])-1)*100,rtol=0,atol=1e-9)
    print("X01 diff, linked resources, legal histories, 96 JIT + 6 interpreter returns, cell images and guest ticks")


if __name__=="__main__":
    checks()
    scopes=thermal()
    m=get("machines.json")
    assert m["grid"]==MAG
    for f,h in m["inputs"].items():
        assert digest((HERE if f.endswith((".md",".py")) else E)/f)==h
    for key in ("fit","tune","check"):
        verify_data(key,scopes,m["models"])
    packing(m["models"]["action"])
    ordering(scopes)
    feedback(scopes,m["models"]["action"])
    linked(scopes)
