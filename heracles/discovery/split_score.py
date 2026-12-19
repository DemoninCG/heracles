#!/usr/bin/env python3
"""D45. Attribute depth over all switch orders, with openings as the sampling unit."""
from collections import Counter, defaultdict
import itertools
from pathlib import Path
import sys

import numpy as np

from split_data import (ARMS, CAPS, CONTROLS, DATA, FIELDS, FLAGS, PILOT, PROBE, SEED,
                        chess, digest, git, load, panel, sample, save)
from cash_data import uci

READERS = ("A","Q","E")


def source(version):
    g = load(PILOT/"threshold/G.json")
    files = version["files"]
    assert files["G"]["search.c"]==g["changes"]["heracles/engine/search.c"]
    assert files["G"]["nnue_data.h"]==g["header"]
    import hashlib
    for name,h in files["S"].items():
        data = git("show","be3baf421f195e95f06735389a8c5ca48971d24e:heracles/engine/"+name)
        assert hashlib.sha256(data).hexdigest()==h
    flags = dict(split=FLAGS,plain=FLAGS,open=FLAGS+["-DGRAFT_AUDIT","-DIGNORE_PATH"],S=["-DRELEASE_PROBE"])
    for arm,options in flags.items():
        b = version["builds"][arm]
        assert b["flags"]==["gcc","-O3","-std=c99",*options]
        if arm!="split":
            assert b["probe"]==digest(PROBE)
            assert b["search"]==files["S" if arm=="S" else "G"]["search.c"]
    assert len(set(b["binary"] for b in version["builds"].values()))==4


def legal(row):
    b = chess.Board()
    for j,m in enumerate(row["moves"]):
        if j+2==len(row["moves"]):
            assert not b.is_game_over(claim_draw=True)
            warm = {v.uci() for v in b.legal_moves}
        b.push_uci(m)
    assert 40<=row["ply"]==b.ply()+1<=120 and b.turn!=row["black"]
    assert b.legal_moves.count()>=2 and not b.is_game_over(claim_draw=True)
    return warm,{v.uci() for v in b.legal_moves}


def answer(line,moves,cap):
    *steps,m,s,d,n = line.split()
    s,d,n = map(int,(s,d,n))
    assert m in moves and 0<n<=cap
    if len(moves)==1:
        assert (d,n)==(1,1) and not steps
    else:
        assert n>1 and len(steps)==d
        prev = 0
        for i,info in enumerate(steps,1):
            depth,score,end,move = info.split(":")
            assert int(depth)==i and -32768<=int(score)<32768
            assert prev<int(end)<=n and uci(int(move,16)) in moves
            prev = int(end)
    return (m,s,d,n)


def traffic(arm,values,work):
    d = dict(zip(FIELDS,values,strict=True))
    assert min(values)>=0 and d["denied_ab"]+d["denied_q"]<=work
    assert d["extra_ab"]+d["estimates"]<=d["denied_ab"] and d["extra_q"]<=d["denied_q"]
    assert d["raised_rfp"]+d["lost_rfp"]<=d["changed"]<=d["estimates"]
    for k,bit in (("extra_ab",1),("extra_q",2),("estimates",4)):
        assert not d[k] or ARMS.index(arm)&bit
    assert work!=1 or not any(values)
    return d


def audit_block(which):
    r = load(DATA/f"{which}.json")
    assert r["panel"]==digest(DATA/"panel.json") and r["fields"]==FIELDS and r["caps"]==list(CAPS)
    arms = ARMS+CONTROLS
    assert r["arms"]==list(arms)
    source(r["version"])
    if which=="transfer":
        assert r["version"]==load(DATA/"design.json")["version"]
        assert r["seal"]==digest(DATA/"seal.json")
    rows,forced = [],[]
    work = Counter()
    counts = {a:[Counter(),Counter()] for a in ARMS}
    records = iter(r["records"])
    for row in panel(which):
        moves = legal(row)
        if len(moves[0])==1:
            forced.append([row["idx"],row["leg"]])
        rec = {a:next(records) for a in arms}
        assert rec["G"]["answers"]==rec["plain"]["answers"]
        assert rec["F"]["answers"]==rec["open"]["answers"]
        target = {}
        for a,item in rec.items():
            assert len(item["stats"])==(2 if a in ARMS else 0)
            for i,(line,legal_set,cap) in enumerate(zip(item["answers"],moves,CAPS,strict=True)):
                z = answer(line,legal_set,cap)
                work[a] += z[3]
                if a in ARMS:
                    counts[a][i].update(traffic(a,item["stats"][i],z[3]))
                if i==1:
                    target[a] = z
        rows.append((row["idx"],target))
    assert next(records,None) is None and sum(work.values())==r["work"]<=len(rows)*sum(CAPS)*len(arms)
    for a,v in counts.items():
        assert all(bool(v[1][k])==bool(ARMS.index(a)&b) for k,b in zip(("extra_ab","extra_q","estimates"),(1,2,4)))
    return rows,dict(work),counts,forced


def effects(x):
    # x: twice mean completed depth for each opening. Sum six integer
    # marginals first so different attribution paths tie exactly.
    out = {k:x[:,i]-x[:,0] for i,k in enumerate(ARMS+("S",)) if i}
    total = np.zeros((len(x),3),dtype=int)
    for order in itertools.permutations(range(3)):
        mask = 0
        for i in order:
            z = mask|(1<<i)
            total[:,i] += x[:,z]-x[:,mask]
            mask = z
    assert np.array_equal(total.sum(axis=1),6*out["F"])
    for i,a in enumerate(READERS):
        out["omit_"+a] = x[:,7]-x[:,7^(1<<i)]
    pairs = {a+b:out[a+b]-out[a]-out[b] for a,b in itertools.combinations(READERS,2)}
    triple = out["F"]-sum(out[a] for a in READERS)-sum(pairs.values())
    for i,a in enumerate(READERS):
        check = 6*out[a]+3*sum(v for k,v in pairs.items() if a in k)+2*triple
        assert np.array_equal(check,total[:,i])
    out.update({"interaction_"+k:v for k,v in pairs.items()},interaction_AQE=triple)
    return {k:v/2 for k,v in out.items()} | {"share_"+a:total[:,i]/12 for i,a in enumerate(READERS)}


def score(which):
    rows,work,counts,forced = audit_block(which)
    groups = defaultdict(list)
    for idx,t in rows:
        groups[idx].append([t[k][2] for k in ARMS+("S",)])
    assert 24<=len(groups)<=32 and all(1<=len(v)<=2 for v in groups.values())
    x = np.array([(v+v)[:2] for v in groups.values()]).sum(axis=1)
    rng = np.random.default_rng(SEED)
    draws = rng.integers(len(x),size=(10000,len(x)))
    stats = {}
    for key,v in effects(x).items():
        stats[key] = dict(mean=float(v.mean()),ci=np.percentile(v[draws].mean(axis=1),[2.5,97.5]).tolist())
    details = {}
    for i,k in enumerate(ARMS+("S",)):
        changes = [sum(t[k][j]!=t["G"][j] for _,t in rows) for j in range(3)]
        details[k] = dict(depth=float(x[:,i].mean()/2),changes=changes,
                          deeper=sum(t[k][2]>t["G"][2] for _,t in rows),
                          short=sum(t[k][3]<CAPS[1] for _,t in rows))
    # Compare sums before dividing by 12 to avoid rounding tie breaks.
    def best(prefix):
        return max(READERS,key=lambda a:round(stats[prefix+a]["mean"]*len(x)*12))
    return dict(record=digest(DATA/f"{which}.json"),roots=len(rows),openings=len(groups),
                forced_warm=forced,counts=sum(work.values()),work=work,traffic=counts,
                details=details,effects=stats,isolated=best(""),omission=best("omit_"),top=best("share_"))


def seal():
    assert sample()==load(DATA/"panel.json")
    d = score("design")
    return dict(script=digest(Path(__file__)),panel=digest(DATA/"panel.json"),design=d,
                picks={k:d[k] for k in ("isolated","omission")})


def audit():
    r = seal()
    assert r==load(DATA/"seal.json")
    return r


def result():
    first = audit()
    a,b = first["design"],score("transfer")
    n = a["counts"]+b["counts"]
    assert n<=240000000
    old,new = a["isolated"],a["omission"]
    t = b["effects"]
    lead = t["share_"+new]["mean"]-t["share_"+old]["mean"]
    key = a["top"]
    def gates(d):
        v = d["effects"]
        share = v["share_"+key]
        return dict(leader=key==d["top"],benchmark=v["S"]["mean"]>=.35,full=v["F"]["mean"]>=.35,
                    magnitude=share["mean"]>=.25,interval=share["ci"][0]>0,alone=v[key]["mean"]>0)
    checks = dict(design=gates(a),transfer=gates(b))
    fund = all(all(v.values()) for v in checks.values())
    return dict(seal=digest(DATA/"seal.json"),transfer=b,counts=n,lead=lead,
                keep_omission=lead>=.1 and t[new]["mean"]>=t[old]["mean"],
                gates=checks,study=key if fund else None)


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["select"],["result"]):
        raise SystemExit("split_score.py [select|result] with assertions")
    if sys.argv[1:]==["select"]:
        assert not (DATA/"transfer.json").exists()
        path = DATA/"seal.json"
        r = seal()
        save(path,r)
        print(r["picks"])
        block = r["design"]
    else:
        path = DATA/"result.json"
        r = result()
        if sys.argv[1:]:
            save(path,r)
        else:
            assert r==load(path)
        print({k:v for k,v in r.items() if k!="transfer"})
        block = r["transfer"]
    print({k:v for k,v in block.items() if k not in ("work","traffic")})
    print(digest(path))
