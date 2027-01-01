"""The sequential reading test under the Mac's real layout.

Both views index one weight table and a long holds two lanes, so an order can
only permute the 56 shipped pairs, identically for both views. Each stage adds
eight pairs in both views (32 lanes). One constant per stage and mover.

    python -B research/rootwise/layout.py
"""

import re

import numpy as np

from locality import load, roots
from narrow import fields, original, terms
from model import ENGINE

STAGES = (0, 4, 8, 12, 16, 24, 32, 40)


def shipped_pairs():
    text = (ENGINE / "nnue_lanes.h").read_text()
    pairs = [tuple(map(int, m)) for m in re.findall(r"^[LW]\(\d+,\s*(\d+),\s*(\d+),", text, re.M)]
    assert sorted(x for p in pairs for x in p) == list(range(112))
    return np.array(pairs)


def main():
    _, table = original()
    pairs = shipped_pairs()
    unit = np.concatenate([pairs, pairs+112], 1)        # four addends
    data = load("fit")
    total = np.zeros(56)
    for first, end in roots(data)[:4096:16]:
        t = terms(np.array(data[first:end]), table)
        total += t[:, unit].sum(2).var(0)
    fixed = np.argsort(total)[::-1]
    data = load("measure")
    spans = roots(data)
    print("order             c   lanes read   wrong answers   by writer: quiescence / main lanes read")
    for name in ("chosen per root", "fixed, best", "as shipped"):
        for c in (2., 2.5, 3.):
            lanes, wrong, role = [], [], [[], []]
            for first, end in spans[::2]:
                rows = np.array(data[first:end])
                x = fields(rows)
                node = x["node"].astype(int) & 0xffff
                scout = (x["beta"].astype(int)-x["alpha"] == 1) & (np.abs(x["beta"].astype(int)) < 20000)
                early, late = np.flatnonzero(node < 8192), np.flatnonzero((node >= 8192) & scout)
                if len(early) < 120 or len(late) < 60:
                    continue
                u = terms(rows, table)[:, unit].sum(2)
                order = np.argsort(u[early].var(0))[::-1] if name[0] == "c" else fixed if name[0] == "f" else np.arange(56)
                h, beta = x["h"][late].astype(float), x["beta"][late]-.5
                mover = x["side"]
                read, est, done = np.full(len(late), 224.), h.copy(), np.zeros(len(late), bool)
                for k in STAGES:
                    rest = u[:, order[k:]].sum(1)
                    mean = np.array([rest[early][mover[early] == m].mean() for m in (0, 1)])
                    sd = (rest[early]-mean[mover[early]]).std()
                    guess = h-rest[late]+mean[mover[late]]
                    stop = ~done & (np.abs(guess-beta) > c*sd)
                    read[stop], est[stop] = 4*k, guess[stop]
                    done |= stop
                lanes.append(read.mean())
                wrong.append(np.mean((est >= beta) != (h >= beta)))
                q = x["writerQ"][late] == 1
                for r, s in zip(role, (q, ~q)):
                    if s.any():
                        r.append(read[s].mean())
            print(f"{name:15s} {c:4.1f} {np.mean(lanes):10.1f} {100*np.mean(wrong):13.2f}% {np.mean(role[0]):25.1f} / {np.mean(role[1]):.1f}")


if __name__ == "__main__":
    main()
