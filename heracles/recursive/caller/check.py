"""Independent R20–23 evidence reader. Requires only chess, NumPy and SciPy.

Reuse the sealed R17 audit's chess and DP routines, never the collector,
program generator, training code, trial decoder or scorer.
"""
from base64 import b64decode
from collections import Counter
from functools import lru_cache
from itertools import product
from pathlib import Path
import json
import re
import statistics
import sys

import chess
import chess.pgn
import numpy as np

HERE=Path(__file__).resolve().parent
E=HERE/"evidence"
ROOT=HERE.parent
DEPTH=ROOT/"depth"
D=DEPTH/"evidence"
OLD=ROOT/"state/evidence"
sys.path.insert(0,str(DEPTH))
from verify_depth import (OPTIONS, board_key, digest, get, interpret, interval,
                          optimize, permutation, sha, unpack)

assert __debug__
PLANS=("094596b5fb9fbf9d836368ec51ced0c35f50368a527c55b76a8d538f84691e4a",
       "cb1de60286718ed4e54d774d9fb5a286f95b5120b1e73b2db59a26e1a32683dc",
       "8759f42669a0a92fde49d049996069abda5350d3a91bc84721c24bb6ef2eb318",
       "d32c94d5ee91dc1d60425bf1df17480f6d006424e0853af54bcb13db26cd9b58")
NAMES=("child_net","parent_net","child_work","suffix_work")
FAMILIES=("curve","seen","history","state","K","HS","HK")


def inventory():
    assert digest(DEPTH/"SHA256SUMS")=="95817da9f8324b881be3b1a7382495af2887fcd2758466f4cfa1b90c007d4873"
    for i,h in enumerate(PLANS,20):
        assert digest(HERE/f"R{i}.md")==h
    for base in (DEPTH,HERE):
        seen=set()
        for line in (base/"SHA256SUMS").read_text().splitlines():
            h,f=line.split("  ",1)
            assert f not in seen
            seen.add(f)
            if base==HERE or (base/f).is_file():
                assert digest(base/f)==h,f
    assert {p.name for p in E.iterdir()}=={f[9:] for f in seen if f.startswith("evidence/")}
    print(len(seen),"hashes")
    scopes=set()
    temps=[]
    pauses=0
    for log in E.glob("thermal-*.tsv"):
        scopes.add("heracles-recursive-job-"+log.stem.split("-")[1]+".scope")
        running=False
        streak=0
        for line in log.read_text().splitlines():
            _,t,state=line.split()
            if t=="None":
                assert state=="missing"
                running=False
                streak=0
                continue
            x=int(t)
            temps.append(x)
            if x>=80000:
                pauses+=running
                running=False
            streak=streak+1 if x<=77000 else 0
            running=running or streak>=4
            assert state==("running" if running else "cooling")
    print(len(temps),"readings",pauses,"hot pauses",sum(t>=80000 for t in temps),"held",
          round(statistics.mean(temps)/1000,2),max(temps)/1000,"C")
    return scopes


def check_locks(obj,scopes,files):
    assert Path(obj["group"]).name in scopes
    common=(HERE/"paths.py",HERE/"guard.py",HERE/"R20.md",DEPTH/"SHA256SUMS",
            DEPTH/"depth_io.py",ROOT/"cool.py")
    for p in (*common,*files):
        assert obj["inputs"][p.name]==digest(p),p
    if "caps" in obj["inputs"]:
        assert digest(HERE/"limit.py")==obj["inputs"]["limit.py"]
        worker,shared=obj["inputs"]["caps"]
        assert worker=="7000 20000"
        q,p=map(int,shared.split())
        assert 0<q<=p


def census(text,offset):
    """Rebuild the pre-outcome slot choice from all visited caller masks."""
    raw=iter(b64decode(text,validate=True))
    def integer(first):
        shift=0
        v=0
        while first>=128:
            v+=(first-128)<<shift
            first=next(raw)
            shift+=7
        assert first or not shift
        return v+(first<<shift)
    start=-1
    wanted=[]
    n=hit=maximum=calls=0
    for byte in raw:
        gap=integer(byte)
        assert gap
        start+=gap
        bits=integer(next(raw))
        size=bits.bit_length()-1
        assert 0<=start<98304 and 1<=size<=256
        n+=size
        hit+=bits.bit_count()-1
        calls+=1
        maximum=max(size,maximum)
        h=permutation(offset^start^0xc01dcafe)
        pos=1+h%64
        if pos==64:
            pos+=h//16777216
        if pos<=size:
            wanted.append((start,pos,(bits>>(size-pos))&1,h//64%64==0))
    return wanted,n,hit,calls,maximum


def check_path(board,e):
    b=board.copy(stack=False)
    path=e[15]
    assert len(path)==e[11]+1 and path[-1]==e[12]
    for x in path[:-1]:
        if x==0:
            assert not b.is_check()
        b.push_uci(unpack(x))
    assert not b.is_check()
    legal={m.uci() for m in b.legal_moves}
    assert all(unpack(v[3]) in legal for v in e[18])
    m=b.parse_uci(unpack(path[-1]))
    assert not b.is_capture(m) and not m.promotion
    b.push(m)
    assert board_key(b)==e[9]+65536**2*e[10]


def check_examples(rows,boards):
    chosen={}
    for row,(_,board,_,_) in zip(rows,boards,strict=True):
        for e in row[-1]:
            if e[17]<2 or not e[15] or not all(e[15]):
                continue
            j=min(e[7],max(0,e[6]-(e[5]>>11)))
            a=e[18][j]
            for k,b in enumerate(e[18]):
                x=(a[1]>=e[13])!=(b[1]>=e[13])
                y=(a[4]>=e[13])!=(b[4]>=e[13])
                if x and y:
                    label="reversal" if (a[2]<b[2] and a[5]>b[5]) or (a[2]>b[2] and a[5]<b[5]) else "transmitted"
                elif x or y:
                    label="masked" if x else "indirect"
                else:
                    continue
                if label not in chosen:
                    chosen[label]=([*row[:3],e[0],k],board,e,j)
                    break
    with (HERE/"callers.pgn").open() as stream:
        for label,(key,board,e,j) in chosen.items():
            g=chess.pgn.read_game(stream)
            assert not g.errors and g.headers["Event"]=="R20 "+label
            assert list(map(int,g.headers["Round"].split("/")))==key
            assert g.board().fen()==board.fen() and [m.uci() for m in g.mainline_moves()]==list(map(unpack,e[15]))
            text=g.end().comment
            for k in (j,key[-1]):
                _,final,work,_,score,total,_=e[18][k]
                assert f"reduction {k}:" in text and f"{final} in {work} counts; caller {score}" in text
                assert f"{total} counts from the test." in text
        assert chess.pgn.read_game(stream) is None
    print("Verified PGN cases:",list(chosen))


def read(split,scopes,joint):
    f=E/(split+".json.gz")
    data=get(f)
    check_locks(data,scopes,(HERE/"trial.h",HERE/"twice.h",HERE/"collect.py",D/"depth.c",E/"caller.c"))
    assert digest(D/f.name)==data["prior"] and digest(OLD/f.name)==data["history"]
    old=get(OLD/f.name)
    hist=get(D/f.name)
    root={tuple(r[:3]):r[3] for r in get(ROOT/"evidence"/f.name) if r[2]//2==8}
    assert list(root)==[tuple(r[:3]) for r in data["rows"]]
    @lru_cache(maxsize=None)
    def state(idx):
        s=1
        if idx>=0:
            for op in interpret(old["words"][idx])[1]:
                s=joint["steps"][op][s]
        return s
    totals=Counter()
    boards=[]
    records=[]
    for leg,(row,prior,d) in enumerate(zip(data["rows"],old["rows"],hist["rows"],strict=True)):
        i,l,j,coded,samples=row
        assert row[:3]==prior[:3]==d[:3]
        b=chess.Board()
        for u in root[i,l,j].split():
            b.push_uci(u)
        assert chess.Move.from_uci(prior[3][0]) in b.legal_moves
        boards.append((row[:3],b,prior[3],prior[4]+d[3]))
        key=(2*i+l+1)*1048576
        wanted,n,hits,calls,width=census(coded,key)
        assert n==prior[4]+d[3] and hits==d[3]
        totals.update(forks=1,queries=n,nonempty=hits,callers=calls,selected=len(wanted))
        totals["max_slot"]=max(totals["max_slot"],width)
        available={tuple(r[:4]):r[-1] for r in prior[5]}
        refs={r[0]:r for r in d[-1]}
        last=previous=last_at=0
        for e in sorted(samples,key=lambda e:e[8]):
            assert last<e[2]<=n and last_at<e[8]<prior[3][3]
            last,last_at=e[2],e[8]
            if e[3]:
                assert previous<e[3]<=min(e[2],hits)
                previous=e[3]
        for (start,pos,hit,full),e in zip(wanted,samples,strict=True):
            a,p,q,num,idx,h,r,cap,at,lo,hi,ply,m,beta,legal,path,depth,done,opts,child,parent=e
            assert (a,p,int(num>0),bool(path))==(start,pos,hit,full)
            assert a<at and p<=q and 0<ply and p+2<=legal and 0<=lo<2**32 and 0<=hi<65536
            assert 1<=cap<=4 and depth in (cap+2,cap+3) and len(opts)==cap+1
            assert abs(h)<=8000 and 0<m<65536 and not (m&0x8080)
            if full:
                check_path(b,e)
            if hit:
                assert idx>=0 and available[idx,h,r,cap]>0
                available[idx,h,r,cap]-=1
            else:
                assert idx==-1
            for k,(initial,final,work,move,score,suffix,more) in enumerate(opts):
                assert (initial==final or (k and initial>=beta)) and 0<work<=suffix
                assert more>=0 and 0<move<65536 and score>=final
                if final>=beta:
                    assert (move,score,suffix,more)==(m,final,work,0)
                elif score>=beta:
                    assert more and move!=m
                assert bool(more)==(work<suffix)
            base=min(cap,max(0,r-h//2048))
            assert done==int(at+opts[base][2]<98304)+int(at+opts[base][5]<98304)
            for col,judge in ((1,child),(4,parent)):
                assert len(judge)==4*(len({x[col]>=beta for x in opts})==2)
                assert all(work>0 for work in judge[1::2])
            totals.update(hit=hit,full=full,actions=len(opts),child_vote=bool(child),
                          parent_vote=bool(parent),both=bool(child and parent),child_stop=done==0,
                          parent_stop=done!=2)
            if num and permutation(key+num)%8==0:
                v=refs[num]
                assert v[:11]==e[3:14]
                assert v[11:]==[x for z in opts for x in z[:3]]+[
                    x for score,nodes in zip(child[::2],child[1::2]) for x in (score,score,nodes)]
                totals.update(overlap=1)
            records.append((leg,1 if pos<64 else 256,hit,h,r,cap,at,beta,state(idx),opts,child,parent))
    assert totals==data["stats"] and totals["nonempty"]==old["nonempty"] and totals["queries"]==old["total"]
    print(split,dict(totals),flush=True)
    if split=="check":
        check_examples(data["rows"],boards)
    return records,boards


def join(h,x,masks):
    return ((masks[0]//(2**h))%2)*2+(masks[1]//(2**x))%2


def address(family,masks,hit,h,s,k):
    if family in ("HS","HK"):
        return join(h,s if family=="HS" else k,masks)
    return {"curve":0*h,"seen":hit,"history":h,"state":s,"K":k}[family]


def fit_check(models,cells):
    assert sha(cells.astype("<i8").tobytes())==models["cells"]
    masks=list(product(range(2,16,2),repeat=2))
    results={}
    for task in ("CC","CS","PS"):
        for family in FAMILIES if task=="PS" else FAMILIES[:4]:
            n={"curve":1,"seen":2}.get(family,4)
            wires=[]
            for mask in masks if family in ("HS","HK") else [()]:
                buf=np.zeros((n,4,2,33),dtype=np.int64)
                for idx,group in enumerate(product(range(2),range(4),range(4),range(4))):
                    dst=address(family,mask,*group)
                    buf[dst,:,0]+=cells[idx,:,1 if task=="PS" else 0]
                    buf[dst,:,1]+=cells[idx,:,2 if task=="CC" else 3]
                g,w,seq,width=optimize(buf)
                wires.append([g,w,list(mask),seq,width])
            name=task+"-"+family
            assert wires==models["menu"][name]
            g,w,m,seq,width=max(wires,key=lambda x:(x[0],-x[1]))
            results[name]=dict(family=family,masks=m,net=g,extra=w,width=width,
                               readout=OPTIONS[seq].reshape(n,4).tolist())
    assert models["programs"]==results and set(models["menu"])==set(results)
    print(sum(map(len,models["menu"].values())),"exact optima, including all wire and decoder ties")


def compare(actual,x,y,scale=100):
    expected=interval(list(map(int,x)),list(map(int,y)),scale)
    assert np.allclose(actual,expected,rtol=1e-11,atol=1e-9),(actual,expected)


def verify_scores(split,records,boards,models,joint,scopes):
    out=get(E/(split+"-score.json"))
    assert out["source"]==digest(E/(split+".json.gz")) and out["models"]==digest(E/"models.json")
    assert Path(out["group"]).name in scopes
    leg,w,hit,h,r,cap,at,beta,s=np.asarray([e[:9] for e in records],dtype=np.int64).T
    openings,group=np.unique([b[0][0] for b in boards],return_inverse=True)
    assert out["pairs"]==len(openings) and out["weight"]==w.sum()
    history=np.select([h<0,h==0,h<144],[0,1,2],3)
    reduce=lambda v: np.minimum(cap,np.maximum(0,r-np.floor_divide(h+4*v,2048)))
    base=reduce(0)
    k=np.minimum(base,3)
    t=np.arange(len(records))
    # Columns: score before/after the retry, child work, parent score, suffix work.
    a=np.zeros((len(t),5,5),dtype=np.int64)
    yes=np.zeros((2,2,len(t)),dtype=bool)
    for i,(*_,opts,child,parent) in enumerate(records):
        for j,(pre,post,n,_,score,total,_) in enumerate(opts):
            a[i,j]=pre,post,n,score,total
        for side,ref in enumerate((child,parent)):
            if ref:
                yes[side,:,i]=(ref[0]>=beta[i],ref[2]>=beta[i])
    old=a[t,base]
    def outcomes(action):
        choice=a[t,action]
        v=np.empty((4,len(t)),dtype=np.int64)
        for j,col in enumerate((1,3)):
            change=(choice[:,col]>=beta).astype(int)-(old[:,col]>=beta)
            v[j]=change*(yes[j].sum(0)-1)
            v[j+2]=choice[:,col+1]-old[:,col+1]
        return v*w
    if split=="fit":
        # Scatter directly by the mixed-radix address; no prefix pruning or BLAS.
        cells=np.zeros((128,4,4,33),dtype=np.int64)
        slot=64*hit+16*history+4*s+k
        for i,z in enumerate(OPTIONS):
            values=outcomes(reduce(int(z)))
            np.add.at(cells[:,:,:,i],(slot,cap-1),values.T)
        fit_check(models,cells)
    counts=np.bincount(group[leg],weights=w,minlength=len(openings))
    group_sum={}
    roots={}
    stop=None
    if split=="check":
        tape=get(E/"roots.json.gz")
        traces=[row[3][0][0][-1] for row in tape["rows"]]
        stop=np.array([t[-1][2] if t else 0 for t in traces])
        common={}
    for name,p in {"X":None,"R17":joint,**models["programs"]}.items():
        if name=="X":
            action=base
        else:
            addr=s if name=="R17" else address(p["family"],p["masks"],hit,history,s,k)
            action=reduce(np.asarray(p["readout"])[addr,cap-1])
        results=outcomes(action)
        data=a[t,action]
        def count(x):
            return int(x@w)
        summary=dict(less=count(action<base),more=count(action>base),
                     retries=count((action!=0)&(data[:,0]>=beta)))
        switched=[]
        for side,(label,col) in enumerate((("child",1),("parent",3))):
            was=old[:,col]>=beta
            now=data[:,col]>=beta
            diff=was!=now
            switched.append(diff)
            votes=[[count((now==ref)&diff),count((was==ref)&diff)] for ref in yes[side]]
            summary[label]=dict(votes=votes,found=count(now&diff),lost=count(was&diff))
        summary["both"]=count(switched[0]&switched[1])
        summary.update(zip(NAMES,map(int,results.sum(1))))
        summary["child_work"]=count(data[:,2])
        summary["suffix_work"]=count(data[:,4])
        assert summary==out["table"][name],(name,summary)
        for key,field in (("seen",hit),("depth",cap+2)):
            details=[]
            for x in sorted(set(field)):
                mask=field==x
                details.append([x,count(mask),*results[:,mask].sum(1)])
            assert details==out["detail"][name][key]
        if stop is not None:
            mask=at<stop[leg]
            assert np.all(at[mask]+old[mask,4]<=stop[leg[mask]])
            totals=np.zeros((len(boards),2),dtype=np.int64)
            np.add.at(totals,leg[mask],results[2:,mask].T*64)
            roots[name]=totals
            if name in tape["arms"][3:]:
                i=tape["arms"].index(name)
                end=[]
                for trace,row in zip(traces,tape["rows"]):
                    level=min(len(trace),len(row[3][i][0][-1]))
                    end.append(trace[level-1][2] if level else 0)
                chosen=at<np.array(end)[leg]
                assert np.all(at[chosen]+old[chosen,4]<=np.array(end)[leg[chosen]])
                totals=np.zeros_like(totals)
                np.add.at(totals,leg[chosen],results[2:,chosen].T*64)
                common[name]=int(chosen.sum()),totals
        results[2:]+=old[:,(2,4)].T*w
        buf=np.zeros((len(openings),4),dtype=np.int64)
        np.add.at(buf,group[leg],results.T)
        group_sum[name]=buf.T
    assert set(group_sum)==set(out["table"])==set(out["detail"])
    required={name+"/X" for name in group_sum if name!="X"}
    for family in FAMILIES[:4]:
        required.update([f"CS-{family}/CC-{family}",f"PS-{family}/CS-{family}"])
    for task in ("CS","PS"):
        required.update(f"{task}-state/{task}-{f}" for f in ("curve","history","seen"))
    for name,base in (("HS","state"),("HK","K")):
        required.update(f"PS-{name}/PS-{f}" for f in ("curve","history",base))
    assert set(out["contrasts"])==required|{"PS-HS/PS-HK"}
    for contrast,stats in out["contrasts"].items():
        x,y=(group_sum[k] for k in contrast.split("/"))
        for j,key in enumerate(NAMES):
            compare(stats[key],x[j]-y[j],counts if j<2 else y[j],10000 if j<2 else 100)
    if stop is not None:
        assert get(E/"roots.json")["used"]==int(mask.sum())
        check_reverse(tape,boards,common,scopes)
    print(split,len(group_sum),"profiles,",len(out["contrasts"]),"paired contrasts")
    return roots


def check_tables(arms,programs,joint):
    src=(E/"whole.c").read_text()
    assert (HERE/"match.h").read_text() in src and (HERE/"whole.h").read_text() in src
    def array(name):
        line,=re.findall(r" "+name+r"(?:\[\w*\])+\s*=\s*(\{[^;]+\});",src)
        return json.loads(line.replace("{","[").replace("}","]"))
    assert array("transition")==joint["steps"] and joint["steps"][4]==[1]*4
    assert "memset(cells,0,4096);" in src
    first,second,decode,update=map(array,("rc_first","rc_second","rc_number","rc_next"))
    assert decode==[1,0,2,3]
    keys=set()
    for x in (*range(1,7),*range(9,15)):
        for y in range(1,7):
            key=first[x]+second[y+8*(x<8)]
            keys.add(key)
            for cell in range(217):
                delta=(cell-key)%256
                offset=delta if delta<4 else 0
                state=decode[cell-key] if key<cell<=key+3 else 1
                assert decode[offset]==state
                for letter in range(4):
                    assert decode[update[4*letter+offset]]==joint["steps"][letter][state]
    assert keys==set(range(0,216,3))
    kinds,left,right,values,expanded=map(array,("kind","left","right","readout","expanded"))
    for i,arm in enumerate(arms):
        p=programs.get(arm,dict(family="curve",masks=[],readout=[[0]*4]))
        assert kinds[i]==("curve","history","state","HS","HK").index(p["family"])
        assert [left[i],right[i]]==(p["masks"] or [0,0]) and values[i]==p["readout"]
        assert len(expanded[i])==256
        for h,s,k,d in product(range(4),repeat=4):
            j=address(p["family"],p["masks"],0,h,s,k)
            assert expanded[i][64*h+16*s+4*k+d]==values[i][j][d]


def check_roots(boards,proj,programs,joint,scopes):
    f=E/"roots.json.gz"
    raw=get(f)
    out=get(E/"roots.json")
    assert Path(out["group"]).name in scopes and out["source"]==digest(f)
    check_locks(raw,scopes,(HERE/"R22.md",HERE/"whole.py",HERE/"match.h",HERE/"whole.h",
                            E/"models.json",E/"check.json.gz",E/"whole.c"))
    assert raw["inputs"]["search.c"]==digest(ROOT/"reply/evidence/X01-search.c")
    arms=raw["arms"]
    assert arms==["X","minus","plus","CC-curve","CS-curve","CS-history","CS-state",
                  "PS-curve","PS-history","PS-HS","PS-HK"]
    check_tables(arms,programs,joint)
    table={name:Counter() for name in arms}
    moves={name:[] for name in arms}
    counts={name:[] for name in arms}
    assert len(boards)==512
    for (key,b,prior,n),row in zip(boards,raw["rows"],strict=True):
        assert row[:3]==key and len(row[3])==len(arms)
        legal={m.uci() for m in b.legal_moves}
        target=prior[2]
        assert target and row[3][0][0][:5]==[*prior,n]
        forced=len(legal)==1
        assert forced==(prior[3]==1)
        for name,visits in zip(arms,row[3],strict=True):
            new=visits[0]
            assert len(visits)==1+int(new[2]<target)
            for j,(move,score,depth,nodes,q,less,more,trace) in enumerate(visits):
                limit=393216 if j else {"minus":90112,"plus":106496}.get(name,98304)
                assert move in legal and 0<nodes<=limit
                if forced:
                    assert not trace and new==[*prior,0,0,0,[]]
                else:
                    assert depth==len(trace)
                assert 0<=less+more<=q<=nodes
                if name in ("X","minus","plus"):
                    assert not less and not more
                end=0
                for level,(d,sc,work,m) in enumerate(trace,1):
                    assert d==level and end<work<=nodes and unpack(m) in legal
                    end=work
                if j:
                    assert depth<=target and trace[:len(new[-1])]==new[-1]
                    if depth<target and nodes<limit:
                        assert abs(score)>30000
            moves[name].append(new[0])
            missed=forced or depth<target
            counts[name].append(0 if missed else trace[target-1][2])
            table[name].update(move=prior[0]!=new[0],score=prior[1]!=new[1],depth=prior[2]!=new[2],
                 shallower=new[2]<target,deeper=new[2]>target,iterations=len(new[-1]),queries=new[4],
                 less=new[5],more=new[6],extra=len(visits)-1,missing=missed,
                 cap_hit=nodes==393216,forced=forced,mate_stop=not forced and missed and nodes<393216)
    assert table==out["table"]
    required={a+"/X" for a in arms[1:]}|{"CS-curve/CC-curve","PS-curve/CC-curve","PS-curve/CS-curve",
                "CS-state/CS-curve","CS-state/CS-history","PS-HS/PS-HK"}
    assert set(out["contrasts"])==required
    for label,test in out["contrasts"].items():
        a,b=label.split("/")
        assert test["moves"]==sum(x!=y for x,y in zip(moves[a],moves[b]))
        valid=[i for i,(x,y) in enumerate(zip(counts[a],counts[b])) if x and y]
        def aggregate(seq):
            v=Counter()
            for i in valid:
                v[boards[i][0][0]]+=int(seq[i])
            return np.array(list(v.values()))
        x,y=aggregate(counts[a]),aggregate(counts[b])
        assert len(valid)==test["available"] and len(y)==test["groups"]
        assert test["counts"]==[x.sum(),y.sum()]
        compare(test["actual"],x-y,y)
        if a in programs and b=="X":
            for j,kind in enumerate(("child","suffix")):
                estimate=aggregate(proj[a][:,j])
                compare(test[kind],estimate,y)
                compare(test["residual"][j],x-y-estimate,y)
    print("All warm submissions, completed iterations, work projections and count contrasts")


def check_reverse(tape,boards,common,scopes):
    src=E/"reverse.json.gz"
    d=get(src)
    out=get(E/"reverse.json")
    assert out["source"]==digest(src) and Path(out["group"]).name in scopes
    check_locks(d,scopes,(HERE/"R23.md",HERE/"whole.h",HERE/"reverse.py",
                           E/"roots.json.gz",E/"models.json",E/"check.json.gz",E/"reverse.c"))
    original=ROOT/"reply/evidence/X01-search.c"
    assert digest(original)==d["inputs"]["search.c"]
    assert original.read_text() in (E/"reverse.c").read_text()
    extra=iter(d["rows"])
    names=tape["arms"][3:]
    rows={name:[] for name in names}
    for pos,((key,b,prior,n),row) in enumerate(zip(boards,tape["rows"],strict=True)):
        visits=row[3]
        x=visits[0][0]
        xl=x[-1]
        if not xl:
            assert len(list(b.legal_moves))==1
            continue
        maximum=max(len(t[0][-1]) for t in visits[3:])
        if maximum>len(xl):
            v=next(extra)
            assert v[:4]==[*key,maximum]
            u,s,depth,work,xl=v[4:]
            legal={m.uci() for m in b.legal_moves}
            assert u in legal and len(xl)==depth<=maximum and 0<work<=393216
            assert depth==maximum or work==393216 or abs(s)>30000
            prev=0
            for j,(level,_,at,m) in enumerate(xl,1):
                assert level==j and unpack(m) in legal and prev<at<=work
                prev=at
            for runs in visits[:3]:
                for visit in runs:
                    for a,z in zip(xl,visit[-1]):
                        assert a==z
        for name,arm in zip(names,visits[3:],strict=True):
            a=arm[0]
            ax,xx=len(a[-1]),len(x[-1])
            # Index by recorded iteration labels, independently of the scorer.
            X={v[0]:v[2] for v in xl}
            A={v[0]:v[2] for v in arm[-1][-1]}
            at_x=A.get(xx),X[xx]
            at_a=A[ax],X.get(ax)
            shallow=at_x if xx<=ax else at_a
            assert all(shallow) and max(shallow)<98304
            pair={}
            if all(at_x) and all(at_a):
                pair.update(X=at_x,A=at_a,pooled=tuple(a+b for a,b in zip(at_x,at_a)))
            pair["common"]=shallow
            for level in (8,10,12):
                if (level<=ax or a[3]==98304) and (level<=xx or x[3]==98304):
                    pair[str(level)]=min(98304,A.get(level,98304)),min(98304,X.get(level,98304))
            rows[name].append((key[0],pos,pair))
    assert next(extra,None) is None and set(out["table"])==set(names)
    for name,cases in rows.items():
        for kind in ("X","A","pooled","common","8","10","12"):
            stat=out["table"][name][kind]
            samples=[(i,pos,row[kind]) for i,pos,row in cases if kind in row]
            ids=sorted({v[0] for v in samples})
            def grouped(f):
                tally=Counter()
                for i,pos,pair in samples:
                    tally[i]+=int(f(pos,pair))
                return np.array([tally[k] for k in ids])
            a=grouped(lambda i,v:v[0])
            x=grouped(lambda i,v:v[1])
            assert (stat["legs"],stat["groups"])==(len(samples),len(ids))
            assert stat["counts"]==[a.sum(),x.sum()]
            compare(stat["actual"],a-x,x)
            if kind.isdigit():
                assert stat["capped"]==[sum(p[j]==98304 for _,_,p in samples) for j in (0,1)]
            if kind=="common":
                count,delta=common[name]
                assert stat["used"]==count
                for j in (0,1):
                    projected=grouped(lambda pos,v:delta[pos,j])
                    compare(stat["projected"][j],projected,x)
                    compare(stat["residual"][j],a-x-projected,x)
    print(len(d["rows"]),"reverse traces and all reciprocal, common and restricted comparisons")


def check_sources():
    caller=(E/"caller.c").read_text()
    prior=(D/"depth.c").read_text()
    # The cache code and the state journal must be exactly the sealed R17
    # implementation. The new intervention starts after its permutation.
    marker="typedef struct {\n    unsigned serial, at, work;"
    assert caller.replace("if (active!=2) write_word(","if (!probing) write_word(").startswith(
        prior[:prior.index(marker)])
    branch=(DEPTH/"branch.h").read_text().split(marker)[0]
    assert branch in caller
    assert (HERE/"trial.h").read_text() in caller
    assert (HERE/"twice.h").read_text() in caller


if __name__=="__main__":
    scopes=inventory()
    model=get(E/"models.json")
    check_locks(model,scopes,(HERE/"fit.py",HERE/"R21.md",E/"fit.json.gz",DEPTH/"budget.py",D/"policies.json"))
    joint=get(D/"policies.json")["programs"]["joint"]
    check_sources()
    for split in ("check","tune","fit"):
        records,boards=read(split,scopes,joint)
        proj=verify_scores(split,records,boards,model,joint,scopes)
        if split=="check":
            check_roots(boards,proj,model["programs"],joint,scopes)
        del records
