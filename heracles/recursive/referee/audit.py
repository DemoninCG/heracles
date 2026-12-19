"""Read the frozen R24–25 evidence without importing the new lab code."""
from functools import lru_cache
from itertools import combinations, product
from pathlib import Path
import statistics
import sys

import chess
import chess.pgn
import numpy as np

HERE=Path(__file__).resolve().parent
E=HERE/"evidence"
ROOT=HERE.parent
OLD=ROOT/"caller"
S=OLD/"evidence"
D=ROOT/"depth"
sys.path.insert(0,str(D))
from verify_depth import OPTIONS, board_key, digest, get, interpret, interval, optimize, sha, unpack

assert __debug__
PLANS={"R24.md":"f235f98c5ccbb6910e1c05264455cdf3d838eb538c119ce65881d0156e405803",
       "R25.md":"2356d2887821da522a8e1175f41bf2e9e6215def1c26f2a4ab243cfc38297ae7"}
SEAL="da5c8012744101db578aa8aa4a1cd6a410ca85daf4a9e57a544872377be025ab"
LABELS=["child","same","T","J","F","P","U"]


def inventory():
    assert digest(OLD/"SHA256SUMS")==SEAL
    for name,h in PLANS.items():
        assert digest(HERE/name)==h
    for base in (OLD,HERE):
        seen=set()
        for line in (base/"SHA256SUMS").read_text().splitlines():
            h,name=line.split("  ",1)
            assert name not in seen
            seen.add(name)
            if base==HERE or (base/name).is_file():
                assert digest(base/name)==h,name
    assert {x.name for x in E.iterdir()}=={name[9:] for name in seen if name.startswith("evidence/")}
    print(len(seen),"hashes")
    scopes=set()
    temps=[]
    hot=0
    for path in E.glob("thermal-*.tsv"):
        scopes.add("heracles-recursive-job-"+path.stem.split("-")[1]+".scope")
        streak=0
        running=False
        for row in path.read_text().splitlines():
            _,s,m=row.split()
            if s=="None":
                assert m=="missing"
                streak=0
                running=False
                continue
            t=int(s)
            temps.append(t)
            if t>=80000:
                hot+=running
                running=False
            streak=streak+1 if t<=77000 else 0
            running=running or streak>=4
            assert m==("running" if running else "cooling")
    print(len(temps),"readings",hot,"pauses",sum(t>=80000 for t in temps),"held",
          statistics.mean(temps)/1000,max(temps)/1000,"C")
    code=(E/"referee.c").read_text()
    assert (HERE/"bridge.h").read_text() in code and (HERE/"probe.h").read_text() in code
    prefix=(S/"caller.c").read_text().split("/* R20. Locate",1)[0]
    assert code.startswith(prefix.replace("if (active!=2) write_word(","if (!active) write_word("))
    return scopes


def pins(obj,*files):
    assert Path(obj["group"]).name in scopes
    locks=obj["inputs"]
    assert locks["caller"]==SEAL
    worker,parent=locks["caps"]
    q,p=map(int,parent.split())
    assert worker=="7000 20000" and 0<q<=p
    for f in (OLD/"guard.py",OLD/"limit.py",OLD/"paths.py",HERE/"local.py",
              HERE/"R24.md",HERE/"R25.md",*files):
        assert locks[f.name]==digest(f),f


def validate(site,row,board):
    start,allow,path,old,judges=row
    assert start==site[0] and allow in (0,1) and len(judges)==4
    assert len(path)==site[11]+1 and path[-1]==site[12]
    if site[15]:
        assert path==site[15]
    b=board.copy(stack=False)
    for m in path[:-1]:
        if not m:
            assert not b.is_check()
        b.push_uci(unpack(m))
    assert not b.is_check()
    legal={x.uci() for x in b.legal_moves}
    move=b.parse_uci(unpack(path[-1]))
    assert not b.is_capture(move) and not move.promotion
    b.push(move)
    assert board_key(b)==site[9]+(site[10]<<32)
    beta=site[13]
    original=min(site[7],max(0,site[6]-(site[5]>>11)))
    def check(v,extra):
        score,n,best,d,k,red,retry,end,index,at,natural,r,first,final,cost=v
        assert n>0 and 0<=retry<=red<=k and 0<=index<=k
        if end:
            assert end in (1,2) and score>=beta and not any(v[2:7]+v[8:])
            assert end!=2 or allow
            return
        assert unpack(best) in legal and d in (site[16]+extra,site[16]+extra-1)
        if not index:
            assert not any(v[8:]) and best!=path[-1]
            return
        assert 0<at<n and 0<cost<=n-at and 0<=natural<=d-2
        assert (at+cost==n)==(index==k)
        if r>0 and first>=beta:
            assert retry>0
        else:
            assert first==final
        assert final<=score
        if final>=beta:
            assert best==path[-1] and score==final and index==k
        elif score>=beta:
            assert best!=path[-1] and index<k
    check(old,0)
    assert old[3]==site[7]+2 and old[8:12]==[site[14],site[8]-start,original,original]
    assert site[18][original]==[*old[12:],old[2],old[0],old[1]-old[9],old[4]-old[8]]
    for h,(t,p,f,j,u) in enumerate(judges,1):
        check(t,0)
        for v in (p,f,j,u):
            check(v,h)
        assert t[8:12]==[*old[8:11],-h] and t[3]==old[3]
        assert p[8:11]==f[8:11]==j[8:11] and p[11]==p[10]
        assert not f[11] and not u[11] and not u[5]
        if p[8]:
            assert p[3]==f[3]==j[3] and j[3]-j[11]==t[3]+h
        else:
            assert p==f==j
        if p[11]==0:
            assert p==f
        if j[11]==0:
            assert j==f
        if h<=2:
            for ref,pair in ((site[19],t[13:]),(site[20],p[:2])):
                if ref:
                    assert ref[2*h-2:2*h]==pair


def examples(legs,probes,starts):
    previous={}
    with (OLD/"callers.pgn").open() as f:
        while g:=chess.pgn.read_game(f):
            k=tuple(int(x) for x in g.headers["Round"].split("/")[:-1])
            previous[k]=g.headers["Event"]
    selected={}
    for leg,probe in zip(legs,probes,strict=True):
        for site,trial in zip((e for e in leg[-1] if e[-1] or e[-2]),probe[-1],strict=True):
            key=(*leg[:3],site[0])
            if 0 in trial[2]:
                continue
            _,p,f,_,u=trial[4][0]
            cut=[int(v[0]>=site[13]) for v in (p,f,u)]
            if key in previous:
                name=previous[key]
            elif cut[0]!=cut[1]:
                name="F finds a cutoff" if cut[1] else "F loses a cutoff"
            elif cut[0]!=cut[2]:
                name="U differs while F matches P"
            else:
                continue
            selected.setdefault(name,(key,site[13],trial))
    assert set(previous.values())<=set(selected)
    with (HERE/"judges.pgn").open() as f:
        for name,(key,beta,trial) in selected.items():
            g=chess.pgn.read_game(f)
            assert not g.errors and g.headers["Event"]=="R24 "+name
            assert list(map(int,g.headers["Round"].split("/")))==list(key)
            b=chess.Board()
            for u in starts[key[:3]].split():
                b.push_uci(u)
            assert g.board().fen()==b.fen()
            assert [m.uci() for m in g.mainline_moves()]==list(map(unpack,trial[2]))
            assert f"threshold was {beta}." in g.end().parent.comment
            for h,(t,p,full,j,u) in enumerate(trial[4],1):
                msg=f"+{h}: C {t[13]}, T {t[0]}, J {j[0]}, F {full[0]}, P {p[0]}, U {u[0]}."
                assert msg in g.end().comment
            position=g.end().parent.board()
            for label,i in zip("PFU",(1,2,4)):
                visit=trial[4][0][i]
                best=position.san(position.parse_uci(unpack(visit[2]))) if visit[2] else "early pruning"
                assert f"{label} at +1: " in g.end().comment and f"; {best}, {visit[1]} counts." in g.end().comment
        assert chess.pgn.read_game(f) is None
    print(len(selected),"annotated examples")


def read(split):
    f=split+".json.gz"
    original=get(S/f)
    obj=get(E/f)
    pins(obj,HERE/"replay.py",HERE/"bridge.h",HERE/"probe.h",S/"caller.c",E/"referee.c")
    assert obj["source"]==digest(S/f)
    past=get(ROOT/"state/evidence"/f)
    starts={tuple(x[:3]):x[3] for x in get(ROOT/"evidence"/f) if x[2]//2==8}
    steps=get(D/"evidence/policies.json")["programs"]["joint"]["steps"]
    @lru_cache(None)
    def state(index):
        z=1
        if index>=0:
            for op in interpret(past["words"][index])[1]:
                z=steps[op][z]
        return z
    groups=sorted({k[0] for k in starts})
    mapping={group:j for j,group in enumerate(groups)}
    n=original["stats"]["selected"]
    fields=np.empty((6,n),dtype=np.int64)
    prices=np.zeros((n,5,2),dtype=np.int64)
    results=np.zeros_like(prices)
    locations=[]
    ballots=[]
    records=[]
    i=0
    for leg,new,prior in zip(original["rows"],obj["rows"],past["rows"],strict=True):
        assert leg[:3]==new[:3]==prior[:3]
        board=chess.Board()
        for u in starts[tuple(leg[:3])].split():
            board.push_uci(u)
        assert new[3]==(prior[3] if new[-1] else [])
        if new[3]:
            assert board.parse_uci(new[3][0]) in board.legal_moves
        selected=iter(new[-1])
        for site in leg[-1]:
            assert site[1]<64
            idx,h,r,d=site[4:8]
            fields[:,i]=mapping[leg[0]],idx>=0,h,r,d,state(idx)
            for k,(_,child,w,_,parent,c,_) in enumerate(site[18]):
                prices[i,k]=w,c
                results[i,k]=child>=site[13],parent>=site[13]
            if (results[i,:d+1]!=results[i,0]).any():
                row=next(selected)
                validate(site,row,board)
                locations.append(i)
                records.append((row[4],site[13]))
                votes=[]
                for t,p,f,j,u in row[4]:
                    votes.append([int(x>=site[13]) for x in (t[13],t[13],t[0],j[0],f[0],p[0],u[0])])
                ballots.append(votes)
            i+=1
        assert next(selected,None) is None
    assert i==n
    if split=="check":
        examples(original["rows"],obj["rows"],starts)
    print(split,len(records),"paths and all",21*len(records),"search records",flush=True)
    return fields,prices,results,np.array(locations),np.array(ballots),records,len(groups)


def guaranteed(cells,floor):
    """Find an optimum without Pareto pruning, conditional on a lower bound.

    For each dimension measure loss from the sum of cell maxima. Those
    losses never decrease. No solution beating or tying the published
    floor can ever exceed its slack on either axis. Reconstruct a witness
    meeting the bound, including all lexicographic ties.
    """
    rows=cells.reshape(-1,3,33)
    peaks=rows[:,:2].max(2)
    p,u=map(int,peaks.sum(0))
    assert 0<=floor<=min(p,u) and np.abs(rows[:,2]).max()<2**50
    inf=2**60
    base=np.full((p-floor+1,u-floor+1),inf,dtype=np.int64)
    base[0,0]=0
    stack=[base]
    opts=[]
    for maxima,row in reversed(list(zip(peaks,rows))):
        losses=maxima[:,None]-row[:2]
        options=list(zip(*losses.tolist(),row[2].tolist()))
        opts.append(options)
        nxt=np.full_like(base,inf)
        old=stack[-1]
        for a,b,c in set(options):
            if a>=len(base) or b>=base.shape[1]:
                continue
            dst=nxt[a:,b:]
            np.minimum(dst,old[:dst.shape[0],:dst.shape[1]]+c,out=dst)
        nxt[nxt>inf//2]=inf
        stack.append(nxt)
    end=stack.pop()
    def rank(i,j):
        return min(p-i,u-j),p+u-i-j,-int(end[i,j])
    best=max(rank(int(i),int(j)) for i,j in zip(*np.where(end<=0)))
    assert floor==best[0]
    choices=[]
    for x,y in zip(*np.where(end==-best[2])):
        i,j=int(x),int(y)
        if rank(i,j)!=best:
            continue
        a,b=i,j
        work=-best[2]
        code=[]
        for values,tail in zip(reversed(opts),reversed(stack),strict=True):
            for k,(da,db,w) in enumerate(values):
                if a>=da and b>=db and tail[a-da,b-db]==work-w:
                    code.append(k)
                    a,b,work=a-da,b-db,work-w
                    break
            else:
                raise AssertionError("no suffix")
        assert a==b==work==0
        choices.append((code,p-i,u-j))
    code,x,y=min(choices)
    return x,y,-best[2],code


def address(kind,mask,seen,h,s,k):
    if kind in ("HS","HK"):
        return ((mask[0]//(2**h))%2)*2+(mask[1]//(2**(s if kind=="HS" else k)))%2
    return {"curve":0*h,"seen":seen,"history":h,"state":s,"K":k}[kind]


def synthesis(rules,previous,prices,outcomes,ix,ballots,fields):
    _,_,history,r,cap,state=fields
    h=np.select([history<0,history==0,history<144],[0,1,2],3)
    base=np.clip(r-(history>>11),0,cap)
    key=16*h+4*state+np.minimum(3,base)
    table=np.empty((64,4,3,33),dtype=np.int64)
    pairs=ballots[:,:2,5:7].sum(1)-1
    t=np.arange(len(base))
    # An independent mixed-radix index and histogram implementation.
    idx=4*key+cap-1
    for j,v in enumerate(OPTIONS):
        action=np.clip(r-((history+4*int(v))>>11),0,cap)
        change=outcomes[ix,action[ix],1]-outcomes[ix,base[ix],1]
        for side in (0,1):
            tab=np.bincount(idx[ix],weights=change*pairs[:,side],minlength=256)
            table[:,:,side,j]=tab.reshape(64,4)
        extra=prices[t,action,1]-prices[t,base,1]
        assert max(abs(extra))*len(extra)<2**53
        table[:,:,2,j]=np.bincount(idx,weights=extra,minlength=256).reshape(64,4)
    assert sha(table.astype("<i8").tobytes())==rules["cells"]
    families=("curve","history","state","HS","HK")
    programs={}
    total=0
    for kind in families:
        n=1 if kind=="curve" else 4
        menu={task:[] for task in ("PS","US","RS")}
        for masks in product(range(2,16,2),repeat=2) if kind in ("HS","HK") else [()]:
            cells=np.zeros((n,4,3,33),dtype=np.int64)
            for i,coords in enumerate(product(range(4),repeat=3)):
                cells[address(kind,masks,0,*coords)]+=table[i]
            for task in menu:
                name=task+"-"+kind
                pos=len(menu[task])
                if task=="RS":
                    lower=min(rules["menu"][name][pos][:2])
                    p,u,w,code=guaranteed(cells,lower)
                else:
                    g,w,code,width=optimize(cells[:,:,[int(task=="US"),2]])
                    if task=="PS":
                        assert [g,w,list(masks),code,width]==previous["menu"][name][pos]
                    p,u=(sum(int(x[side,j]) for x,j in zip(cells.reshape(-1,3,33),code))
                         for side in (0,1))
                    assert (p if task=="PS" else u)==g
                menu[task].append([p,u,w,list(masks),code])
                total+=1
        for task,entries in menu.items():
            name=task+"-"+kind
            assert rules["menu"][name]==entries
            if task=="RS":
                pick=lambda x:(min(x[:2]),x[0]+x[1],-x[2])
            else:
                pick=lambda x:(x[int(task=="US")],-x[2])
            p,u,w,mask,indices=max(entries,key=pick)
            programs[name]=dict(family=kind,masks=mask,readout=OPTIONS[indices].reshape(n,4).tolist(),
                                P=p,U=u,extra=w)
    assert programs==rules["programs"] and set(programs)==set(rules["menu"])
    print(total,"optima reconstructed, including all guaranteed floors and tie breaks",flush=True)


def judges(records):
    names="TPFJU"
    table={k:{name:[0]*4 for name in ("work","cut","reductions","retries","reach",
             "reduced","retried","target_work","early","null","unvisited_cut")} for k in names}
    diff={"/".join(pair):[[0]*4,[0]*4] for pair in combinations(("child","T","J","F","P","U"),2)}
    alignment=[0]*4
    same=[[0]*4,[0]*4]
    for levels,beta in records:
        for i,level in enumerate(levels):
            cuts={"child":level[0][13]>=beta}
            for k,v in zip(names,level):
                cuts[k]=v[0]>=beta
                terms=(v[1],cuts[k],v[5],v[6],bool(v[8]),v[11]>0,v[11]>0 and v[12]>=beta,
                       v[14],bool(v[7]),v[7]==2,not v[8] and cuts[k])
                for out,x in zip(table[k].values(),terms,strict=True):
                    out[i]+=x
            for name,hist in diff.items():
                a,b=name.split("/")
                if cuts[a]!=cuts[b]:
                    hist[int(cuts[b])][i]+=1
            j=level[3]
            alignment[i]+=j[11]!=0
            if j[8] and (j[13]>=beta)!=cuts["child"]:
                same[int(j[13]>=beta)][i]+=1
    return dict(judges=table,disagreements=diff,matched_target=same,realigned=alignment)


def verify(split,rules,previous):
    fields,prices,outcomes,ix,ballots,records,size=read(split)
    out=get(E/(split+"-score.json"))
    pins(out,E/"rules.json",HERE/"score.py",HERE/"minimax.py")
    assert out["source"]==digest(E/(split+".json.gz"))
    if split=="fit":
        synthesis(rules,previous,prices,outcomes,ix,ballots,fields)
    groups,seen,history,r,cap,state=fields
    n=len(groups)
    stats=judges(records)
    headroom=np.zeros((2,3,3),dtype=np.int64)
    for i,opinions in zip(ix,ballots,strict=True):
        active=outcomes[i,:fields[4,i]+1,1]
        if min(active)==max(active):
            continue
        r0=min(fields[4,i],max(0,fields[3,i]-fields[2,i]//2048))
        for j in (0,1):
            p,u=(opinions[2*j:2*j+2,5:]!=active[r0]).sum(0)
            headroom[j,p,u]+=1
    stats["headroom"]=headroom.tolist()
    assert out["stats"]==stats
    assert [out[k] for k in ("opportunities","disputes","groups","labels")]==[n,len(ix),size,LABELS]
    h=(history>=0).astype(int)+(history>0)+(history>=144)
    action=lambda x:np.minimum(cap,np.maximum(0,r-((history+4*x)//2048)))
    base=action(0)
    k=np.minimum(base,3)
    full=np.arange(n)
    denominator=np.bincount(groups,minlength=size)
    grouped={}
    actual={}
    ref=get(S/(split+"-score.json"))["table"]
    joint=get(D/"evidence/policies.json")["programs"]["joint"]
    for name,p in {"X":None,"R17":joint,**previous["programs"],**rules["programs"]}.items():
        if name=="X":
            a=base
        else:
            where=state if name=="R17" else address(p["family"],p["masks"],seen,h,state,k)
            a=action(np.array(p["readout"])[where,cap-1])
        old=outcomes[ix,base[ix]]
        new=outcomes[ix,a[ix]]
        results=np.empty_like(ballots)
        for index in range(len(LABELS)):
            vote=ballots[:,:,index]
            j=int(index!=0)
            results[:,:,index]=(new[:,None,j]==vote).astype(int)-(old[:,None,j]==vote)
        cost=prices[full,a]
        net=results.sum(0).T
        strata=[]
        for z in (0,1):
            mask=seen==z
            strata.append(dict(n=mask.sum(),changes=np.sum(a[mask]!=base[mask]),cost=cost[mask].sum(0).tolist(),
                               net=results[mask[ix]].sum(0).T.tolist()))
        profile=dict(net=net.tolist(),fixed=(results==1).sum(0).T.tolist(),
                     broken=(results==-1).sum(0).T.tolist(),strata=strata,cost=cost.sum(0).tolist())
        assert profile==out["table"][name],name
        if name in ref:
            for j,label in ((0,"child"),(5,"parent")):
                assert net[j,:2].sum()==2*ref[name][label+"_net"]
                assert ref[name][label]["votes"]==[[profile["fixed"][j][d],profile["broken"][j][d]] for d in (0,1)]
        grouped[name]=np.zeros((size,2,7),dtype=np.int64)
        np.add.at(grouped[name],groups[ix],results.reshape(-1,2,2,7).sum(2))
        actual[name]=np.zeros((size,2),dtype=np.int64)
        np.add.at(actual[name],groups,cost)
    assert set(grouped)==set(out["table"])==set(out["steps"])
    def test(x,y,stats,scale):
        want=interval(x.tolist(),y.tolist(),scale)
        assert np.allclose(want,stats,atol=1e-9,rtol=1e-11),(stats,want)
    for name,values in grouped.items():
        pairs=["same/child","T/same","J/T","F/J","P/F","F/P","U/P"]
        assert set(pairs)==set(out["steps"][name])
        for label,stats in out["steps"][name].items():
            a,b=map(LABELS.index,label.split("/"))
            for i in (0,1):
                test(values[:,i,a]-values[:,i,b],denominator,stats[i],5000)
    pairs={k+"/X" for k in grouped if k!="X"}|{"RS-curve/PS-curve","RS-HS/PS-HS","RS-HS/RS-HK"}
    assert set(out["contrasts"])==pairs
    for label,stats in out["contrasts"].items():
        a,b=label.split("/")
        change=grouped[a]-grouped[b]
        for i in (0,1):
            for j,k in enumerate(LABELS):
                test(change[:,i,j],denominator,stats[k][i],5000)
            test(actual[a][:,i]-actual[b][:,i],actual[b][:,i],stats["work"][i],100)
    print(split,len(grouped),"profiles, all bridge and policy comparisons",flush=True)


if __name__=="__main__":
    scopes=inventory()
    rules=get(E/"rules.json")
    pins(rules,HERE/"minimax.py",S/"models.json",E/"fit.json.gz")
    previous=get(S/"models.json")
    for split in ("check","tune","fit"):
        verify(split,rules,previous)
