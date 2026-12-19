"""Label loss of the D1b calibration arms (games' screen at 2,048 counts, entry 6 /
HANDOFF-calibration.md) on the same holdout as readout_probe.py / crossfit.py.
Arms act on buckets 3-7 only: K = gain on W1 and B1, T = side-to-move offset (engine cp)."""
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, "/home/corban/heracles/heracles/trials")
from integer import arrays, decode, lut  # noqa: E402

NET = "/home/corban/heracles-exact/heracles/build/exact/X01/heracles/engine/nnue_data.h"
DATA = "/home/corban/heracles-tune-data/sf/big_avg_part02.epd"
N, BLOCK = 240_000, 5_000
K = np.log(10) / 400
MAT = np.array([60, 215, 225, 330, 625, 0])
PW = np.array([0, 1, 1, 2, 4, 0])
BKT = np.array([0, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5, 5, 6, 6, 6, 6, 7, 7, 7, 7, 7])
net = arrays(Path(NET).read_text())
W0x = np.vstack([decode(net), np.zeros((1, 48), int)])
B0, T, B1 = net["NNUE_B0"], lut(net).astype(np.int64), net["NNUE_B1"].astype(np.int64)
P = "PNBRQKpnbrqk"
pcs = np.full((N, 32), -1)
sqs = np.zeros((N, 32), int)
stm = np.zeros(N, int)
lab = np.zeros(N)
with open(DATA) as fh:
    for i, line in enumerate(fh):
        if i >= N:
            break
        fen, l, _ = line.split("|")
        board, side = fen.split()[:2]
        sq, k = 56, 0
        for ch in board:
            if ch == "/":
                sq -= 16
            elif ch <= "9":
                sq += ord(ch) - 48
            else:
                pcs[i, k], sqs[i, k] = P.index(ch), sq
                k += 1
                sq += 1
        stm[i], lab[i] = side == "b", int(l)
v = pcs >= 0
pt, col = np.where(v, pcs % 6, 5), np.where(v, pcs // 6, 0)
b = BKT[np.minimum(24, (PW[pt] * v).sum(1))]
mat = (np.where(col == 0, 1, -1) * MAT[pt] * v).sum(1)
s = np.where(stm == 0, 1.0, -1.0)
y = 1 / (1 + np.exp(-K * lab))
ks = lambda c: (sqs * (v & (pcs == 5 + 6 * c))).sum(1)
mw, mb = np.where(ks(0) & 4, 7, 0), 56 ^ np.where(ks(1) & 4, 7, 0)
raw = np.zeros((N, 96), int)
for vi, c in enumerate((stm, 1 - stm)):
    m = np.where(c == 0, mw, mb)
    f = np.where(v, ((pcs + 6 * c[:, None]) % 12) * 64 + (sqs ^ m[:, None]), 768)
    for lo in range(0, N, 20000):
        raw[lo:lo + 20000, 48 * vi:48 * vi + 48] = W0x[f[lo:lo + 20000]].sum(1) + B0
q = np.clip(raw, 0, 127)
fx = (T[b[:, None], np.arange(96), q].sum(1) + B1[b]) / 25.12
ho = (np.arange(N) // BLOCK) % 3 == 2
hi = b >= 3


def loss(f):
    e = 1 / (1 + np.exp(-K * (s * f + mat))) - y
    return (e * e)[ho]


base = loss(fx)
print(f"X01 holdout {base.mean()*1e4:.4f}")
for name, g, t in [("K90", .9, 0), ("K80", .8, 0), ("T8", 1, -8), ("T16", 1, -16), ("K90T8", .9, -8),
                   ("label-direction: T+6", 1, 6)]:
    f = np.where(hi, g * fx + t / 1.57, fx)
    print(f"{name:22s} holdout delta {(loss(f) - base).mean()*1e4:+.4f} x1e-4")
