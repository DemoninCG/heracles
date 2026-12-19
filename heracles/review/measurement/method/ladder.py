"""F1 questions Q1-Q3 and F2's screen grading, from the factorial results (plans).

Use: python -B ladder.py OUT.json F1/F1-16k-result.json F1/F1-98k-result.json \
                                  [F2/F2-16k-result.json F2/F2-98k-result.json]
"""
import json
import math
from pathlib import Path
import sys

import numpy as np
from scipy import optimize, stats

# Q1 priors (F1 plan): one-at-a-time effects against X01, Elo and SE.
PRIOR = {16384: {"G8": (-21.4, 11.2), "K90T8": (22.1, 12.0)},
         98304: {"G8": (-37.0, 14.3), "K90T8": (13.1, 12.6), "THETA": (4.11, 3.01),
                 "SPC": (3.30, 3.08), "DRAW": (0.98, 2.93), "ALPHARED1": (-0.87, 3.10)}}
LMRDS_PRIOR = (-6.67, 3.94)   # reported only: its SPRT stopped early at H0


def consistency(res):
    rows, chi2 = {}, 0.0
    for f, (p, ps) in PRIOR[res["nodes"]].items():
        e = res["effects"][f]
        z = (e["elo"]-p)/math.hypot(e["se"], ps)
        rows[f] = dict(f1=e["elo"], f1_se=e["se"], prior=p, prior_se=ps, z=round(z, 2))
        chi2 += z*z
    df = len(rows)
    p = float(stats.chi2.sf(chi2, df))
    ok = p >= 0.01 and all(abs(r["z"]) <= 3.29 for r in rows.values())
    out = dict(chi2=round(chi2, 2), df=df, p=round(p, 4), consistent=ok, factors=rows)
    if res["nodes"] == 98304:
        e = res["effects"]["LMRDS"]
        out["LMRDS_reported_only"] = dict(f1=e["elo"], prior=LMRDS_PRIOR[0],
                                          z=round((e["elo"]-LMRDS_PRIOR[0])/math.hypot(e["se"], LMRDS_PRIOR[1]), 2))
    return out


def deming(x, sx, y, sy):
    """Through-origin slope b for y = b x with errors in both (known SEs); parametric bootstrap CI."""
    def b_hat(x, y):
        f = lambda b: np.sum((y-b*x)**2/(sy**2+b*b*sx**2))
        return optimize.minimize_scalar(f, bounds=(-5, 5), method="bounded").x
    b = b_hat(x, y)
    rng = np.random.default_rng(20261219)
    boots = [b_hat(x+rng.normal(0, sx), y+rng.normal(0, sy)) for _ in range(2000)]
    return float(b), [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))]


def ladder(pairs):
    """pairs: {label: (e16, se16, e98, se98)} -> Q2 rules (a), (b) and the slope."""
    a_fail = [k for k, (e16, s16, e98, s98) in pairs.items()
              if abs(e98/s98) >= 2.58 and math.copysign(1, e16) != math.copysign(1, e98)]
    b_fail = [k for k, (e16, s16, e98, s98) in pairs.items()
              if abs(e16/s16) >= 2.58 and abs(e98/s98) >= 1.96 and math.copysign(1, e16) != math.copysign(1, e98)]
    v = np.array(list(pairs.values()), float)
    slope, ci = deming(v[:, 0], v[:, 1], v[:, 2], v[:, 3])
    return dict(rule_a_failures=a_fail, rule_b_failures=b_fail, adopt_16k=not a_fail and not b_fail,
                slope_98_on_16=round(slope, 3), slope_ci95=[round(c, 3) for c in ci],
                pairs={k: [round(x, 2) for x in p] for k, p in pairs.items()})


def screen(r16, r98):
    """F2 decision 3: select positive 16k estimates with z16 >= 1; grade against 98k."""
    sel = [f for f, e in r16["effects"].items() if e["elo"] > 0 and e["z"] >= 1]
    pos98 = [f for f, e in r98["effects"].items() if e["ci95"][0] > 0]
    return dict(selected_at_16k=sel, positive_at_98k=pos98,
                found=[f for f in pos98 if f in sel], missed=[f for f in pos98 if f not in sel],
                false_picks=[f for f in sel if r98["effects"][f]["elo"] <= 0])


def main(dest, *paths):
    res = [json.loads(Path(p).read_text()) for p in paths]
    f16, f98 = res[0], res[1]
    out = dict(Q1={"16k": consistency(f16), "98k": consistency(f98)})
    pairs = {f: (f16["effects"][f]["elo"], f16["effects"][f]["se"], f98["effects"][f]["elo"], f98["effects"][f]["se"])
             for f in f16["effects"]}
    out["Q2_F1"] = ladder(pairs)
    n16, n98 = f16["effects"]["NODES"], f98["effects"]["NODES"]
    out["Q3"] = {k: dict(sqrt2_nodes=e["elo"], se=e["se"], per_doubling=round(2*e["elo"], 1),
                         per_1pct_speed=round(e["elo"]*math.log2(1.01)/0.5, 3))
                 for k, e in (("16k", n16), ("98k", n98))}
    if len(res) == 4:
        g16, g98 = res[2], res[3]
        both = dict(pairs)
        for f in g16["effects"]:
            both[f"F2:{f}"] = (g16["effects"][f]["elo"], g16["effects"][f]["se"],
                               g98["effects"][f]["elo"], g98["effects"][f]["se"])
        out["ladder_F1_F2"] = ladder(both)
        out["screen_F2"] = screen(g16, g98)
    Path(dest).write_text(json.dumps(out, indent=1)+"\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
