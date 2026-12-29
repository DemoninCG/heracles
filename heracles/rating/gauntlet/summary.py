"""CCRL 40/15 rating of a gauntlet run: maximum likelihood against the listed ratings, error from resampling opening pairs.  python summary.py runs/h36.jsonl"""
import json, sys
from pathlib import Path
import numpy as np
from scipy.optimize import brentq

E = json.load(open(Path(__file__).with_name("engines.json"))); E = {k: v["ccrl"] for k, v in E.get("engines", E).items() if isinstance(v, dict) and "ccrl" in v}
R = [json.loads(l) for l in open(sys.argv[1])]
o = np.array([E[r["engine"]][0] for r in R], float); s = np.array([r["score"] for r in R]); p = lambda x, o: 1 / (1 + 10 ** ((o - x) / 400))
rate = lambda q: brentq(lambda x: (p(x, o[q]) - s[q]).sum(), 1000, 4000); x = rate(np.arange(len(R)))
key = np.unique([f"{r['engine']} {r['line']}" for r in R], return_inverse=True)[1]; idx = [np.flatnonzero(key == k) for k in range(key.max() + 1)]; rng = np.random.default_rng(1)
sd = np.std([rate(np.concatenate([idx[i] for i in rng.integers(len(idx), size=len(idx))])) for _ in range(1000)])
print(f"{len(R)} games, +{(s == 1).sum()} ={(s == .5).sum()} -{(s == 0).sum()}, {s.mean():.1%} against a mean of {o.mean():.0f}: CCRL {x:.0f} +- {sd:.0f}")
for e in sorted(set(r["engine"] for r in R), key=lambda e: E[e][0]):
    m = np.array([r["engine"] == e for r in R]); print(f"  {e:16s} {E[e][0]}  {s[m].sum():4.1f} / {m.sum()}  expected {p(x, o[m]).sum():4.1f}")
