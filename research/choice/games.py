"""Whole-game tests of fixed and conditional choices at equal modeled prices."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import time

from router import (HERE,OUT,EXE,NET,NET_HASH,RULES,PRICES,SEED,NGAP,
                    np,read,write,export,payload,struct,
                    json,hashlib,subprocess,file_hash)
from match import MATCH,block,verify as ordinary_check,elo
from results import fmt
from contrast import score

CAP=16384
EVIDENCE=HERE/"matches"
TESTS=HERE/"checks.jsonl.gz"
FIXED="991432f356a28fa5878bc81052f07cf4dae337785a709bb0cf84c9023af7117b"


def setups():
    specs={}
    for model in ("S","R","G"):
        for p in ((16,8,32)if model=="S"else(None,)):
            prefix=model+(str(p)if p else"")
            for rule in RULES:
                for k in ((25,50)if rule in ("board","qboard","context","qrandom","random")else(25,)):
                    tail=str(k)if rule in ("board","qboard","context","qrandom","random")else""
                    specs[prefix+"-"+rule+tail]=dict(model=model,rule=rule,level=k,
                                                     price=32*p if p else PRICES[model])
    specs["S16-board-null"]=dict(model="R",rule="board",price=512,null=True)
    specs["S16-board-free"]=dict(model="S",rule="board",free=True)
    return specs


def audit(data,starts,deferred=False):
    header,*rows=data
    spec=header["spec"]
    if deferred:
        from lazy import blob
        config=blob(**spec)
    else:
        config=payload(**spec)
    assert hashlib.sha256(config).hexdigest()==header["policy"]
    magic,model,rule,price,gate,rate,size,seed=struct.unpack("<8I",config[:32])
    assert seed==SEED and magic==(0x20261228 if deferred else 0x20261227)
    name="deferred"if deferred else RULES[rule]
    cap=header["players"][0][1]
    assert header["players"][1]==["H",cap]
    standard=[header]
    for row in rows:
        item=dict(id=row["id"],games=[])
        for leg,(result,stop,moves) in enumerate(row["games"]):
            reduced=[]
            for i,m in enumerate(moves):
                uci,s,d,n,buy,cost,miss,q,qbuy,wide,queries,changed,phase=m
                subject=(leg+i)%2==0
                assert 0<=phase<=64 and 0<=buy<=queries<=miss<=n
                assert 0<=changed<=(q if deferred else buy)
                assert 0<=wide<=q<=miss and 0<=qbuy<=min(buy,q) and buy-qbuy<=miss-q
                charge=0
                if subject:
                    charge=price*buy+gate*miss
                    if spec.get("null"):
                        assert changed==0
                    assert (name=="oracle" and queries==q) or buy==queries
                    if name=="always":
                        assert buy==miss
                    if name in ("q","near","context","qboard","qrandom","oracle","deferred"):
                        assert buy==qbuy
                    if name=="q":
                        assert buy==q
                    if name in ("near","context","oracle"):
                        assert buy>=wide
                    if name in ("early","late"):
                        assert buy==miss*int((phase>6)==(name=="early"))
                else:
                    assert buy==queries==0
                assert cost==32*n+charge and cost<32*cap+gate+price+32
                assert n<=cap
                if cost<32*cap:
                    assert abs(s)>28872 or d==63 or n==1
                # Apply the original stop verifier to a normalized record.
                # Above we checked the real work and counts; the old verifier
                # only understands a fixed independent count allowance.
                raw=cap if cost>=32*cap else n
                reduced.append([uci,s,d,raw,buy,raw])
            item["games"].append([result,stop,reduced])
        standard.append(item)
    ordinary_check(standard,starts)


def independent_decisions():
    roots=read(MATCH/"smoke.jsonl.gz")
    line="".join("new\n"+r["fen"]+"\t\n"for r in roots[:3])
    for rule in RULES:
        path=export("test-"+rule,model="S",rule=rule)
        dest=OUT/"probe.dat"
        result=subprocess.run([EXE,NET,str(CAP),"play",path,dest],
                              input=line+"quit\n",text=True,stdout=subprocess.PIPE,check=True)
        probe=[json.loads(s)for s in result.stdout.splitlines()if s!="ready"]
        assert len(probe)==3
        trace=np.fromfile(dest,dtype="<i4").reshape(-1,11)
        assert len(trace)==sum(r[6]for r in probe)
        cfg=path.read_bytes()
        hexcode,model,mode,price,gate,threshold,size,seed=struct.unpack("<8I",cfg[:32])
        assert hexcode==0x20261227 and seed==SEED and model==3 and RULES[mode]==rule
        def selected(t):
            phase,mat,h,q,a,b,root,bought,v,lo,hi=map(int,t)
            if rule=="always":return True
            if rule=="early":return root>6
            if rule=="late":return root<=6
            if rule in ("q","near","oracle","context","qrandom","qboard")and not q:return False
            if rule=="q":return True
            if rule=="near":return a+1!=b or b-64<=h<b+64
            if rule=="oracle":
                # We cannot reconstruct S on calls that were suppressed.
                # Every accepted scout must at least have changed the answer.
                return a+1!=b or (v>=b)!=(h>=b)
            if rule in ("random","qrandom"):
                x=(lo&0xffffffff)+(hi<<32)
                mask=2**64-1
                x=((x^seed)+0x9e3779b97f4a7c15)&mask
                x=((x^(x>>30))*0xbf58476d1ce4e5b9)&mask
                x=((x^(x>>27))*0x94d049bb133111eb)&mask
                return ((x^(x>>31))&65535)<threshold
            phase=sum(phase>=p for p in (1,4,7,10,13,16,20))
            bucket=lambda a:max(0,min(15,8+a//64))
            index=256*phase+16*bucket(h)+bucket(mat-h)
            if rule=="context":
                if b!=a+1:return True
                index=index*NGAP+max(0,min(17,(h-b)//16+9))
            return bool(cfg[32+index])
        chosen=np.fromiter(map(selected,trace),dtype=bool)
        assert np.array_equal(chosen,trace[:,7])
        assert chosen.sum()==sum(v[4]for v in probe)
        assert np.array_equal(trace[~chosen,2],trace[~chosen,8])
        for row in probe:
            assert row[5]==32*row[3]+row[4]*price+row[6]*gate
        yield dict(name=rule,searches=probe,misses=len(trace),purchases=int(chosen.sum()),sha=file_hash(dest))


def verify_build():
    assert file_hash(EXE)==FIXED and file_hash(NET)==NET_HASH
    rows=list(independent_decisions())
    for old,model,rule,n in (("M-smoke","H","always",3),("G-every-Risk","R","always",1),
                             ("G-every-Guard","G","always",1),("A-r12","S","q",1)):
        raw,*ref=read(MATCH/(old+".games.gz"))
        starts=read(MATCH/raw["book"])
        name="check-"+old
        cfg=export(name,model=model,rule=rule,free=True)
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory(dir=OUT)as d:
            evidence=block(EXE,[(str(cfg),CAP),("H",CAP)],starts[:n],Path(d))
        count=0
        for a,b in zip(evidence,ref[:n],strict=True):
            for g,h in zip(a["games"],b["games"],strict=True):
                assert g[:2]==h[:2]
                for x,y in zip(g[2],h[2],strict=True):
                    assert x[:5]==y[:5] and x[5]==32*y[5],(old,x,y)
                    count+=1
        print(old,"identical",count,"plies",flush=True)
        rows.append(dict(control=old,plies=count,pairs=n,exe=FIXED,sha=file_hash(cfg)))
    if TESTS.exists():
        assert read(TESTS)==rows
    else:
        write(TESTS,rows)


def record(name,workers=1,deferred_spec=None):
    deferred=deferred_spec is not None
    if deferred:
        from lazy import ARCHIVE,EXE as binary,config as export_band
        spec=deferred_spec
        fixed=read(ARCHIVE)[0]["exe"]
        cfg=export_band(**spec)
        uses_s=spec["name"][0]=="S"
    else:
        fixed=FIXED
        binary=EXE
        assert read(TESTS)[-1]["exe"]==fixed
        spec=setups()[name]
        cfg=export(name,**spec)
        uses_s=spec["model"]=="S"
    assert file_hash(binary)==fixed
    assert file_hash(NET)==NET_HASH
    book=MATCH/"screen.jsonl.gz"
    starts=read(book)
    folder=OUT/name
    folder.mkdir(exist_ok=True)
    header=dict(name=name,book=book.name,book_sha=file_hash(book),first=0,n=len(starts),
                players=[[name,CAP],["H",CAP]],spec=spec,policy=file_hash(cfg),exe_sha=fixed,
                teacher=NET_HASH if uses_s else None)
    key=folder/"spec.json"
    if key.exists():
        assert json.loads(key.read_text())==header
    else:
        key.write_text(json.dumps(header))
    before=time.monotonic()
    with ThreadPoolExecutor(workers)as pool:
        players=[(str(cfg),CAP),("H",CAP)]
        jobs=[pool.submit(block,binary,players,starts[i::workers],folder)for i in range(workers)]
        games=sorted((r for job in jobs for r in job.result()),key=lambda r:r["id"])
    print(name,"seconds",round(time.monotonic()-before,1),flush=True)
    data=[header,*games]
    audit(data,starts,deferred)
    return data


def report(data,starts):
    header,*games=data
    groups=[r["cluster"]for r in starts]
    scores=score(games)
    points=[g[0]for r in games for g in r["games"]]
    ends=Counter(g[1]for r in games for g in r["games"])
    turns=[m[2:]for r in games for j,g in enumerate(r["games"])for m in g[2][j::2]]
    means=np.mean(turns,axis=0)
    print(header["name"],"WDL",*(points.count(i)for i in (2,1,0)),fmt(scores,groups),
          "Elo",round(elo(scores.mean()/100),1),"caps",ends["cap"])
    print("depth/nodes/paid/charge/eligible/Q/Q-paid/open-Q/actually queried/changed/phase",
          np.round(means,2).tolist(),"buy %",round(100*means[2]/means[4],2),flush=True)
    return scores


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("names",nargs="*")
    p.add_argument("--verify",action="store_true")
    p.add_argument("--run",action="store_true")
    p.add_argument("--audit",action="store_true")
    p.add_argument("--against",nargs="+",default=[])
    p.add_argument("-j",type=int,default=1)
    args=p.parse_args()
    assert 1<=args.j<=6 and set(args.against)<=set(args.names)<=set(setups())
    if args.verify:
        verify_build()
    EVIDENCE.mkdir(exist_ok=True)
    starts=read(MATCH/"screen.jsonl.gz")
    values={}
    for name in args.names:
        dest=EVIDENCE/f"{name}.games.gz"
        if args.run and not dest.exists():
            data=record(name,args.j)
            write(dest,data)
        else:
            data=read(dest)
            assert data[0]["book_sha"]==file_hash(MATCH/"screen.jsonl.gz")
            assert data[0]["spec"]==setups()[name] and data[0]["exe_sha"]==FIXED
            if args.audit:
                audit(data,starts)
        values[name]=report(data,starts)
    for name,x in values.items():
        for base in args.against:
            if name!=base:
                print(name,"minus",base,fmt(x-values[base],[r["cluster"]for r in starts]))
