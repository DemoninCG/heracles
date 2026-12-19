#!/usr/bin/env python3
"""D23 independent integer and decision replay. No teacher or build inputs for replay."""
import hashlib
from pathlib import Path
import sys

import numpy as np

from capacity import (ARMS, BATCH, DATA, EPOCHS, Kernel, N_TRAIN, SEEDS, WORK, constraints,
                      current, design, digest, load, native, pin, predict, prob, reference, save, targets)


def losses(rows,cp):
    roots = rows["root"]
    w = 1/np.bincount(roots)[roots]
    w /= w.sum()
    def mean(a):
        return float(np.sum(w*a))
    y = rows["ref"].astype(float)
    diff = cp-y
    return dict(n=len(cp),roots=len(np.unique(roots)),rmse=mean(diff**2)**.5,
                mean=mean(diff),tail50=mean(abs(diff)>=50),
                slope=mean((y-mean(y))*(cp-mean(cp)))/mean((y-mean(y))**2),
                mse=1e4*mean((prob(cp)-targets(rows))**2))


def thresholds(rows,cp):
    old = rows["ref"]>=rows["beta"]
    new = cp>=rows["beta"]
    error = cp-rows["ref"]
    return dict(n=len(cp),roots=len(np.unique(rows["root"])),old=int(old.sum()),
                now_cut=int((~old&new).sum()),now_open=int((old&~new).sum()),
                rate=float((old!=new).mean()),rmse=float(np.mean(error**2)**.5))


def metrics(p,panels,kernel):
    result = {}
    for k,rows in panels.items():
        q,cp = predict(rows,*reference(p))
        sha = hashlib.sha256(cp.astype("<i4").tobytes()+q.tobytes()).hexdigest()
        if kernel is not None:
            assert kernel.test(p,rows)==sha
        if k in ("ordinary","late"):
            result[k] = thresholds(rows,cp)
        else:
            result[k] = losses(rows,cp)
            if k=="visits":
                for j in (0,1):
                    mask = rows["kind"]==j
                    result["visits"+str(j)] = losses(rows[mask],cp[mask])
        result[k]["sha"] = sha
    return result


def decision(info,results):
    def criteria(seed):
        def row(k):
            return results[k+str(seed)]
        def err(k):
            return row(k)["visits"]["rmse"]
        ok = info["selection"]["greedy"] and row("J")["checks"]["safe"]
        for k in "FU":
            ok &= err("J")<=.9*err(k) and row("J")["ordinary"]["rate"]<=row(k)["ordinary"]["rate"]
        return dict(greedy=ok,rows_cost_more=err("W")>err("O"),
                    joint_order=sorted("JUF",key=err))
    verdicts = [criteria(seed) for seed in SEEDS]
    method = "J" if all(v["greedy"] for v in verdicts) else "F"
    for seed,record in zip(SEEDS,verdicts,strict=True):
        joint,dense,h = [results[k+str(seed)] for k in (method,"D","H")]
        record.update(safe=joint["checks"]["safe"],
                      vs_h=joint["visits"]["rmse"]-h["visits"]["rmse"],
                      vs_d=joint["visits"]["rmse"]-dense["visits"]["rmse"],
                      mapped=joint["visits"]["mse"]-dense["visits"]["mse"],
                      flips=[joint[s]["rate"]-dense[s]["rate"] for s in ("ordinary","late")])
        record["pass"] = (record["safe"] and record["vs_h"]<0 and record["vs_d"]<=10
                          and record["mapped"]<=1 and max(record["flips"])<=.02)
    initial = sorted("JUF",key=lambda k:results[k]["visits"]["rmse"])
    return dict(method=method,initial_order=initial,seeds=verdicts,larger_fit=all(v["pass"] for v in verdicts))


def analyze(verify=False):
    data = load(DATA/"data.json")
    assert data["inputs"]==pin() and digest(DATA/"panels.npz")==data["panels"]
    panels = dict(np.load(DATA/"panels.npz"))
    for rows in panels.values():
        _,cp = predict(rows,*reference(native()))
        np.testing.assert_array_equal(cp,rows["ref"])
    f = DATA/"fit.json"
    config = load(f)
    assert all(config[k]==v for k,v in current().items())
    assert config["n"]==N_TRAIN and config["epochs"]==EPOCHS and config["batch"]==BATCH
    assert config["arms"]==ARMS and config["seeds"]==list(SEEDS)
    if verify:
        assert digest(WORK/"capacity.so")==config["compiled"]
    kernel = Kernel() if verify else None
    lanes = config["selection"]["lanes"]
    results = {}
    for arm in ARMS:
        tail = lanes.get(arm,lanes["J"])
        p,index,sign = design(arm,tail)
        results[arm] = metrics(p,panels,kernel)
        for seed in SEEDS:
            name = arm+str(seed)
            folder = DATA/name
            info = load(folder/"fit.json")
            assert info["protocol"]==digest(f) and info["model"]==digest(folder/"model.npz")
            assert info["arm"]==arm and info["seed"]==seed and info["tail"]==tail
            assert len(info["loss"])==EPOCHS+1 and info["steps"]*BATCH==N_TRAIN*EPOCHS
            net = np.load(folder/"model.npz")["p"]
            np.testing.assert_array_equal(net,net[index]*sign)
            assert constraints(net,arm,tail)==info["checks"]
            results[name] = dict(metrics(net,panels,kernel),checks=info["checks"],log=digest(folder/"fit.json"))
    return dict(fits=digest(f),scorer=digest(Path(__file__)),models=results,decision=decision(config,results))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["verify"]):
        raise SystemExit("use capacity_score.py [verify] with assertions enabled")
    run = len(sys.argv)>1
    result = analyze(run)
    path = DATA/"result.json"
    if run:
        save(path,result)
    else:
        assert result==load(path)
    print("arm rmse slope >=50% mapped_mse ordinary_flip% late_flip% old_rmse")
    for arm,s in result["models"].items():
        v = s["visits"]
        print(arm,*(round(x,4) for x in (v["rmse"],v["slope"],v["tail50"]*100,v["mse"],
                                       s["ordinary"]["rate"]*100,s["late"]["rate"]*100,s["drift"]["rmse"])))
    print(result["decision"])
