"""Read-only independent audit. No imports from the lab or fitted programs."""
from collections import Counter
from itertools import combinations, combinations_with_replacement
from pathlib import Path
from statistics import mean
import gzip
import hashlib
import json
import math
import re

import chess
import chess.pgn
import numpy as np
from scipy.stats import t

HERE=Path(__file__).resolve().parent
OUT=HERE/"evidence"
assert __debug__


def get(name):
    p=OUT/name
    return json.loads(gzip.decompress(p.read_bytes()) if name.endswith(".gz") else p.read_bytes())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def apply_exact(source,patch):
    """Read a single-file unified diff in memory. No offsets or fuzzy matching."""
    before=source.splitlines(True)
    after=[]
    pos=0
    lines=iter(patch.read_text().splitlines(True))
    assert next(lines).startswith("--- a/") and next(lines).startswith("+++ b/")
    for header in lines:
        m=re.fullmatch(r"@@ -(\d+),(\d+) \+(\d+),(\d+) @@\n",header)
        start,n,dest,k=map(int,m.groups())
        assert pos<=start-1
        after.extend(before[pos:start-1])
        pos=start-1
        assert len(after)==dest-1
        while n or k:
            line=next(lines)
            assert line[0] in " +-"
            if line[0]!="+":
                assert n>0 and before[pos]==line[1:]
                n-=1
                pos+=1
            if line[0]!="-":
                assert k>0
                k-=1
                after.append(line[1:])
    return "".join(after+before[pos:])


def pins(locks):
    for f,h in locks.items():
        candidates=[HERE/f,OUT/f,HERE.parent/f,HERE.parent.parent/"discovery"/f]
        if f=="SHA256SUMS":
            candidates=[HERE.parent/"control"/f]
        if f=="search.c":
            candidates=[OUT/"X01-search.c"]
        if f in ("games.jsonl.gz","stops.json","manifest.json","collect"):
            # External inputs and generated artifacts of the original lab.
            continue
        assert any(p.is_file() and sha(p)==h for p in candidates),f


def files():
    assert sha(HERE.parent/"control/SHA256SUMS")=="dc718b8bad884568896ccc1eddf09b8a655fc1099468f532bb78b7187ea9db2f"
    assert sha(HERE.parent/"SHA256SUMS")=="abefd40892eea9dd07d4772d664ec7df83f3f22375286f2a61cdc2416ffa45b5"
    for i,line in enumerate((HERE/"SHA256SUMS").read_text().splitlines(),1):
        h,s=line.split("  ",1)
        assert sha(HERE/s)==h,s
    assert sha(OUT/"build.json")=="cc78f53a18c1bf2ed411c6b589227c5f041212b00e4df6a724ce06850cb46122"
    pins(get("programs.json")["inputs"])
    pins(get("build.json")["inputs"])
    src=(OUT/"X01-search.c").read_text()
    bounds=get("bounds.json.gz")
    pins(bounds["inputs"])
    for k,p in get("build.json")["arms"].items():
        if k=="X":
            assert sha(OUT/"X01-search.c")==p["source"]
            continue
        patch=OUT/f"{k}.patch"
        assert sha(patch)==p["patch"]
        edited=apply_exact(src,patch)
        assert hashlib.sha256(edited.encode()).hexdigest()==p["source"]
        if k in bounds["arms"]:
            files=bounds["arms"][k]["files"]
            extra=OUT/f"bounded-{k}.patch"
            assert sha(extra)==files[extra.name]
            result=apply_exact(edited,extra)
            assert hashlib.sha256(result.encode()).hexdigest()==files[f"bounded-{k}.c"]
    print(i,"hashes; exact application of 12 policy and two incremental diffs")


def requests():
    responses={}
    mapping=get("menu.json")["maps"]
    descriptions={}
    for group in ("writers","writers-transport","routes"):
        plan=get(f"{group}/plan.json")
        pins(plan["files"])
        for k,job in plan["jobs"].items():
            r=get(f"{group}/{k}.json")
            body=dict(model=plan["models"][job["arm"]])
            if job["arm"] in ("D","G2"):
                body.update(input=[dict(type="text",text=job["text"])],questions=[
                    dict(name="pick",type="choice",instructions=job["instruction"],
                         choices=[dict(value=x) for x in job["choices"]])])
                assert r["text"]==r["answer"]["choice"]
            else:
                body["prompt"]=job["text"]
                if "choices" in job:
                    body["prompt"]+="\n"+job["instruction"]+"\nReturn only one of: "+", ".join(job["choices"])
            raw=json.dumps(body,ensure_ascii=False).encode()
            assert hashlib.sha256(raw).hexdigest()==r["request_sha"] and len(raw)==r["input_bytes"]
            if group=="routes":
                ids=mapping[int(k[-1])]
                assert job["choices"]==list(ids)
                for line in job["text"].splitlines()[-len(ids):]:
                    key,text=line.split(" ",1)
                    assert descriptions.setdefault(ids[key],text)==text
                responses[k]=ids[r["text"]]
            elif group=="writers-transport":
                assert "error" in responses[k] and responses[k]["request_sha"]==r["request_sha"]
                responses[k]=r
            else:
                responses[k]=r
    for k in ("L","S"):
        assert json.loads(responses.pop(k)["text"])["features"]==get("programs.json")["menu"][k]["features"]
    assert set(mapping[0].values())==set(mapping[1].values())==set(descriptions)
    assert all(mapping[0][k]!=mapping[1][k] for k in mapping[0])
    fold=get("fold-scores.json")["stats"]
    tune=get("tune-scores.json")["stats"]
    assert max(descriptions,key=lambda k:fold[k]["pay"])==get("menu.json")["fold"]
    for k,s in descriptions.items():
        a,b=fold[k],tune[k]
        f=",".join(get("programs.json")["menu"][k].get("features",["-"]))
        assert s.split()[1:]==[f,f'{a["pay"]:.6f}',f'{b["pay"]:.6f}',
            f'{100*b["exchanges"]/b["n"]:.3f}',f'{100*b["saved"]/b["work"]:.3f}',
            str(b["recovered"]+b["removed"]),str(b["suppressed"]+b["spurious"])]
    print("model calls and duplicate transport request:",responses)


def signals(e):
    def cut(x,*bounds):
        return sum(x>=b for b in bounds)
    h,k,u,v=e[19:23]
    g=v-u
    return dict(push=cut(v,0,1,64),pull=cut(-u,0,1,64),gain=cut(g,8,32,128),
        near=cut(k-h,-127,-15,0),edge=cut(k-h+4*g,16,64,256),
        weight=sum(k+w*v>h+w*u for w in (2,1,.5)),old=cut(h,0,16,128),new=cut(k,0,16,128),
        depth=min(e[7],4)-1,tried=min(e[13],3),lack=cut(e[8]-e[9],-24,24,96),
        trend=2*e[12]+int(bool(e[15])),pawns=2*(e[23] in (1,9))+(e[24] in (1,9)),
        phase=cut(e[11],6,12,18))


def hash_event(e):
    x=(e[3]^e[2]^e[0]*2654435761)%2**32
    for c in (0x7feb352d,0x846ca68b):
        x=((x^(x>>(16 if c==0x7feb352d else 15)))*c)%2**32
    return x^(x>>16)


def truth(p,n):
    result=[]
    for i in range(4**n):
        if "constant" in p:
            y=p["constant"]
        elif "rank" in p:
            a,b=divmod(i,len(p["threshold"]))
            y=p["rank"][a]>p["threshold"][b]
        elif "inner" in p:
            y=p["outer"][p["inner"][i//4]*4+i%4]
        else:
            y=p["outer"][i]
        result.append(int(y))
    return np.array(result)


def designs(rows):
    fields=[signals(e) for e,_,_,_,*rest in rows]
    return {k:np.array([d[k] for d in fields]) for k in fields[0]}


def address(d,features):
    result=np.zeros(len(d["gain"]),dtype=int)
    for k in features:
        result=result*4+d[k]
    return result


def rank_maps():
    # Independent derivation: put four ascending vectors under one another,
    # checking all columns. No use of upper sets, chains or plane partitions.
    rows=list(combinations_with_replacement(range(4),4))
    below={r:[s for s in rows if all(i<=j for i,j in zip(r,s))] for r in rows}
    v=np.array([a+b+c+d for a in rows for b in below[a] for c in below[b] for d in below[c]])
    assert v.shape==(24696,16)
    return np.concatenate([v>i for i in range(4)]).astype(float)


def optimal(p,kind,net,ranks):
    target=p["objective"]
    if kind=="pair":
        assert sum(max(0,x) for x in net)==target
    elif kind=="general":
        # Enumerate unsigned four-bit context words; at most 3 besides never.
        payoff=net.reshape(16,4)
        v=np.array([payoff@[(code>>j)&1 for j in range(4)] for code in range(1,16)])
        assert max(np.maximum(0,v[list(group)].max(0)).sum()
                   for group in combinations(range(15),3))==target
        cert=p["factor"]
        actual=truth(p,3).reshape(16,4)
        if "cross" in cert:
            a,b,x,y=cert["cross"]
            assert actual[a,x] and actual[b,y] and not actual[b,x] and not actual[a,y]
        else:
            assert np.array_equal(actual,np.greater.outer(cert["rank"],cert["threshold"]))
    else:
        r=np.asarray(p["rank"])
        if kind=="ordered":
            grid=r.reshape(4,4)
            assert all((np.diff(grid,axis=i)>=0).all() for i in (0,1))
            gains=ranks@net.reshape(16,-1)
            assert max(gains.reshape(4,24696,-1).max(0).sum(1))==target
        else:
            assert kind in ("raw","grow")
            assert max(r)<=3 and min(r)>=0
            if kind=="raw":
                assert list(r)==list(range(4))
            assert (np.greater.outer(r,range(4)).T@net.reshape(len(r),-1)).max(0).sum()==target


def contest(menu,d,pair,pay):
    points=np.rint(pay*4096).astype(int)
    ranks=rank_maps()
    trials=get("enumerated.json.gz")
    assert len(trials)==552==get("programs.json")["trials"]
    assert len({(p["kind"],*p["features"]) for p in trials})==len(trials)
    for name,kind,n in (("pair","pair",2),("general","general",3),("seed","ordered",3),
                        ("joint","ordered",4),("grow","grow",4)):
        assert menu[name]==max((p for p in trials if p["kind"]==kind and len(p["features"])==n),
                               key=lambda p:p["score"])
    for p in trials+[p for p in menu.values() if "folds" in p]:
        f=p["features"]
        size=4**len(f)
        ids=address(d,f)
        values=np.bincount(ids+size*(pair%4),weights=points,minlength=size*4).reshape(4,size)
        oof=0
        for j,v in enumerate([*p["folds"],p]):
            net=values.sum(axis=0)-512
            actions=truth(v,len(f))
            if j<4:
                net-=values[j]
                oof+=actions@values[j]
            if p["kind"]=="grow":
                seed=menu["seed"]
                assert v["rank"]==(seed if j==4 else seed["folds"][j])["rank"]
            assert net@actions==v["objective"]
            if any(p is x for x in menu.values()):
                optimal(v,p["kind"],net,ranks)
        assert oof==p["score"]
    print(len(trials),"training and fold scores, independent optima of finalists")


def audit(split):
    data=get(split+".json.gz")
    pins(data["inputs"])
    old=get("../../evidence/"+split+".json.gz")
    source=[r[:3]+[r[5]] for r in old if r[2]//2 in (2,8,15,23)]
    assert source==[r[:4] for r in data["rows"]]
    groups=[]
    rows=[]
    promotions=[]
    for i,leg,j,turn,count,complete,examples in data["rows"]:
        assert len(examples)==min(8,complete) and count>=complete
        assert len({v[0][0] for v in examples})==len(examples)
        ids=[(v[0][1],v[0][0]) for v in examples]
        assert ids==sorted(ids)
        for e,z,a,b,*ref in examples:
            assert e[1]==hash_event(e) and e[0]<=count and z==(e[3]%16==0)
            assert e[16] and 1<=e[7]<=6 and e[2]+a[2]<=turn[3]
            assert e[17]!=e[18] and e[19]>=e[20] and e[20]+4*e[22]>e[19]+4*e[21]
            assert max(map(abs,e[19:23]))<=8000
            # X01's quiet generation stage also holds R/B/N promotions.
            for pos,m in enumerate(e[17:19]):
                if m&0x8080:
                    assert m&0x8888 in (0x80,0x88,0x880,0x8080,0x8088,0x8880)
                    assert e[23+pos] in (1,9) and ((m>>12)&7)==(7 if e[23+pos]==1 else 0)
                    assert not ref
                    promotions.append((m,a[2]-b[2]))
            assert len(ref)==int((a[1]<e[8])!=(b[1]<e[8]))
            assert a[4] in (0,1) and b[5] in (0,1)
            for move,score,w,tried,pa,pb in (a,b,*ref):
                assert w>=0 and 0<=pa<=tried and 0<=pb<=tried
                if score>=e[8]:
                    assert move and tried
        rows.extend(examples)
        groups.extend([i]*len(examples))
    assert (len(promotions),sum(w for _,w in promotions))=={"fit":(12,5),"tune":(2,0),"check":(6,1)}[split]
    assert not any(m&0x8000 for m,w in promotions)
    assert data["meta"]==dict(forks=len(source),eligible=sum(r[4] for r in data["rows"]),
        complete=sum(r[5] for r in data["rows"]),cases=len(rows),
        zero=sum(r[1] for r in rows),referee=sum(len(r)==5 for r in rows))
    d=designs(rows)
    pay=[]
    for e,z,a,b,*ref in rows:
        gain=(a[2]-b[2])/(8+a[2]+b[2])
        if ref:
            gain+=1 if (ref[0][1]<e[8])==(b[1]<e[8]) else -1
        pay.append(gain)
    pair=np.array(groups)
    pay=np.array(pay)
    menu=get("programs.json")["menu"]
    if split=="fit":
        contest(menu,d,pair,pay)
    profile=get("profile.json")[split]
    assert profile["info"]["source"]==sha(OUT/f"{split}.json.gz")
    assert profile["info"]["over"]==sum(e[2]+b[2]>=16384 for e,z,a,b,*_ in rows)
    for name in ([split,"fold"] if split=="fit" else [split]):
        report=get(name+"-scores.json")
        assert report["programs"]==sha(OUT/"programs.json")
        scores={}
        for k,p in menu.items():
            f=p.get("features",[])
            ids=address(d,f)
            act=truth(p,len(f))[ids]
            if name=="fold" and "folds" in p:
                for i,v in enumerate(p["folds"]):
                    m=pair%4==i
                    act[m]=truth(v,len(f))[ids[m]]
            scores[k]=act
            x=report["stats"][k]
            assert act.sum()==x["exchanges"] and len(act)==x["n"]
            assert abs((act*pay).mean()-x["pay"])<1e-12
            if name==split:
                values=act*pay
                dev=values-values.mean()
                sums=Counter()
                for g,y in zip(groups,dev):
                    sums[g]+=y
                n=len(sums)
                radius=t.ppf(.975,n-1)*math.sqrt(n/(n-1)*sum(y*y for y in sums.values()))/len(values)
                assert np.allclose(profile["vsX"][k]["pay"],
                    [values.mean(),values.mean()-radius,values.mean()+radius],rtol=0,atol=1e-12)
            counts=Counter()
            for j in np.flatnonzero(act):
                e,z,a,b,*ref=rows[j]
                counts["saved"]+=a[2]-b[2]
                if ref:
                    if ref[0][1]>=e[8]:
                        counts["recovered" if b[1]>=e[8] else "suppressed"]+=1
                    else:
                        counts["removed" if b[1]<e[8] else "spurious"]+=1
                elif a[1]>=e[8]:
                    counts["both_cut"]+=1
                    counts["earlier"]+=b[3]<a[3]
                    counts["later"]+=b[3]>a[3]
            for field in "saved recovered suppressed removed spurious both_cut earlier later".split():
                assert x[field]==counts[field]
        for contrast,v in report["contrasts"].items():
            a,b=contrast.split("-")
            diff=scores[a]-scores[b]
            values=diff*pay
            delta=values.mean()
            errors=Counter()
            for i,x in zip(groups,values):
                errors[i]+=x-delta
            g=len(errors)
            radius=t.ppf(.975,g-1)*math.sqrt(g/(g-1)*sum(x*x for x in errors.values()))/len(rows)
            assert v["different"]==np.count_nonzero(diff) and v["groups"]==g
            assert np.allclose([v["delta"],*v["ci"]],[delta,delta-radius,delta+radius],rtol=0,atol=1e-12)
    print(split,data["meta"])
    if split=="check":
        return {tuple(r[:3]):r for r in old}


def turns(old):
    d=get("turns.json.gz")
    pins(d["inputs"])
    assert sha(HERE/"exposure.py")==get("exposure.json")["script"]
    stats=get("exposure.json")["budgets"]
    audit=get("turns-audit.json")
    assert audit["source"]==get("exposure.json")["source"]==sha(OUT/"turns.json.gz")
    assert d["keys"]==list(get("build.json")["arms"])==list(audit["builds"])
    ids=[k for k in old if k[0]%4==0 and k[2]//2==8 and (*k[:2],k[2]+4) in old]
    assert ids==[tuple(r[:3]) for r in d["rows"]]
    replayed=0
    for i,leg,j,both in d["rows"]:
        legal=[]
        for h in range(3):
            board=chess.Board()
            record=old[i,leg,j+2*h]
            for m in record[3].split():
                board.push_uci(m)
            legal.append({m.uci() for m in board.legal_moves})
        assert both[0][0][0][:4]==old[i,leg,j][5]
        for cap,v in zip((16384,98304),both,strict=True):
            assert v[-1]==v[-2] # identical writer programs
            for k,arm in zip(d["keys"],v,strict=True):
                for step,a in enumerate(arm):
                    assert a[0] in legal[min(2,step)] and 0<a[3]<=cap
                    assert 0<=a[4]<=a[3] and 0<=a[7]<=a[6]<=a[5]
                    assert a[9]+a[10]<=a[8] and a[12]<=a[11]
                    if k=="X" or step==3:
                        assert not any(a[5:11])
    for idx,cap in enumerate(("16384","98304")):
        rows=[v[3][idx] for v in d["rows"]]
        for col,k in enumerate(d["keys"]):
            entry=stats[cap][k]
            for j,tot in enumerate(entry["turns"]):
                arm=[v[col][j] for v in rows]
                ref=[v[0][j] for v in rows]
                replayed+=8
                assert tot["moved"]==sum(a[0]!=b[0] for a,b in zip(arm,ref))
                assert tot["used"]==sum(a[7]+a[9]+a[10]>0 for a in arm)
                for field,name in enumerate("nodes d8 reads duels swaps tested less more checked stale writes".split(),3):
                    assert sum(x[field] for x in arm)==tot[name]
                work=sum(x[4] or x[3] for x in arm)
                r=work/sum(x[4] or x[3] for x in ref)
                assert work==tot["work8"] and abs((r-1)*100-tot["vsX"]["percent"])<1e-9
                errors=Counter()
                for key,x,y in zip(ids,arm,ref):
                    errors[key[0]]+=(x[4] or x[3])-r*(y[4] or y[3])
                n=len(errors)
                se=math.sqrt(n/(n-1)*sum(u*u for u in errors.values()))*r/work
                radius=se*t.ppf(.975,n-1)
                assert np.allclose(tot["vsX"]["ci"],[100*(r-1-radius),100*(r-1+radius)],rtol=0,atol=1e-9)
            if "carry" in entry:
                c=entry["carry"]
                v=[(r[0][2][0],*(a[0] for a in r[col][2:])) for r in rows]
                diff=[(x,y,z) for u,x,y,z in v if x!=u]
                assert len(diff)==c["moves"]==entry["turns"][2]["moved"]
                assert sum(x==y for x,y,z in diff)==c["past"]
                assert sum(x==z for x,y,z in diff)==c["now"]
                assert sum(x==y==z for x,y,z in diff)==c["both"]
                assert sum(x not in (y,z) for x,y,z in diff)==c["neither"]
                assert sum(x==u and (x!=y or x!=z) for u,x,y,z in v)==c.get("hidden",0)
            if "joint" in entry:
                for j,c in enumerate(entry["joint"]):
                    a=4 if k=="joint_both" else 1
                    changed=[r for r in rows if r[col][j][0]!=r[0][j][0]]
                    assert len(changed)==c["moves"]
                    assert sum(r[col][j][0]==r[2][j][0] for r in changed)==c["reduce"]
                    assert sum(r[col][j][0]==r[a][j][0] for r in changed)==c["order"]
                    assert sum(r[col][j][0]==r[a][j][0]==r[2][j][0] for r in changed)==c["both"]
                    assert sum(r[col][j][0] not in (r[2][j][0],r[a][j][0]) for r in changed)==c["neither"]
                    assert sum(r[col][j][0]==r[0][j][0] and
                               (r[a][j][0]!=r[0][j][0] or r[2][j][0]!=r[0][j][0])
                               for r in rows)==c.get("hidden",0)
    assert replayed==audit["replayed"]
    print(len(ids),"warm trajectories at both budgets;",replayed,"fixed-driver records")


def thermal():
    for f in sorted(OUT.glob("thermal-*.tsv")):
        cool=hot=0
        values=[]
        running=False
        for line in f.read_text().splitlines():
            _,s,state=line.split()
            if s=="None":
                assert state=="missing"
                running=False
                cool=0
                continue
            value=int(s)
            values.append(value)
            if value>=82000:
                assert state=="cooling"
                hot+=running
                running=False
            if not running:
                cool=cool+1 if value<=78000 else 0
                if cool==3:
                    running=True
                    cool=0
            assert state==("running" if running else "cooling")
        print(f.name,len(values),hot,"pauses",round(mean(values)/1000,2),max(values)/1000,"C")


def follow(split):
    source=get(f"{split}.json.gz")
    new=get(f"follow-{split}.json.gz")
    pins(new["inputs"])
    assert new["collector"]==sha(OUT/"collect.c") and new["generated"]==sha(OUT/"follow-driver.c")
    histories={tuple(r[:3]):r[3] for r in get(f"../../evidence/{split}.json.gz")}
    assert new["source"]==sha(OUT/f"{split}.json.gz")
    expected={tuple(r[:3]):r for r in source["rows"] if any(len(c)==5 for c in r[6])}
    cases={k:[] for k in ("targets","paired","controls","add","lose")}
    forks=Counter()
    baseline={}
    report2=get("effects.json")[split]
    assert report2["source"]==sha(OUT/f"follow-{split}.json.gz")
    effects={k:Counter() for k in ("targets","paired","controls","unmatched")}
    contrasts=[]
    for i,leg,j,pairs,v in new["rows"]:
        r=expected.pop((i,leg,j))
        assert v[:3]==r[3:6]
        root=chess.Board()
        for m in histories[i,leg,j].split():
            root.push_uci(m)
        for turn in [v[0],v[3],v[4],*(q[10] for q in v[5:])]:
            assert chess.Move.from_uci(turn[0]) in root.legal_moves and 0<turn[3]<=16384
        matches=[]
        pool=[n for n,x in enumerate(r[6]) if len(x)==4]
        for n,s in enumerate(r[6]):
            if len(s)==5:
                e=s[0]
                candidates=[(abs(e[2]-r[6][m][0][2]),m) for m in pool if r[6][m][0][7]==e[7]]
                if candidates:
                    _,match=min(candidates)
                    pool.remove(match)
                else:
                    match=None
                matches.append([n,match])
        assert pairs==matches
        readings={q[0]:q for q in v[5:]}
        assert sorted(readings)==sorted(x for p in pairs for x in p if x is not None)
        for idx,q in readings.items():
            e,z,a,b,*ref=r[6][idx]
            assert q[1:4]==[e[0],e[1],a]
            assert not ref or q[4]==ref[0]
            assert (q[11] is None and e[2]+b[2]>=16384) or q[11]==b
            assert len(q[13])==e[6] and len(q[12].split())==6
            board=root.copy(stack=False)
            for u in q[13]:
                if u=="0000":
                    assert not board.is_check()
                board.push_uci(u)
            # X01 records an EP target only when there is an adjacent enemy pawn.
            assert board.fen(en_passant="xfen").split()[:4]==q[12].split()[:4]
            def square(x):
                return (x&7)+((x&112)>>1)
            def piece(s):
                obj=board.piece_at(s)
                return obj.piece_type+8*(obj.color==chess.BLACK)
            last=board.peek()
            assert (last.from_square,last.to_square)==(square(e[16]),square(e[16]>>8))
            assert piece(last.to_square)<<4==e[25] and not board.is_check()
            for a_or_b,m in enumerate(e[17:19]):
                promo=(chess.KNIGHT+int(bool(m&8))+2*int(bool(m&2048))) if m&128 else None
                move=chess.Move(square(m),square(m>>8),promotion=promo)
                assert board.is_pseudo_legal(move) and board.is_capture(move)==bool(m&32768)
                assert piece(move.from_square)==e[23+a_or_b]
                if any(z[4+a_or_b] for z in (a,b,*q[4:10])):
                    assert board.is_legal(move)
            flags=tuple(h[1]>=e[8] for h in q[4:10])
            item=(a[1]>=e[8],b[1]>=e[8],flags,q[10][0]!=r[3][0],q[10]!=r[3])
            differences=[int(u!=w) for u,w in zip(q[10],r[3],strict=True)]
            counts=dict(zip(("move","score","depth","counts"),differences,strict=True))
            counts.update(n=1,any=int(item[4]),only_score=int(sum(differences)==differences[1]==1),
                          interrupted=int(q[11] is None),stable=int(all(flags) or not any(flags)),
                          stable_move=int(item[3] and (all(flags) or not any(flags))))
            if ref:
                effects["targets"].update(counts)
                first,missed=(a[0]==e[17],b[4]==0) if item[0] else (b[0]==e[18],a[5]==0)
                effects["targets"].update(cut_by_priority=first,unsearched_in_other=missed,
                                          direct_skip=first and missed)
                effects["unmatched" if [idx,None] in pairs else "paired"].update(counts)
            else:
                effects["controls"].update(counts)
            if ref:
                cases["targets"].append(item)
                cases["add" if item[1] else "lose"].append(item)
                if [idx,None] not in pairs:
                    cases["paired"].append(item)
                baseline[i,leg,j,idx]=item
            else:
                cases["controls"].append(item)
        forks["n"]+=1
        forks["simple"]+=v[3][0]!=v[0][0]
        forks["joint"]+=v[4][0]!=v[0][0]
        forks["any_single"]+=any(readings[n][10][0]!=v[0][0] for n,m in pairs)
        for n,m in pairs:
            if m is None:
                continue
            def measures(idx):
                beta=r[6][idx][0][8]
                q=readings[idx]
                flags=[s[1]>=beta for s in q[4:10]]
                return np.array([*(x!=y for x,y in zip(q[10][:3],r[3])),
                                 q[10]!=r[3],flags==[flags[0]]*6],int)
            contrasts.append((i,measures(n)-measures(m)))
    assert not expected
    assert {k:dict(v) for k,v in effects.items()}==report2["counts"]
    avg=sum(x for _,x in contrasts)/len(contrasts)
    groups={i:np.zeros(5) for i,_ in contrasts}
    for i,x in contrasts:
        groups[i]+=x-avg
    g=len(groups)
    assert g==report2["groups"]
    radius=t.ppf(.975,g-1)*np.sqrt(g/(g-1)*sum(x*x for x in groups.values()))/len(contrasts)
    for j,k in enumerate(("move","score","depth","any","stable")):
        assert np.allclose(report2["delta"][k],[avg[j],avg[j]-radius[j],avg[j]+radius[j]],rtol=0,atol=1e-12)
    report=get("survival.json")[split]
    assert dict(forks)==report["forks"]
    for name,rows in cases.items():
        s=report[name]
        assert s["n"]==len(rows)
        assert s["all_cut"]==sum(all(x) for a,b,x,c,d in rows)
        assert s["none_cut"]==sum(not any(x) for a,b,x,c,d in rows)
        assert s["stable"]==s["all_cut"]+s["none_cut"]
        assert s["order"]==sum(x[::2]!=x[1::2] for a,b,x,c,d in rows)
        assert s["changed"]==sum(c for a,b,x,c,d in rows)
        assert s["returned"]==sum(d for a,b,x,c,d in rows)
        for j in range(3):
            assert s["cut"+str(j)]==sum(x[2*j] for a,b,x,c,d in rows)
            assert s["order"+str(j)]==sum(x[2*j]!=x[2*j+1] for a,b,x,c,d in rows)
    for k,p in get("programs.json")["menu"].items():
        price=get("repriced.json")[split]["scores"][k]
        net=[0]*6
        for i,leg,j,_,_,_,samples in source["rows"]:
            for idx,(e,z,a,b,*ref) in enumerate(samples):
                if ref:
                    _,cut,outcomes,*_=baseline[i,leg,j,idx]
                    f=p.get("features",[])
                    x=signals(e)
                    cell=sum(x[name]*4**q for q,name in enumerate(reversed(f)))
                    if truth(p,len(f))[cell]:
                        for q,beta in enumerate(outcomes):
                            net[q]+=1 if cut==beta else -1
        assert price["net"]==net
        initial=get(split+"-scores.json")["stats"][k]["pay"]
        for j,y in enumerate(net):
            assert abs(price["pay"][j][0]-initial-(y-net[0])/source["meta"]["cases"])<1e-12
    print(split,len(cases["targets"]),"horizon contrasts;",len(cases["controls"]),"controls")


def witnesses():
    rows={tuple(r[:3]):r[6] for r in get("check.json.gz")["rows"]}
    followed={tuple(r[:3]):r[4] for r in get("follow-check.json.gz")["rows"]}
    with (HERE/"replies.pgn").open() as stream:
        for kind,info in get("witnesses.json").items():
            key=tuple(info["key"])
            e,_,a,b,_=rows[key][info["index"]]
            assert (e,a,b)==(info["event"],info["normal"],info["swap"])
            rec=followed[key]
            q=next(x for x in rec[5:] if x[0]==info["index"])
            assert [info[k] for k in ("base","always","joint","isolated")]==[rec[0],rec[3],rec[4],q[10]]
            assert info["path"]==q[13] and info["fen"]==q[12]
            assert info["verdicts"]==[z[1]>=e[8] for z in q[4:10]]
            game=chess.pgn.read_game(stream)
            assert game.headers["Event"]==f"R11 {kind} cutoff" and not game.errors
            node=game
            b=chess.Board()
            for u in info["history"].split():
                b.push_uci(u)
            assert b.fen()==node.board().fen()
            for u in info["path"]:
                b.push_uci(u)
                node=node.variations[0]
                assert node.move.uci()==u
            assert b.fen(en_passant="xfen").split()[:4]==info["fen"].split()[:4]
            assert [n.move.uci() for n in node.variations]==info["moves"]
            assert [b.san(n.move) for n in node.variations]==info["san"]
        assert chess.pgn.read_game(stream) is None


def bounds():
    d=get("bounds.json.gz")
    s=get("bounds.json")
    assert s["source"]==sha(OUT/"bounds.json.gz")
    p=get("programs.json")["menu"]["joint"]
    for gap in range(16001):
        near=int(gap<=127)+int(gap<=15)+int(gap==0)
        for c in range(4):
            for pull in range(4):
                assert (p["rank"][pull*4+near]>c)==(gap<=s["limits"][4*c+pull])
    turns=get("turns.json.gz")
    for k,v in d["arms"].items():
        idx=turns["keys"].index(k)
        for cap,j in (("16384",0),("98304",1)):
            for both,r in zip(v["rows"],turns["rows"],strict=True):
                row=both[j]
                ref=r[3][j][idx][0]
                assert row[:4]==ref[:4] and row[9]==ref[5] and row[11:13]==ref[6:8] and row[13]==ref[13]
                assert row[4]<=row[10]<=row[9] and max(row[5:7])<=row[7]<=row[4]
            summary=s["totals"][k][cap]
            assert summary==v["totals"][cap]
            for i,key in enumerate("offers high veto rejected stop full spent duels trades writes lifts".split(),4):
                assert sum(x[j][i] for x in v["rows"])==summary[key]
    print("256,016 gap decisions, bounded execution and R10 endpoints")


if __name__=="__main__":
    files()
    requests()
    thermal()
    audit("fit")
    audit("tune")
    turns(audit("check"))
    follow("tune")
    follow("check")
    witnesses()
    bounds()
