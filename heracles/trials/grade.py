#!/usr/bin/env python3
"""Signed, symmetric child scores; unchanged moves contribute zero."""
import argparse
import json
import random
import numpy as np
from campaign import deck, records, OUT
from judge import ledger, label


def decisions(name, split):
    n = 500 if split == "dev" else 2000
    path = OUT / name / f"{split}-0-{n}-102400.tsv"
    rows = list(records(path))
    assert [r["R"][0] for r in rows] == list(range(n))
    return [r["R"][-1] for r in rows]


def interval(data, keys):
    x = np.asarray(data)
    _, group = np.unique(keys, return_inverse=True)
    sizes = np.bincount(group)
    sums = np.bincount(group, x)
    rng = np.random.default_rng(321217)
    samples = []
    for _ in range(100):
        s = rng.integers(len(sizes), size=(100, len(sizes)))
        samples.extend(sums[s].sum(1) / sizes[s].sum(1))
    return np.round(np.percentile(samples, [2.5,97.5]), 3).tolist()


def compare(batch, control, arms, workers, blind=False, review=False):
    split = "blind" if blind else "dev"
    rows = deck(split)
    ordinary = len(rows)
    if not blind:
        rows += deck("stress")
    before = decisions(control, split)
    choices = {arm: decisions(arm, split) for arm in arms}
    pairs = {arm: [(i, "moves " + " ".join(row["moves"]+[a]), "moves " + " ".join(row["moves"]+[b]))
                   for i,(row,a,b) in enumerate(zip(rows, before, moves, strict=True)) if a != b]
             for arm, moves in choices.items()}
    tasks = [("sf", 15, x) for changes in pairs.values() for _,a,b in changes for x in (a,b)]
    prior = ledger()
    spent = sum(key[:2] == ("sf", 15) for key in prior)
    if not review:
        label(tasks, workers, batch, 4000 if blind else 10000-spent)
    data = ledger()
    signed = {}
    judge = {}
    for arm in arms:
        diff = np.zeros(len(rows))
        for i, a, b in pairs[arm]:
            base, cand = [data["sf",15,p] for p in (a,b)]
            assert "bound" not in (base[-1], cand[-1])
            diff[i] = 100*(base[1]-cand[1])
        signed[arm] = diff.tolist()
        high = sorted(pairs[arm], key=lambda t:-abs(diff[t[0]]))
        rng = random.Random(321217)
        sample = high[:50] + rng.sample(high[50:], min(50, max(0,len(high)-50)))
        judge[arm] = high if blind else sample
    extra = [("dem",14,p) for changes in judge.values() for _,a,b in changes for p in (a,b)]
    if not review:
        label(extra, workers, batch+"-judge", 4000 if blind else 2000-sum(k[0]=="dem" for k in data))
    data = ledger()
    result = {}
    for arm in arms:
        diff = np.array(signed[arm])
        d = diff[:ordinary]
        other = [(i,100*(data["dem",14,a][1]-data["dem",14,b][1])) for i,a,b in judge[arm]]
        disagreed = sum(diff[i]*v < 0 for i,v in other)
        values = dict(changed=sum(i < ordinary for i,_,_ in pairs[arm]),
                      margin=round(float(d.mean()), 4),
                      ci=interval(d,[r["cluster"] for r in rows[:ordinary]]),
                      plus=int((d >= 10).sum()), minus=int((d <= -10).sum()),
                      stress=None if blind else round(float(diff[ordinary:].mean()), 4),
                      judge_n=len(other), conflicts=int(disagreed),
                      judge_sum=round(sum(v for i,v in other),2))
        result[arm] = dict(stats=values, diff=signed[arm], other=other)
        print(arm, values, flush=True)
    (OUT / (batch + "-results.json")).write_text(json.dumps(result))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("batch")
    ap.add_argument("control")
    ap.add_argument("arms", nargs="+")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--blind", action="store_true")
    ap.add_argument("--review", action="store_true")
    compare(**vars(ap.parse_args()))
