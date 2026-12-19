#!/usr/bin/env python3
"""D25. Use the frozen D23 fit, replacing only the partition of its input rows."""
import hashlib
import multiprocessing as mp
from pathlib import Path
import sys
import time
from unittest.mock import patch

import numpy as np

import capacity as c
from islands import TAIL, groups, variant, verify_classes
from recovery_data import validated
from recovery_route import DATA, LOCK, PARENT, SLOTS, audit, digest, load, save


def config():
    old = load(PARENT/"fit.json")
    assert all(old[k]==v for k,v in c.current().items())
    assert old["seeds"]==list(c.SEEDS) and old["n"]==c.N_TRAIN and old["epochs"]==c.EPOCHS
    assert old["batch"]==c.BATCH==4096 and c.N_TRAIN%c.BATCH==0
    return dict(trainer=digest(Path(__file__)),parent=digest(PARENT/"fit.json"),lock=digest(LOCK),
                seal=digest(DATA/"seal.json"),windows=digest(DATA/"windows.json"),workers=5,
                proposals=load(DATA/"routes.plan")["config"]["candidates"],compiled=old["compiled"])


def classes(ids):
    # Materialize before redirecting groups(): the refiner itself relies
    # on the original D23 partition.
    refined = list(groups(set(ids)))
    return patch.object(c,"groups",lambda:iter(refined))


def preflight(ids):
    expected = variant(ids)
    with classes(ids):
        initial = c.design("J",TAIL)
        for x,y in zip(initial,expected,strict=True):
            np.testing.assert_array_equal(x,y)
        checks = c.constraints(initial[0],"J",TAIL)
        assert checks["safe"]
    return dict(edges=verify_classes(ids),initial=checks,
                matrices=[hashlib.sha256(a.tobytes()).hexdigest() for a in initial])


def train(job):
    slot,seed = job
    ids = load(DATA/slot/"fit.json")["ids"]
    with classes(ids),patch.object(c,"DATA",DATA/slot):
        c.train(("J",seed,TAIL))


def fit():
    t0 = time.monotonic()
    audit()
    validated()
    cfg = config()
    assert list(cfg["proposals"])==list(SLOTS)
    assert digest(c.WORK/"capacity.so")==cfg["compiled"]
    rows = c.inputs()
    for k in SLOTS:
        ids = cfg["proposals"][k]["ids"]
        initial = preflight(ids)
        initial.update(ids=ids,forward=c.Kernel().test(variant(ids)[0],rows[:8192]))
        (DATA/k).mkdir()
        save(DATA/k/"fit.json",initial)
    save(DATA/"fit.json",cfg)
    start = time.monotonic()
    jobs = [(k,s) for s in c.SEEDS for k in SLOTS]
    with mp.get_context("spawn").Pool(cfg["workers"]) as pool:
        pool.map(train,jobs)
    seconds = round(time.monotonic()-start,3)
    updates = len(rows)*c.EPOCHS*len(jobs)
    assert updates==52428800
    save(DATA/"elapsed.json",dict(preflight=round(start-t0,3),training=seconds,updates=updates))
    print("D25",len(jobs),"fits",updates,"updates",seconds,"s")


if __name__=="__main__":
    if not __debug__ or sys.argv[1:]!=["fit"]:
        raise SystemExit("use recovery_fit.py fit with assertions enabled")
    fit()
