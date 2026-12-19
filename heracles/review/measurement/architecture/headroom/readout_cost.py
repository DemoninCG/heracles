"""Expected cycles of X01's readout per evaluation, from exact pair-program prices
and the lane-state distribution on N labelled positions (same parsing as the probe)."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, "/home/corban/heracles/heracles/trials")
from integer import arrays, decode  # noqa: E402

NET = "/home/corban/heracles-exact/heracles/build/exact/X01/heracles/engine/nnue_data.h"
DATA = "/home/corban/heracles-tune-data/sf/big_avg_part02.epd"
N = 60_000
P = json.load(open(sys.argv[1]))
net = arrays(Path(NET).read_text())
W0 = np.vstack([decode(net), np.zeros((1, 48), int)])
B0 = net["NNUE_B0"]
PIECES = "PNBRQKpnbrqk"
pcs = np.full((N, 32), -1)
sqs = np.zeros((N, 32), int)
stm = np.zeros(N, int)
with open(DATA) as fh:
    for i, line in enumerate(fh):
        if i >= N:
            break
        board, side = line.split("|")[0].split()[:2]
        sq, k = 56, 0
        for ch in board:
            if ch == "/":
                sq -= 16
            elif ch <= "9":
                sq += ord(ch) - 48
            else:
                pcs[i, k], sqs[i, k] = PIECES.index(ch), sq
                k += 1
                sq += 1
        stm[i] = side == "b"
valid = pcs >= 0
ksq = lambda c: (sqs * (valid & (pcs == 5 + 6 * c))).sum(1)
mw, mb = np.where(ksq(0) & 4, 7, 0), 56 ^ np.where(ksq(1) & 4, 7, 0)
raw = np.zeros((N, 96), int)
for v, c in enumerate((stm, 1 - stm)):
    m = np.where(c == 0, mw, mb)
    f = np.where(valid, ((pcs + 6 * c[:, None]) % 12) * 64 + (sqs ^ m[:, None]), 768)
    raw[:, 48 * v:48 * v + 48] = W0[f].sum(1) + B0
binv = (raw >= 0).astype(int) + (raw > 0) + (raw > 127)          # 0:<0 1:=0 2:1..127 3:>127
cost = np.zeros(N)
for view in range(2):
    for p in range(24):
        t = np.array(P["table"][P["keys"][p]])
        lo, hi = binv[:, 48 * view + 2 * p], binv[:, 48 * view + 2 * p + 1]
        cost += t[lo, hi]
act = raw > 0
print(f"lanes active (raw>0): {act.mean():.3f}; saturated (>127): {(raw > 127).mean():.3f}; exactly 0: {(raw == 0).mean():.4f}")
print(f"readout pair-program cycles per eval: mean {cost.mean():.0f}, p10 {np.quantile(cost, .1):.0f}, p90 {np.quantile(cost, .9):.0f}")
floor = sum(min(min(r) for r in P["table"][P["keys"][p]]) for p in range(24)) * 2
ceil_ = sum(max(max(r) for r in P["table"][P["keys"][p]]) for p in range(24)) * 2
print(f"all-dead floor {floor}, all-live ceiling {ceil_}")
# marginal cost of one more neuron (two lanes, one per view) ~ one pair program per two neurons
print(f"mean cost per pair program: {cost.mean() / 48:.1f}")
# sparsity sensitivity: randomly deactivate a fraction of active lanes
rng = np.random.default_rng(1)
for frac in (0.1, 0.25, 0.5):
    kill = act & (rng.random(act.shape) < frac)
    b2 = np.where(kill, 0, binv)
    c2 = np.zeros(N)
    for view in range(2):
        for p in range(24):
            t = np.array(P["table"][P["keys"][p]])
            c2 += t[b2[:, 48 * view + 2 * p], b2[:, 48 * view + 2 * p + 1]]
    print(f"deactivate {frac:.0%} of active lanes -> mean {c2.mean():.0f} cycles ({(c2.mean() / cost.mean() - 1) * 100:+.1f}% of readout)")
by_phase = {}
