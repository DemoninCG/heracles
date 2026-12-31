"""The links between FIDE 1986, FIDE 1998, FIDE today, CCRL 40/15, USCF 1986 and British grades of 1986, in one table.  python scales.py   (writes scales.json)

  FIDE 1986 -> 1998    combine.py (all evidence)
  FIDE 1998 -> today   players of 1993-2003 against players of 2025-26 with the same quality of moves, measured here (Stockfish 19; Stockfish 10 printed as a check)
                       (its slope is weak: leaving out players below 2100 or using one Heracles version as the yardstick moves 2200 by up to 90, 2500 by 25)
  CCRL -> FIDE today   five CCRL engines and Heracles 3.3 and 3.6: moves/ccrl_line.json, with the marks at five times the search (moves/ccrl_deep/), on the level of combine.py
  FIDE -> USCF         uscf/curve_us.json, January 1986-91
  FIDE -> British      uscf: 1983-84 (sccu.py) and 1994-97 (curve_uk.json); 1986 lies a fifth of the way between them (J)
"""
import collections, json, sys
from pathlib import Path
import numpy as np
sys.argv = sys.argv[:1]; H = Path(__file__).resolve().parent; sys.path.insert(0, str(H / "moves")); import ccrl_line as Q
L = lambda f: map(json.loads, open(H / "moves" / f)); rng = np.random.default_rng(5); N = 400; AT = np.arange(2200, 2701, 100)


def curve(t, own, ref):                                                   # era86.py: log(own loss / Heracles' loss in the same positions) = a + b t
    w = np.vstack([np.ones(len(t)), t]); ab = np.array([np.log(own.sum() / ref.sum()), -.1])
    for _ in range(40):
        m = np.exp(ab @ w) * ref; st = np.linalg.solve((w * m) @ w.T, w @ (own - m)); ab = ab + st
        if abs(st).max() < 1e-9: break
    return ab


def humans(name, scale):
    pos = {r["id"]: r for f in ("positions.jsonl", "positions_86.jsonl") for r in L(f) if r["kind"] != "machine"}; her = collections.defaultdict(dict)
    for f in ("moves.jsonl", "moves_86.jsonl"):
        for r in L(f): her[r["engine"]][r["id"]] = r["move"]
    E = lambda c: 1 / (1 + np.exp(-np.clip(c, -3000, 3000) / scale)); Z = []
    for f in (name + ".jsonl", name + "_86.jsonl"):
        for r in L(f):
            i, v = r["id"], r["values"]
            if i not in pos: continue
            b = E(max(v.values())); p = pos[i]
            if .05 < b < .95: Z.append((p["kind"], (p["rating"] - 2400) / 100, p["game"], b - E(v[p["move"]]), b - (E(v[her["h33"][i]]) + E(v[her["h36"][i]])) / 2))
    kind = np.array([z[0] for z in Z]); t, own, ref = (np.array([z[k] for z in Z], float) for k in (1, 3, 4)); g = np.unique([z[2] for z in Z], return_inverse=True)[1]; P = {}
    for k in ("y86", "old", "human"): i = np.flatnonzero(kind == k); o = i[np.argsort(g[i], kind="stable")]; P[k] = np.split(o, np.flatnonzero(np.diff(g[o])) + 1)

    def stat(draw):
        q = {k: (lambda i: curve(t[i], own[i], ref[i]))(draw(p)) for k, p in P.items()}; x = (AT - 2400) / 100
        to = lambda a, b: 2400 + 100 * (q[a][0] + q[a][1] * x - q[b][0]) / q[b][1] - AT
        return np.r_[to("y86", "old"), to("old", "human"), to("y86", "human")]
    x = stat(np.concatenate); B = np.array([stat(lambda p: np.concatenate([p[j] for j in rng.integers(len(p), size=len(p))])) for _ in range(N)])
    for k, lab in enumerate(("1986 -> 1998", "1998 -> today", "1986 -> today")): print(f"  {name:10s} {lab:14s}", "  ".join(f"{r}: {d:+.0f}+-{s:.0f}" for r, d, s in zip(AT, x[6 * k:6 * k + 6], B.std(0)[6 * k:6 * k + 6])))
    return x, B


US86, US98 = (json.load(open(H / "uscf/curve_us.json"))[k] for k in ("uscf_1986_91", "uscf_1998"))
UK95 = json.load(open(H / "uscf/curve_uk.json"))["british_1994_97"]; UK84 = np.array([-31, -26, -20, -15, -9, -4, 2.]); UKSE = np.array([20, 17, 13, 9, 6, 7, 10.])     # sccu.py
W86, WSD = .2, .15                                                        # J: where 1986 lies between the two British curves


def uscf(f):
    """USCF less FIDE in 1986. FIDE listed nobody below 2200 then: from there down the shape of 1998, joined at 2200 (as uscf/anchors.py)."""
    if f >= 2200: return np.interp(f, US86["at"], US86["offset"])
    return np.interp(f, US98["at"], US98["offset"]) - np.interp(2200, US98["at"], US98["offset"]) + np.interp(2200, US86["at"], US86["offset"])


british = lambda f: np.interp(f, UK95["at"], (1 - W86) * UK84 + W86 * np.array(UK95["offset"])); british_se = lambda f: np.interp(f, UK95["at"], np.hypot(UKSE, WSD * (np.array(UK95["offset"]) - UK84)))


def ccrl_line():
    """FIDE today = a + k CCRL, and its error at any CCRL: the engines' scatter, and the level and gain of combine.py."""
    r = json.load(open(H / "moves/ccrl_deep/deepraw.json"))["sf19"]; O = json.load(open(H / "combine.json")); f3, f6 = O["3.3"]["fide_today"], O["3.6"]["fide_today"]
    s3, s6, sg = O["3.3"]["sd_today"], O["3.6"]["sd_today"], O["gain"]["sd_today"]; cov = (s3 ** 2 + s6 ** 2 - sg ** 2) / 2; u = lambda x: (x - r["h33"]) / (r["h36"] - r["h33"])
    y = {e: f3 + (f6 - f3) * u(r[e]) for e in r}; c = np.array([Q.CCRL[e][0] for e in y], float); v = np.array(list(y.values())); q, V, tau = Q.line(c, v, np.full(len(v), 27.), 1)
    k, a = q[1] / 400, q[0] - 6.5 * q[1]

    def se(x):
        w = (a + k * x - f3) / (f6 - f3); z = np.array([1, (x - 2600) / 400]); return (((1 - w) * s3) ** 2 + (w * s6) ** 2 + 2 * w * (1 - w) * cov) ** .5, (z @ V @ z) ** .5
    return a, k, se, {e: (int(Q.CCRL[e][0]), round(y[e]), round(y[e] - a - k * Q.CCRL[e][0])) for e in y}


if __name__ == "__main__":
    print("Drift between eras, same quality of moves"); x, B = humans("judge", 125); humans("judge_sf10", 119); d = x[6:12]; dse = B.std(0)[6:12]
    c = json.load(open(H / "combine.json"))["drift_1986_98"]; to98 = lambda f: f + c["d0"] + c["d1"] * (f - c["centre"]) / 100
    p = np.polyfit(AT, d, 1); now = lambda f: to98(f) + np.polyval(p, to98(f)); a, k, se, E = ccrl_line()
    print(f"FIDE today = {k:.3f} x CCRL {a:+.0f}"); [print(f"  {e:16s} CCRL {v[0]}  FIDE today {v[1]}  off the line {v[2]:+d}") for e, v in sorted(E.items(), key=lambda t: t[1])]
    for q in (2300, 2500, 2700, 2950, 3649): print(f"  CCRL {q}: {a + k * q:.0f} +- {np.hypot(*se(q)):.0f} (level {se(q)[0]:.0f}, line {se(q)[1]:.0f}); one engine about +-35 more")
    T = []; print("\nFIDE 1986  USCF 1986  British Elo (grade) 1986  FIDE 1998  FIDE today  CCRL 40/15")
    for f in range(1900, 2701, 50):
        us = uscf(f) if f <= 2600 else None; b = f + british(f) if f <= 2500 else None; new = f >= 2200; cc = (now(f) - a) / k
        T.append(dict(fide_1986=f, uscf_1986=None if us is None else round(f + us), british_1986=None if b is None else round(b), grade_1986=None if b is None else round((b - 600) / 8), fide_1998=round(to98(f)) if new else None, fide_today=round(now(f)) if new else None, ccrl=round(cc) if new and cc > 2150 else None))
        print("  ".join(f"{str(v):>9}" for v in T[-1].values()), "" if b is None else f"  British +-{british_se(f):.0f}")
    print("\nCheck of the CCRL line by the 705 games against FIDE-rated people (human/), brought to today by the drift above")
    X = json.load(open(H / "human/crosswalk.json")); g = lambda c: 2535.96 + .55052 * (X["a"] + X["b"] * (c - X["centre"]) - 2500)
    for q in (2300, 2500, 2700, 2950): print(f"  CCRL {q}: 1998 {g(q):.0f} -> today {g(q) + np.polyval(p, g(q)):.0f}; the line {a + k * q:.0f}")
    json.dump(dict(ccrl_to_today=dict(a=a, k=k), engines=E, drift_1998_today=dict(at=AT.tolist(), change=d.tolist(), se=dse.tolist()), drift_1986_98=c, table=T), open(H / "scales.json", "w"), indent=1)
