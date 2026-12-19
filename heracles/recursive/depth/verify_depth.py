"""Independent R17–19 reader. No capture, policy, fitting or builder imports."""
from base64 import b64decode
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
import gzip
import hashlib
import json
import math
import re
import statistics
import sys

import chess
import chess.pgn
import numpy as np
from scipy.stats import t

HERE=Path(__file__).resolve().parent
E=HERE/"evidence"
STATE=HERE.parent/"state"
OLD=STATE/"evidence"
COST=HERE.parent/"cost/evidence"
REPLY=HERE.parent/"reply/evidence"
sys.path.insert(0,str(STATE))
from audit import OPTIONS, apply_exact, grammar, interpret
assert __debug__


def sha(buf):
    return hashlib.sha256(buf).hexdigest()


def digest(p):
    return sha(p.read_bytes())


def get(f):
    path=E/f
    s=path.read_bytes()
    return json.loads(gzip.decompress(s) if path.suffix==".gz" else s)


def inventory():
    assert digest(STATE/"SHA256SUMS")=="87fe59373fb2dab6254162ba47438f467ebd838d81739974677e51c0e4a6abaa"
    assert digest(HERE/"R17.md")=="21c25d4a926fdb9b06e8165842267d8afcdf5faea9a367a3a0827b5a6218808e"
    assert digest(HERE/"R18.md")=="a777fb05b36f811db7db1c051d52d12c367abc2cd9124c5281658ac63c5f2e6c"
    for base in (STATE,HERE):
        seen=set()
        for row in (base/"SHA256SUMS").read_text().splitlines():
            h,f=row.split("  ",1)
            assert f not in seen
            seen.add(f)
            if base==HERE or (base/f).exists():
                assert digest(base/f)==h,f
    print(len(seen),"hashes")
    scopes=set()
    readings=[]
    pauses=0
    for f in E.glob("thermal-*.tsv"):
        scopes.add("heracles-recursive-job-"+f.stem.split("-")[1]+".scope")
        running=False
        cool=0
        for line in f.read_text().splitlines():
            _,s,mode=line.split()
            if s=="None":
                assert mode=="missing"
                running=False
                cool=0
                continue
            temp=int(s)
            readings.append(temp)
            if temp>=82000:
                pauses+=running
                running=False
            cool=cool+1 if temp<=78000 else 0
            running=running or cool>=3
            assert mode==("running" if running else "cooling")
    print(len(readings),"samples",pauses,"hot pauses",sum(x>=82000 for x in readings),"held",
          round(statistics.mean(readings)/1000,2),max(readings)/1000,"C")
    return scopes


def optimize(cells):
    """Minimum work at every exact gain, without any dominance pruning."""
    rows=cells.reshape(-1,2,33)
    assert np.abs(rows[:,1]).max()<2**50
    infinity=2**60
    suffix=[(0,np.zeros(1,dtype=np.int64))]
    for gain,work in reversed(rows.tolist()):
        offset,tail=suffix[-1]
        low=min(gain)
        costs=np.full(len(tail)+max(gain)-low,infinity,dtype=np.int64)
        for g,w in zip(gain,work):
            dst=costs[g-low:g-low+len(tail)]
            np.minimum(dst,tail+w,out=dst)
        costs[costs>=infinity//2]=infinity
        suffix.append((offset+low,costs))
    lo,costs=suffix.pop()
    i=int(np.flatnonzero(costs<=0)[-1])
    g,w=i+lo,int(costs[i])
    width=len(np.unique(np.minimum.accumulate(costs[::-1])))
    # The maximum gain is attainable, so infinity cannot count as a point.
    assert costs[-1]<infinity
    result=[g,w,[],width]
    for gain,work in rows.tolist():
        lo,tail=suffix.pop()
        for i,(x,y) in enumerate(zip(gain,work)):
            j=g-x-lo
            if 0<=j<len(tail) and tail[j]==w-y:
                result[2].append(i)
                g,w=g-x,w-y
                break
        else:
            raise AssertionError("no witness")
    assert g==w==0
    return result


def check_fit(samples,models,teacher):
    """Pool by depth, then by word. Compose each machine's suffix backwards."""
    fitted=get("fronts.json.gz")
    tables=grammar()
    m=len(tables)
    alphabet=tables@np.array([1,4,16,64],dtype=np.uint8)
    bits=np.array([(i&3,(i>>2)&3,(i>>4)&3,i>>6) for i in range(256)])
    comp=(bits[:,bits]@np.array([1,4,16,64])).astype(np.uint8)
    @lru_cache(maxsize=8192)
    def step(tail,op):
        return comp[np.frombuffer(tail,dtype=np.uint8),alphabet[:,op]].tobytes()
    cells=np.zeros((m,3,4,2,33),dtype=np.int64)
    hit=np.zeros((4,2,33),dtype=np.int64)
    all_words=set()
    for d,obs in enumerate(samples):
        types=sorted({row[0] for row in obs})
        all_words.update(types)
        addr={w:i for i,w in enumerate(types)}
        idx=np.array([addr[row[0]] for row in obs])
        h,r=np.array([row[1:3] for row in obs],dtype=np.int64).T
        outcomes=np.array([row[3] for row in obs],dtype=np.int64)
        assert np.abs(outcomes).max()*len(obs)<2**53
        costs=np.zeros((len(types),2,33),dtype=np.int64)
        for i,v in enumerate(OPTIONS):
            action=np.minimum(np.maximum(r-((h+4*v)>>11),0),d+1)
            pair=outcomes[np.arange(len(idx)),action]
            for j in (0,1):
                costs[:,j,i]=np.bincount(idx,weights=pair[:,j])
        hit[d]=costs.sum(0)
        for start in range(0,len(types),2048):
            subset=types[start:start+2048]
            st=np.empty((m,len(subset)),dtype=np.uint8)
            for i,w in enumerate(subset):
                tail=bytes([228])*m
                for op in reversed(w):
                    tail=step(tail,op)
                st[:,i]=bits[np.frombuffer(tail,dtype=np.uint8),1]
            data=costs[start:start+len(subset)].reshape(-1,66).astype(float)
            for k,s in enumerate((0,2,3)):
                block=(st==s).astype(float)@data
                cells[:,k,d]+=block.reshape(m,2,33).astype(np.int64)
    assert fitted["strings"]==len(all_words)
    assert sha(cells.astype("<i8").tobytes())==fitted["cells"]
    assert len(fitted["optima"])==m==3686 and optimize(hit)==fitted["hit"]
    for i,c in enumerate(cells):
        assert optimize(c)==fitted["optima"][i],i
    def select(indices):
        return min(indices,key=lambda k:(-fitted["optima"][k][0],fitted["optima"][k][1]))
    for name,i in (("joint",select(range(3680))),("last",select(range(3680,3686))),("frozen",teacher["id"])):
        gain,cost,seq,_=fitted["optima"][i]
        x,y,z=OPTIONS[seq].reshape(3,4).tolist()
        assert models[name]==dict(id=i,net=gain,delta=cost,steps=tables[i].tolist(),readout=[x,[0]*4,y,z])
    g,c,seq,_=fitted["hit"]
    assert models["hit"]==dict(net=g,delta=c,readout=OPTIONS[seq].tolist())
    print("All state × depth costs, 3,686 constrained optima and hit",len(all_words),"strings")


def permutation(i):
    for shift,mul in ((16,2146121005),(15,2221713035)):
        i=((i^(i>>shift))*mul)%4294967296
    return i^(i>>16)


def interval(x,y,scale):
    estimate=sum(x)/sum(y)
    err=statistics.stdev(a-estimate*b for a,b in zip(x,y))/statistics.mean(y)/math.sqrt(len(x))
    margin=t.ppf(.975,len(x)-1)*err
    return np.array([estimate,estimate-margin,estimate+margin])*scale


def unpack(m):
    def sq(x):
        return (x&7)+((x>>1)&56)
    promo=2+((m>>10)&2)+((m>>3)&1) if m&128 else None
    return chess.Move(sq(m),sq(m>>8),promo).uci()


@lru_cache(maxsize=1)
def zobrist():
    # X01 board_init_tables: two successive words per 48-bit key,
    # including all 16 piece codes before the side key.
    x=0x5eed1987
    def word():
        nonlocal x
        x^=(x<<13)&0xffffffff
        x^=x>>17
        x^=(x<<5)&0xffffffff
        return x
    return [word()+((word()&65535)<<32) for _ in range(16*64+1+16+8)]


def board_key(b):
    keys=zobrist()
    castle=sum(1<<i for i,c in enumerate("KQkq") if c in b.castling_xfen())
    h=keys[1025+castle]
    if b.turn==chess.BLACK:
        h^=keys[1024]
    if b.has_pseudo_legal_en_passant():
        h^=keys[1041+chess.square_file(b.ep_square)]
    for sq,p in b.piece_map().items():
        h^=keys[64*(p.piece_type+8*(p.color==chess.BLACK))+sq]
    return h


@lru_cache(maxsize=1)
def originals():
    # Extract the cache implementations actually compiled into both
    # sweep probes. Removing the two pre-write calls must recover X01.
    driver=(E/"depth.c").read_text()
    live=(E/"on-policy.c").read_text()
    prefix=driver.split('\n#include "book.c"',1)[0]
    assert live.split('\n#include "book.c"',1)[0]==prefix
    source=prefix.split("static void log_tt(void *);\n",1)[1]
    start=source.index('#include "tt.h"')
    ev,tt=source[:start-1],source[start:]
    expected=json.loads(get(COST/"linked.json")["X"]["manifest"])["source"]
    for name,s,line in (("eval.c",ev,"        if (probing) log_eval(ee);\n"),
                        ("tt.c",tt,"    if (probing) log_tt(b);\n")):
        assert s.count(line)==1
        assert sha(s.replace(line,"").encode())==expected["heracles/engine/"+name]
    branch=(HERE/"branch.h").read_text()
    assert branch in driver
    assert branch in live.replace("        judging=extra;\n","").replace("        judging=0;\n","")
    return expected


def replay(split,scopes):
    deployed=split=="deployed"
    f=E/(split+".json.gz")
    d=get(f)
    assert Path(d["group"]).name in scopes
    locks=d["inputs"]
    for p in (E/"depth.c",HERE/"depth_io.py",HERE/"R17.md",STATE/"SHA256SUMS"):
        assert locks[p.name]==digest(p)
    old=OLD/("check.json.gz" if deployed else f.name)
    prior=get(old)
    paths={tuple(r[:3]):r[3] for r in get(HERE.parent/"evidence"/old.name) if r[2]//2==8}
    assert list(paths)==[tuple(r[:3]) for r in prior["rows"]]
    if deployed:
        for p in (HERE/"deploy_depth.py",E/"on-policy.c",E/"byte-player.c",old):
            assert locks[p.name]==digest(p)
        assert len(d["outputs"])==len(d["rows"])==512
        words=d["words"]
    else:
        assert d["prior"]==digest(old)
        for name in ("eval.c","tt.c"):
            assert locks[name]==originals()["heracles/engine/"+name]
        for p in (HERE/"branch.h",HERE/"capture.py",OLD/"words.c"):
            assert locks[p.name]==digest(p)
        words=prior["words"]
    parsed=[interpret(w) for w in words]
    assert len(set(words))==len(words)
    record=get(split+"-score.json")
    assert record["source"]==digest(f) and record["policies"]==digest(E/"policies.json")
    assert Path(record["group"]).name in scopes
    model=get("policies.json")
    assert Path(model["group"]).name in scopes
    for p in (OLD/"machines.json",HERE/"budget.py",E/"fronts.json.gz",E/"fit.json.gz"):
        assert model["inputs"][p.name]==digest(p)
    programs=model["programs"]
    teacher=get(OLD/"machines.json")["models"]["action"]
    names=["X","joint"] if deployed else ["X","joint","last","frozen","hit","dense","byte"]
    def run(prog):
        states=[]
        for _,ops in parsed:
            state=1
            for op in ops:
                state=prog["steps"][op][state]
            states.append(state)
        return states
    states={k:run(programs[k]) for k in names if k in ("joint","last","frozen")}
    states["byte"]=run(teacher)
    totals=Counter()
    changes=Counter()
    count=Counter()
    results={k:Counter() for k in names}
    judges={k:[Counter(),Counter()] for k in names}
    net={k:Counter() for k in names}
    work={k:Counter() for k in names}
    details=defaultdict(Counter)
    samples=[[] for _ in range(4)]
    split_vote=0
    for n,(entry,hist) in enumerate(zip(d["rows"],prior["rows"],strict=True)):
        opening,l,j,words_seen,stopped,events=entry
        assert entry[:3]==hist[:3] and j//2==8 and words_seen<1<<20
        b=chess.Board()
        for u in paths[opening,l,j].split():
            b.push_uci(u)
        assert chess.Move.from_uci(hist[3][0]) in b.legal_moves and 0<hist[3][3]<=98304
        if deployed:
            endpoint,q,blank,less,more,it=d["outputs"][n]
            assert chess.Move.from_uci(endpoint[0]) in b.legal_moves and 0<endpoint[3]<=98304
            assert q==blank+words_seen and 0<=less+more<=words_seen
            legal={m.uci() for m in b.legal_moves}
            assert all(v[0]==level and 0<v[2]<=endpoint[3] and unpack(v[3]) in legal for level,v in enumerate(it,1))
            a=hist[3]
            changes.update(queries=q,smaller=less,larger=more,record=a!=endpoint,
                           move=a[0]!=endpoint[0],score=a[1]!=endpoint[1],depth=a[2]!=endpoint[2])
        else:
            endpoint=hist[3]
            multiset=Counter({tuple(row[:4]):row[4] for row in hist[5]})
            assert words_seen==sum(multiset.values())
            assert not Counter(tuple(v[1:5]) for v in events)-multiset
        offset=(2*opening+l+1)*1048576
        wanted=[i for i in range(1,words_seen+1) if permutation(offset+i)%8==0]
        assert wanted==[v[0] for v in events] and len(set(stopped))==len(stopped) and set(stopped)<=set(wanted)
        count[opening]+=len(events)
        totals.update(forks=1,selected=len(events),words=words_seen,interrupted=len(stopped))
        last=0
        for v in events:
            serial,idx,h,r,cap,at,lo,hi,ply,m,beta=v[:11]
            assert last<at<endpoint[3] and 0<=lo<2**32 and 0<=hi<65536
            assert 0<m<65536 and not m&0x8080 and ply>=1 and 1<=cap<=4 and abs(h)<=8000
            last=at
            options=list(zip(v[11::3],v[12::3],v[13::3],strict=True))
            choices,refs=options[:cap+1],options[cap+1:]
            cuts=[sc>=beta for _,sc,_ in choices]
            dispute=len(set(cuts))==2
            assert len(choices)==cap+1 and len(refs)==2*dispute
            totals.update(calls=len(choices),disputed=dispute,full=permutation(offset+serial)%512==0)
            for k,(first,final,charged) in enumerate(options):
                assert charged>0 and (first==final or (0<k<=cap and first>=beta))
            tests=[sc>=beta for _,sc,_ in refs]
            if dispute:
                split_vote+=tests[0]!=tests[1]
            c,ops=parsed[idx]
            def adjust(value):
                return max(0,min(cap,r-math.floor((h+4*value)/2048)))
            a=adjust(0)
            def gain(k):
                return sum((cuts[k]==y)-(cuts[a]==y) for y in tests)//2
            if split=="fit":
                samples[cap-1].append((ops,h,r,[(gain(k),v[2]-choices[a][2]) for k,v in enumerate(choices)]))
            for name in names:
                if name=="X":
                    k=a
                elif name=="dense":
                    k=adjust(c)
                elif name=="byte":
                    k=adjust(teacher["decode"][states[name][idx]])
                elif name=="hit":
                    k=adjust(programs[name]["readout"][cap-1])
                else:
                    k=adjust(programs[name]["readout"][states[name][idx]][cap-1])
                first,_,nodes=choices[k]
                if name==("joint" if deployed else "X"):
                    assert (at+nodes>=98304)==(serial in stopped)
                delta=gain(k)
                if name=="joint" and split!="tune":
                    details[f"{states[name][idx]}/{cap+2}"].update(n=1,net=delta,less=k<a,more=k>a,
                            baseline=choices[a][2],extra=nodes-choices[a][2])
                results[name].update(smaller=k<a,larger=k>a,retries=k>0 and first>=beta,work=nodes,
                                     found=cuts[k] and not cuts[a],lost=cuts[a] and not cuts[k],net=delta)
                net[name][opening]+=delta
                work[name][opening]+=nodes
                for y,test in enumerate(tests):
                    judges[name][y].update(miss=test and not cuts[k],false=not test and cuts[k],
                        fixed=cuts[k]==test!=cuts[a],broken=cuts[k]!=test==cuts[a])
    assert d["stats"]==totals and record["split_vote"]==split_vote and record["disputes"]==totals["disputed"]
    if deployed:
        assert changes==d["changes"]
    else:
        assert prior["nonempty"]==totals["words"]
    assert (record["queries"],record["forks"],record["pairs"])==(sum(count.values()),len(d["rows"]),len(count))
    assert record["table"]=={name:dict(results[name],judges=judges[name]) for name in names}
    if split!="tune":
        assert details==get("detail.json")["cells"][split]
    for k in set(names)-{"joint"}:
        diff=[net["joint"][p]-net[k][p] for p in count]
        extra=[work["joint"][p]-work[k][p] for p in count]
        for metric,want in (("net",interval(diff,list(count.values()),10000)),
                            ("work",interval(extra,[work[k][p] for p in count],100))):
            assert np.allclose(want,record["contrasts"][k][metric],rtol=0,atol=1e-10)
    print(split,dict(totals),dict(changes))
    if split=="fit":
        check_fit(samples,programs,teacher)


def lowering():
    p=get("policies.json")["programs"]["joint"]
    locks=get("compiled.json")
    for f in (HERE/"R18.md",HERE/"compile_depth.py",E/"test-depth.c",E/"joint.patch",
              E/"policies.json",E/"joint.h"):
        assert digest(f)==locks[f.name]
    s=REPLY/"X01-search.c"
    assert digest(s)==locks["search.c"]
    source=apply_exact(s.read_text(),E/"joint.patch")
    assert sha(source.encode())==locks["compact"] and digest(E/"logical.c")==locks["logical"]
    assert source.replace("eligible = row &&","eligible = started && row &&") in (E/"byte-player.c").read_text()
    for file in ("logical.c","on-policy.c"):
        src=(E/file).read_text()
        for symbol,expected in (("number",p["readout"]),("transition",p["steps"])):
            line,=re.findall(r" "+symbol+r"\[\d\]\[4\]=([^;]+);",src)
            assert json.loads(line.replace("{","[").replace("}","]"))==expected
    code=(E/"joint.h").read_text()
    assert code in source and code in (E/"test-depth.c").read_text()
    arrays={k:list(map(int,row.split(","))) for k,row in re.findall(r"(rc_\w+)\[\] = \{([^}]+)\};",code)}
    states=[1,0,2,3]
    for owner in range(72):
        prev,kind=divmod(owner,6)
        a=prev+1+2*(prev>=6)
        b=kind+1+8*(prev<6)
        offset=arrays["rc_first"][a]+arrays["rc_second"][b]
        assert offset==3*owner
        for raw in range(217):
            old=1
            if raw and (raw-1)//3==owner:
                old=(0,2,3)[(raw-1)%3]
            d=(raw-offset)%256
            idx=d if d<4 else 0
            for j in range(4):
                assert arrays["rc_number"][4*j+idx]==p["readout"][old][j]
                assert states[arrays["rc_next"][4*j+idx]]==p["steps"][j][old]
    if "rc_aged" not in arrays:
        assert "memset(cells,0,4096);" in code
    age=arrays.get("rc_aged",[0]*217)
    assert age[0]==0
    for i in range(216):
        expected=states.index(p["steps"][4][(0,2,3)[i%3]])
        assert age[i+1]==(3*(i//3)+expected if expected else 0)
    print("Applied X01 patch, all 72 owners × 217 bytes × 4 readouts, updates and ages")


def guest(scopes):
    disk=get("guest-disk.json")
    keys=disk["inputs"]
    assert get("compiled.json").items()<=keys.items()
    for p in (HERE/"guest.py",STATE/"linked.py",OLD/"byte.json.gz",COST/"prefixes.json",
              COST/"X.json.gz",COST/"reduce.json.gz",COST/"X-disk.json"):
        assert keys[p.name]==digest(p)
    x=get(COST/"linked.json")["X"]
    assert sha(x["manifest"].encode())==get(COST/"X-disk.json")["inputs"]["baseline"]
    m=json.loads(disk["manifest"])
    assert m["source"]=={**json.loads(x["manifest"])["source"],"heracles/engine/search.c":keys["compact"]}
    assert not m["flags"] and disk["flags"]==x["flags"] and "C_FLAGS = -m68000 -O3 " in disk["flags"]
    assert disk["free"]==disk["available"]*disk["block"]==m["free"]>=4096 and disk["disk"]==m["disk"]
    assert disk["size"]==819200 and disk["startup"]=="Heracles" and Path(disk["guarded"]).name in scopes
    assert disk["ram"]==4096 and disk["symbols"]["g_ctx"][1]==0x1c2be+4096
    assert disk["symbols"]["g_eval_tt"][1]==262144
    spec=get(COST/"prefixes.json")
    assert spec["rom"]=="dd908e2b65772a6b1f0c859c24e9a0d3dcde17b1c6a24f4abd8955846d7895e7"
    assert spec["scale"]==.95 and spec["caps"]==[16384,16384,98304]
    old={tuple(row[:3]):row[3].split() for row in get(HERE.parent/"evidence/check.json.gz")}
    openings=[]
    legal=[]
    cmd=[]
    for i,l,j,moves in spec["histories"]:
        b=chess.Board()
        cmd.append("!"+b.fen())
        for n,cap in enumerate(spec["caps"]):
            seq=old[i,l,j+2*n]
            assert j//2==8 and seq==moves[:len(moves)-4+2*n]
            for u in seq[len(b.move_stack):]:
                b.push_uci(u)
                cmd.append("+"+u)
            openings.append(i)
            legal.append({m.uci() for m in b.legal_moves})
            cmd.append("? %d 0"%cap)
    assert openings==[i for i in range(768,1024,16) for _ in range(6)]
    d=get("guest.json.gz")
    assert d["disk"]==digest(E/"guest-disk.json")
    h=d["host"]
    for f in (E/"byte-host.c",HERE.parents[1]/"trials/probe.c"):
        assert h["inputs"][f.name]==digest(f)
    assert h["commands"]==sha(("\n".join(cmd)+"\n").encode())
    assert h["logical"]==sha(("\n".join(h["traces"])+"\n").encode())
    assert "11/11 passed, 16675186 total nodes" in "\n".join(h["perft"])
    assert len(h["traces"])==len(d["images"])==96
    for core,n in (("jit",96),("interp",6)):
        v=d[core]
        assert Path(v["group"]).name in scopes and v["tt"]==2097152 and v["eval_cache"]==262144
        assert len(v["turns"])==len(v["samples"])==n
        for j,(u,s,depth,work,ticks) in enumerate(v["turns"]):
            fields=h["traces"][j].split()
            assert fields[-4:]==list(map(str,(u,s,depth,work)))
            assert u in legal[j] and ticks>0 and 0<work<=spec["caps"][j%3]
            end=0
            for it,token in enumerate(fields[:-4],1):
                k,_,n,m=token.split(":")
                assert int(k)==it and end<=int(n)<=work and unpack(int(m,16)) in legal[j]
                end=int(n)
            heap,slack,image=v["samples"][j]
            buf=b64decode(d["images"][j],validate=True)
            assert heap>=196608 and 16384<=slack<=v["stack"] and sha(buf)==image
            assert len(buf)==4096 and max(buf)<=216
    out=get("guest.json")
    jit=d["jit"]["turns"]
    assert out["source"]==digest(E/"guest.json.gz")
    assert [out[k] for k in ("heap","slack")]==[min(s[i] for s in d["jit"]["samples"]) for i in (0,1)]
    assert out["delta"]==[a[4]-b[4] for a,b in zip(d["interp"]["turns"],jit)]
    for cap in (16384,98304):
        levels=out["budgets"][str(cap)]
        ids=[j for j in range(96) if spec["caps"][j%3]==cap]
        assert [levels[k] for k in ("nodes","ticks")]==[sum(jit[j][i] for j in ids) for i in (3,4)]
        for name in ("X","reduce","byte"):
            ref=get((OLD if name=="byte" else COST)/(name+".json.gz"))
            assert ref["host"]["commands"]==h["commands"]
            a=ref["jit"]["turns"]
            c=levels["contrasts"][name]
            assert c["groups"]==16 and c["moved"]==sum(jit[j][0]!=a[j][0] for j in ids)
            def totals(rows):
                return [sum(rows[j][4] for j in ids if openings[j]==i) for i in range(768,1024,16)]
            x,y=totals(jit),totals(a)
            ci=interval([u-v for u,v in zip(x,y)],y,100)
            assert np.allclose(ci,[c["percent"],*c["ci"]],rtol=0,atol=1e-9)
    print("102 guest submissions, state images, resource limits and paired tick ratios")


def impact(scopes):
    d=get("impact.json.gz")
    assert Path(d["group"]).name in scopes
    assert digest(HERE/"R19.md")=="e7d4c7ead1321ae7e6300eef4251e5e594f685e612720eb705b983348e131a21"
    for f in (HERE/"R19.md",HERE/"single.h",HERE/"continue.c",HERE/"propagate.py",E/"single.c",
              E/"policies.json",E/"check.json.gz",E/"deployed.json.gz"):
        assert digest(f)==d["inputs"][f.name]
    assert (HERE/"single.h").read_text() in (E/"single.c").read_text()
    assert (HERE/"continue.c").read_text() in (E/"single.c").read_text()
    raw=get(OLD/"check.json.gz")
    positions={tuple(r[:3]):r[3] for r in get(HERE.parent/"evidence/check.json.gz")}
    actions=get("policies.json")["programs"]["joint"]
    decoded=[]
    for w in raw["words"]:
        state=1
        for op in interpret(w)[1]:
            state=actions["steps"][op][state]
        decoded.append(actions["readout"][state])
    summary=get("impact.json")
    assert summary["source"]==digest(E/"impact.json.gz")
    counts={k:Counter() for k in ("all","paired","controls","corrected","regressed","split")}
    roots=Counter()
    freq=Counter()
    delta=Counter()
    notes=get("detail.json")
    assert Path(notes["group"]).name in scopes and notes["script"]==digest(HERE/"explain.py")
    assert notes["limiter"]==digest(HERE.parent/"cool.py") and notes["caps"][0]=="12000 20000"
    maximum,period=map(int,notes["caps"][1].split())
    assert 0<maximum<=period
    extra=notes["impact"]
    judges=[Counter(),Counter()]
    cost=defaultdict(Counter)
    candidates=defaultdict(list)
    tape=iter(d["rows"])
    for old,new,row in zip(raw["rows"],get("deployed.json.gz")["outputs"],get("check.json.gz")["rows"],strict=True):
        key=tuple(row[:3])
        assert list(key)==old[:3]
        targets=[]
        pool={}
        for e in row[5]:
            seq,idx,h,r,cap=e[:5]
            a,b=[min(cap,max(0,r-math.floor((h+4*v)/2048))) for v in (0,decoded[idx][cap-1])]
            if a==b:
                continue
            if (e[12+3*a]>=e[10])==(e[12+3*b]>=e[10]):
                pool[seq]=(e,a,b)
            else:
                targets.append((e,a,b))
        if not targets:
            continue
        turn=next(tape)
        assert turn[:5]==[*key,old[3],new[0]]
        b=chess.Board()
        for u in positions[key].split():
            b.push_uci(u)
        root_moves={m.uci() for m in b.legal_moves}
        def validate(e,rec,a,z):
            beta=e[10]
            assert rec[:4]==[e[0],a,z,beta] and len(rec[5])==e[8]+1
            parent=b.copy()
            for u in rec[5][:-1]:
                if u=="0000":
                    assert not parent.is_check()
                parent.push_uci(u)
            assert not parent.is_check()
            q=parent.parse_uci(rec[5][-1])
            assert not q.promotion and not parent.is_capture(q)
            assert q.uci()==unpack(e[9])
            parent.push(q)
            assert board_key(parent)==e[6]+(e[7]<<32)
            parent.pop()
            assert rec[6][2]==old[3]
            for reduction,(child,caller,out) in zip((a,z),rec[6:],strict=True):
                assert out[0] in root_moves and e[5]<out[3]<=98304
                if e[5]+e[13+3*reduction]>=98304:
                    assert child is None and caller is None
                    continue
                assert child==e[11+3*reduction:14+3*reduction]
                if caller:
                    move,score,n,later=caller
                    assert parent.parse_uci(move) and child[2]<=n<=out[3]-e[5] and later>=0
                    if child[1]>=beta:
                        assert later==0 and move==q.uci() and score==child[1] and n==child[2]
                    elif score>=beta:
                        assert later and move!=q.uci()
            change=int(e[12+3*z]>=beta)-int(e[12+3*a]>=beta)
            gain=0 if not change else change*((e[-2]>=beta)+(e[-5]>=beta)-1)
            assert gain==rec[4]
            switched=rec[7][2][0]!=old[3][0]
            x,y=rec[6:]
            complete=bool(x[1] and y[1])
            flips=complete and (x[1][1]>=beta)!=(y[1][1]>=beta)
            if change:
                for k,judge in enumerate((e[-5],e[-2])):
                    name="break" if (judge>=beta)==(change<0) else "fix"
                    judges[k].update({name:1,name+"_parent":flips,name+"_root":switched})
            if complete:
                label={1:"gained",-1:"lost",0:"control"}[change]
                cost[label].update(n=1,child=y[0][2]-x[0][2],parent=y[1][2]-x[1][2],
                                   tail=(y[1][2]-y[0][2])-(x[1][2]-x[0][2]))
                if "0000" not in rec[5]:
                    labels=[label]
                    if change:
                        labels.append({1:"correction",-1:"regression",0:"split"}[gain])
                        if not flips:
                            labels.append("later cutoff")
                    for tag in labels:
                        candidates[tag].append((switched,[*key,e[0]],rec,b.fen()))
            return switched
        def update(name,rec):
            _,_,_,beta,_,_,x,y=rec
            c=counts[name]
            c["n"]+=1
            c["child_stopped"]+=not (x[0] and y[0])
            if x[1] and y[1]:
                c["completed"]+=1
                a,z=x[1][1]>=beta,y[1][1]>=beta
                c["parent_found"]+=z and not a
                c["parent_lost"]+=a and not z
                c["later"]+=bool((a and x[1][3]) or (z and y[1][3]))
            c["record"]+=x[2]!=y[2]
            for i,k in enumerate(("move","score","depth")):
                c[k]+=x[2][i]!=y[2][i]
            c["repeated"]+=x[2][0]!=y[2][0] and y[2][0]==new[0][0]
        choices=set()
        for (e,a,z),(test,control) in zip(targets,turn[5],strict=True):
            switched=validate(e,test,a,z)
            choices.add(test[7][2][0])
            update("all",test)
            update({0:"split",1:"corrected",-1:"regressed"}[test[4]],test)
            option=min(((abs(e[5]-v[5]),seq) for seq,(v,r,t) in pool.items()
                        if (v[4],r,t)==(e[4],a,z)),default=None)
            if option is None:
                assert control is None
            else:
                other,_,_=pool.pop(option[1])
                freq[key[0]]+=1
                delta[key[0]]+=switched-validate(other,control,a,z)
                update("paired",test)
                update("controls",control)
        roots.update(total=1,isolated=bool(choices-{old[3][0]}),deployed=old[3][0]!=new[0][0],
                     repeated=old[3][0]!=new[0][0] and new[0][0] in choices)
    assert next(tape,None) is None
    assert summary["groups"]==len(freq) and summary["roots"]==roots and summary["counts"]==counts
    if len(freq)>1:
        ci=interval([delta[i] for i in freq],list(freq.values()),100)
        assert np.allclose(ci,summary["contrast"],rtol=0,atol=1e-10)
    assert extra["work"]==cost and extra["judges"]==judges
    examples={}
    used=set()
    for tag in ("correction","regression","split","later cutoff","gained","lost","control"):
        rows=[e for e in candidates[tag] if tuple(e[1]) not in used]
        if rows:
            examples[tag]=max(rows,key=lambda e:e[0])
            used.add(tuple(examples[tag][1]))
    assert extra["examples"]=={tag:e[1] for tag,e in examples.items()}
    assert extra["pgn"]==digest(HERE/"replies.pgn")
    with (HERE/"replies.pgn").open() as stream:
        while game:=chess.pgn.read_game(stream):
            tag=game.headers["Event"].removeprefix("R19 ")
            _,key,rec,fen=examples.pop(tag)
            assert not game.errors and game.board().fen()==fen
            assert list(map(int,game.headers["Round"].split("/")))==key
            assert [m.uci() for m in game.mainline_moves()]==rec[5]
            moves={n.move.uci() for n in game.end().parent.variations}
            assert moves=={rec[5][-1]}|{c[1][0] for c in rec[6:] if c[1][1]>=rec[3]}
    assert not examples
    print("Isolated child and parent effects, legal paths, greedy matching and root submissions",dict(roots))


if __name__=="__main__":
    scopes=inventory()
    lowering()
    guest(scopes)
    impact(scopes)
    for split in ("tune","check","deployed","fit"):
        replay(split,scopes)
