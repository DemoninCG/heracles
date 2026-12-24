"""Read-only audit and design calculations for pool.md. Python 3.9+, standard library.
Run with python3 -B pool-check.py [/path/to/chessmaster]. No engine is launched.
Only the opening counts, saved fit and historical crosstable scores are data.
The transport, sweep and sample-size calculations are conditional illustrations.
"""
import json
import math
import sys
from collections import Counter
from pathlib import Path

cm = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/home/corban/chessmaster")
root = cm / "eval/runs/anchor_rr_chess"
fit = json.loads((root / "fit_27nov_human_b/ratings.json").read_text())
anchors = set(fit["anchors"])
h = fit["human_scale"]
k, a, nu = h["kappa"], h["white_advantage_elo"][0], math.exp(h["ln_nu"])
top = {"montreux", "risc2500", "port32t"}
adj = {}
for path in (root / "adjudication/adjudications").glob("*.json"):
    rec = json.loads(path.read_text())
    adj[rec.get("gid")] = rec.get("verdict")
openings, top_openings, top_scores = Counter(), Counter(), Counter()
for path in (root / "games").glob("*.json"):
    rec = json.loads(path.read_text())
    pair = {rec.get("white"), rec.get("black")}
    if rec.get("end") is None or not pair <= anchors:
        continue
    outcome = rec.get("result") or {"white win": "1-0", "black win": "0-1",
                                    "draw": "1/2-1/2"}.get(adj.get(rec["gid"]))
    if outcome:
        openings[rec["opening_index"]] += 1
        if pair <= top:
            top_openings[rec["opening_index"]] += 1
            top_scores[outcome] += 1
print("Saved fit input count:", fit["n_games"], "current archive:", sum(openings.values()))
print("Opening IDs:", openings, "three strongest:", top_openings, top_scores)
if sum(openings.values()) != fit["n_games"]:
    print("WARNING: current records no longer match the 27 Nov sample size.")


def wdl(gap, stretch=k, colour=0):
    t = 10 ** ((stretch * gap + colour * a) / 800)
    z = t + nu + 1 / t
    return t / z, nu / z, 1 / (t * z)


def logistic(d):
    return 1 / (1 + 10 ** (-d / 400))


print("k, a, nu:", k, a, nu)
w, d, _ = wdl(100)
s = w + d / 2
print("Neutral +100:", s, "score Elo:", 400 * math.log10(s / (1 - s)))
print("Hypothetical vintage model. A H k W D L E[score] E[nonwins/150] P(150 wins)")
mont = h["ratings"]["montreux"]["rating"]
for anchor in (mont, 2457, 2700, 2800, 2900, 3100):
    for target in (2950, 3300):
        for stretch in ([k, 1, *h["kappa_ci95"]] if anchor == mont else [k]):
            u, v = (wdl(target - anchor, stretch, c) for c in (1, -1))
            w, d, loss = ((x + y) / 2 for x, y in zip(u, v))
            print(*(f"{x:.7g}" for x in (anchor, target, stretch, w, d, loss, w + d / 2,
                                         150 * (1 - w), (u[0] * v[0]) ** 75)))

# Human performance if expected points follow an uncapped logistic. Opponents
# are in the order of TWIC 18 (Godesberg), TWIC 297 (Dortmund), ChessBase
# Bilbao 2004 games 2/5/9/11. Colour and era differences omitted here only.
for label, opps, score in [
    ("Fritz 3", [2590, 2540, 2575, 2465, 2455, 2455, 2525, 2335, 2365, 2315, 2355], 5.5),
    ("Deep Junior 6", [2770, 2762, 2755, 2743, 2660, 2667, 2702, 2649, 2615], 4.5),
    ("Fritz 8", [2576, 2710, 2757, 2576], 3.5),
]:
    lo, hi = 0, 5000
    for _ in range(60):
        mid = (lo + hi) / 2
        if sum(logistic(mid - r) for r in opps) < score:
            lo = mid
        else:
            hi = mid
    ps = [logistic(mid - r) for r in opps]
    se = 400 / math.log(10) / math.sqrt(sum(p * (1 - p) for p in ps))
    print(label, "point estimate and binary working-model SE (not a prior):", mid, se)


def divergence(x, p):
    return x * math.log(x / p) + (1 - x) * math.log((1 - x) / (1 - p))


def binomial_minimum(p0, p1):
    """Smallest fixed n with a deterministic upper threshold and both errors <=5%."""
    for n in range(1, 1000):
        low_tail = high_tail = 0
        for j in range(n, 0, -1):
            low_tail += math.comb(n, j) * p0**j * (1 - p0)**(n-j)
            high_tail += math.comb(n, j) * p1**j * (1 - p1)**(n-j)
            if low_tail > .05:
                break
            if high_tail >= .95:
                return n, j, low_tail, 1 - high_tail


print("Human logistic planning: R p0 p1 balanced cut, bounded-score sufficient n, "
      "(binary minimum n, cutoff, type I, type II)")
for rating in (2600, 2700, 2750, 2800):
    p0, p1 = (logistic(target - rating) for target in (2950, 3300))
    cut = math.log((1 - p0) / (1 - p1)) / math.log(p1 * (1 - p0) / (p0 * (1 - p1)))
    n = math.ceil(math.log(20) / min(divergence(cut, p) for p in (p0, p1)))
    print(rating, p0, p1, cut, n, binomial_minimum(p0, p1))
