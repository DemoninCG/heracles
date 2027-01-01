"""How many lanes must be read before "is H >= beta?" is settled?

Order the lanes once per root from the first half of its search. Read them in
that order; after each group, predict the rest by a ridge fit on the lanes
already read, and stop when the running estimate is further from beta than
`c` times that prediction's error on the first half. Real windows, second half.
The control uses one order for every root, learned from other games.

    python -B research/rootwise/sequential.py
"""

import numpy as np

from locality import load, ridge, roots
from narrow import fields, original, terms

STAGES = (0, 24, 48, 72, 96, 128, 160)


def run(rows, t, x, order, early, late, c, simple):
    """Lanes read, estimate returned and answer given on later rows."""
    h = x["h"].astype(float)
    known = x["material"].astype(float)
    sign = 1.-2*x["side"]
    const = np.stack([np.ones(len(rows)), sign], 1)*4
    beta = x["beta"].astype(float)
    done = np.zeros(len(late), bool)
    read = np.full(len(late), 224.)
    est = h[late].copy()
    for k in STAGES:
        lanes = order[:k]
        q = rows["q"][:, lanes].astype(np.float32)/127*4
        phi = np.concatenate([q-q[early].mean(0), const], 1).astype(float) if k and not simple else const
        rest = h-known-t[:, lanes].sum(1)
        w = ridge(phi[early], rest[early], 3.)
        guess = known+t[:, lanes].sum(1)+phi @ w
        # Honest spread: leave a third of the early rows out of the fit.
        a, b = early[::3], np.setdiff1d(early, early[::3])
        w2 = ridge(phi[b], rest[b], 3.)
        sigma = np.sqrt(np.mean((rest[a]-phi[a] @ w2)**2))
        stop = ~done & (np.abs(guess[late]-(beta[late]-.5)) > c*sigma)
        read[stop] = k
        est[stop] = guess[late][stop]
        done |= stop
    return read, est


def main():
    _, table = original()
    data = load("fit")
    total = np.zeros(224)
    for first, end in roots(data)[:4096:16]:
        total += terms(np.array(data[first:end]), table).var(0)
    fixed = np.argsort(total)[::-1]
    data = load("measure")
    spans = roots(data)
    print("`+fit` predicts the unread lanes from the read ones; `+mean` uses one constant per stage and mover")
    print("order           c   lanes read   wrong answers   RMS change of the returned score   (scout evaluations)")
    for name in ("root +fit", "root +mean", "fixed +fit", "fixed +mean"):
        for c in (1.5, 2., 2.5, 3.):
            lanes, wrong, sq, n = [], [], [], 0
            for first, end in spans[::3]:
                rows = np.array(data[first:end])
                x = fields(rows)
                node = x["node"].astype(int) & 0xffff
                scout = (x["beta"].astype(int)-x["alpha"] == 1) & (np.abs(x["beta"].astype(int)) < 20000)
                early, late = np.flatnonzero(node < 8192), np.flatnonzero((node >= 8192) & scout)
                if len(early) < 120 or len(late) < 60:
                    continue
                t = terms(rows, table)
                order = np.argsort(t[early].var(0))[::-1] if name[0] == "r" else fixed
                read, est = run(rows, t, x, order, early, late, c, "mean" in name)
                h, beta = x["h"][late].astype(float), x["beta"][late]
                lanes.append(read.mean())
                wrong.append(np.mean((est >= beta-.5) != (h >= beta)))
                sq.append(np.mean((est-h)**2))
                n += len(late)
            print(f"{name:12s} {c:4.1f} {np.mean(lanes):10.1f} {100*np.mean(wrong):13.2f}% {np.mean(sq)**.5:22.1f} cp {n:26,d}")


if __name__ == "__main__":
    main()
