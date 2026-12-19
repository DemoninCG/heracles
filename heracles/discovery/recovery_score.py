#!/usr/bin/env python3
"""D25. Replay all fits, the prospective nominations and the fixed escalation gate."""
from collections import defaultdict
from pathlib import Path
from statistics import mean
import sys
import time

import numpy as np

import capacity as c
from capacity_score import metrics
from islands import TAIL, variant
from recovery_data import SUITES, validated
from recovery_fit import classes, config, preflight
from recovery_route import ARMS, DATA, MODE, PARENT, SLOTS, audit, digest, jobs, load, save

CONTROLS = ("D","J","H")
PRIMARY = "G3"


def validate_rows(initial,net,ids):
    """Reconstruct classes from board coordinates, without the refiner or its index map."""
    groups = defaultdict(list)
    for row in range(768):
        pc,s = divmod(row,64)
        side,kind = divmod(pc,6)
        if kind in (0,5):
            continue
        file = s%8
        rank = s//8 if side==0 else 7-s//8
        ix = 32*(kind-1)+4*rank+(0,1,2,3,3,2,1,0)[file]
        color = (s//8+file)%2 if kind==2 else 0
        groups[pc,color,ix if ix in ids else None].append(row)
    source = c.parts(c.native())[0].astype(int)
    start = c.parts(initial)[0]
    fitted = c.parts(net)[0]
    for group in groups.values():
        sub = np.ix_(group,TAIL)
        # Minimize exact distance to a rational mean, lower symbol on ties.
        diff = np.abs(c.PALETTE.astype(int)[:,None]*len(group)-source[sub].sum(0))
        expected = c.PALETTE[diff.argmin(0)]
        assert (start[sub]==expected).all() and (fitted[sub]==fitted[group[0],TAIL]).all()
    return len(groups)


def score(net,old,fresh,kernel):
    row = metrics(net,old,kernel)
    row["fresh"] = metrics(net,fresh,kernel)
    for panels,results in ((old,row),(fresh,row["fresh"])):
        for k in SUITES:
            a = panels[k]
            _,cp = c.predict(a,*c.reference(net))
            flips = (a["ref"]>=a["beta"])!=(cp>=a["beta"])
            r = results[k]
            assert int(flips.sum())==r["now_cut"]+r["now_open"]
            n = np.bincount(a["root"])
            f = np.bincount(a["root"],weights=flips)
            r["root_rate"] = float((f[n>0]/n[n>0]).mean())
            r["per_root"] = f.astype(int).tolist()
    return row


def matched(verify):
    cfg = config()
    assert cfg==load(DATA/"fit.json")
    fresh = validated()
    old = dict(np.load(PARENT/"panels.npz"))
    if verify:
        assert digest(c.WORK/"capacity.so")==cfg["compiled"]
    kernel = c.Kernel() if verify else None
    controls = load(PARENT/"result.json")["models"]
    results = {}
    for k in (*CONTROLS,*SLOTS):
        control = k in CONTROLS
        folder = PARENT if control else DATA/k
        arm = k if control else "J"
        if control:
            p,index,sign = c.design(arm,TAIL)
        else:
            ids = cfg["proposals"][k]["ids"]
            header = load(folder/"fit.json")
            assert header["ids"]==ids and all(header[f]==v for f,v in preflight(ids).items())
            p,index,sign = variant(ids)
            if verify:
                assert kernel.test(p,c.inputs()[:8192])==header["forward"]
            results[k] = score(p,old,fresh,kernel)
            assert results[k]["late"]["rate"]==cfg["proposals"][k]["rate"]
        for seed in c.SEEDS:
            stem = arm+str(seed)
            dest = folder/stem
            info = load(dest/"fit.json")
            assert info["protocol"]==digest(folder/"fit.json") and info["model"]==digest(dest/"model.npz")
            assert info["arm"]==arm and info["seed"]==seed and info["tail"]==TAIL
            assert len(info["loss"])==c.EPOCHS+1 and info["steps"]*c.BATCH==c.N_TRAIN*c.EPOCHS
            net = np.load(dest/"model.npz")["p"]
            assert net.shape==p.shape and net.dtype==p.dtype
            np.testing.assert_array_equal(net,net[index]*sign)
            if control:
                checks = c.constraints(net,arm,TAIL)
            else:
                with classes(ids):
                    checks = c.constraints(net,arm,TAIL)
            assert checks==info["checks"]
            row = score(net,old,fresh,kernel)
            row.update(checks=checks,log=digest(dest/"fit.json"))
            if control:
                for field,expected in controls[stem].items():
                    if field in SUITES:
                        assert all(row[field][f]==v for f,v in expected.items())
                    else:
                        assert row[field]==expected
            else:
                row["classes"] = validate_rows(p,net,ids)
            results[f"{k}:{seed}"] = row
    return results


def gates(models,k,seed):
    net,d,h,j = [models[f"{arm}:{seed}"] for arm in (k,"D","H","J")]
    delta = {f"vs_{arm}":net["visits"]["rmse"]-ctrl["visits"]["rmse"] for arm,ctrl in (("h",h),("d",d))}
    mapped = net["visits"]["mse"]-d["visits"]["mse"]
    flips,better = {},{}
    for tag in ("old","fresh"):
        a,b,p = [r if tag=="old" else r[tag] for r in (net,d,j)]
        flips[tag] = {s:a[s]["rate"]-b[s]["rate"] for s in SUITES}
        better[tag] = a["late"]["rate"]<p["late"]["rate"]
    ok = net["checks"]["safe"] and delta["vs_h"]<0 and delta["vs_d"]<=10 and mapped<=1
    ok = ok and all(better.values()) and all(max(v.values())<=.02 for v in flips.values())
    return dict(**delta,safe=net["checks"]["safe"],mapped=mapped,flips=flips,beats_J_late=better,passed=ok)


def decision(models,choices):
    def rate(k,seed,suite):
        return models[f"{k}:{seed}"]["fresh"][suite]["rate"]
    avg = {k:mean(rate(k,s,"late") for s in c.SEEDS) for k in SLOTS}
    best,worst = min(avg.values()),max(avg.values())
    routers = {}
    for mode,records in choices.items():
        by_arm = {}
        for arm,names in records.items():
            regrets = [100*(avg.get(k,worst)-best) for k in names]
            by_arm[arm] = dict(choices=names,missed=names.count(None),regrets=regrets,mean_pp=mean(regrets))
        routers[mode] = dict(arms=by_arm,model_mean_pp=mean(by_arm[a]["mean_pp"] for a in ARMS))
    def chosen(mode,seed,suite):
        return mean(rate(k,seed,suite) for k in choices[mode]["H"])
    delta = [{k:chosen("windows",s,k)-chosen("base",s,k) for k in SUITES} for s in c.SEEDS]
    keep = (all(d["late"]<0 and d["ordinary"]<=0 for d in delta)
            and routers["windows"]["model_mean_pp"]<=routers["base"]["model_mean_pp"])
    gates_by_slot = {k:[gates(models,k,s) for s in c.SEEDS] for k in SLOTS}
    return dict(mean_late=avg,uniform_pp=100*(mean(avg.values())-best),routers=routers,
                h_change=delta,keep_probe=keep,primary=PRIMARY,gates=gates_by_slot,
                implement=all(r["passed"] for r in gates_by_slot[PRIMARY]))


def costs():
    totals = {}
    for arm in ARMS:
        rows = [load(DATA/f"{a}-{i}-{m}.json")["response"] for a,i,m in jobs() if a==arm]
        totals[arm] = dict(calls=len(rows),errors=sum("error" in y for y in rows),
                           seconds=round(sum(r["seconds"] for r in rows),3),
                           input_bytes=sum(r["input_bytes"] for r in rows),
                           usd=None if any(r.get("usd") is None for r in rows) else sum(r["usd"] for r in rows))
    return totals


def analyze(verify=False):
    choices = audit()["choices"]
    assert tuple(choices)==MODE
    models = matched(verify)
    return dict(models=models,decision=decision(models,choices),costs=costs(),scorer=digest(Path(__file__)),
                inputs={k:digest(DATA/k) for k in ("fit.json","elapsed.json","seal.json","windows.json")})


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["verify"]):
        raise SystemExit("use recovery_score.py [verify] with assertions enabled")
    t0 = time.monotonic()
    run = len(sys.argv)>1
    result = analyze(run)
    path = DATA/"result.json"
    if run:
        save(path,dict(**result,seconds=round(time.monotonic()-t0,3)))
    else:
        prior = load(path)
        assert prior.pop("seconds")>0 and prior==result
    print("slot:shuffle visits_RMSE old_late% new_late% old_ord% new_ord% root_new_late%")
    for name,row in result["models"].items():
        rates = [v[k]["rate"] for k in SUITES for v in (row,row["fresh"])]
        print(name,round(row["visits"]["rmse"],4),*(round(r*100,4) for r in rates+[row["fresh"]["late"]["root_rate"]]))
    print(result["costs"])
    for k,v in result["decision"].items():
        print(k,v if k!="gates" else v[PRIMARY])
