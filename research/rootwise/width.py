"""Does a wider parent network need more live lanes inside one tree?

For each trained network, choose K lanes per root on the first half of a
32,768-count search, fit the compensation to that network's OWN score, and
measure the error on the second half. If the curves for H112 and H224 coincide,
extra parent width costs disk and RAM, not instructions per node.

    python -B research/rootwise/width.py
"""

import struct

import numpy as np

from classes import BUCKET, WEIGHT, board, groups
from locality import ridge
from make import ROOT

MODELS = ROOT / "research/envelope/models"


class Net:
    def __init__(self, name):
        raw = (MODELS / f"{name}.envnet").read_bytes()
        _, self.mode, self.head, h, dim, _, _, _ = struct.unpack_from("<8I", raw)
        assert self.mode == 0 and self.head == 0
        x = np.frombuffer(raw, "<f4", offset=32)
        self.h, self.w0 = h, x[:dim*h].reshape(dim, h)
        x = x[dim*h:]
        self.b0, x = x[:h], x[256:]
        curves = []
        for _ in range(3):
            curves.append(x[:8*2*256].reshape(8, 2, 256)[:, :, :h])
            x = x[8*2*256:]
        self.curves = curves

    def lanes(self, cells, black, head):
        """Activations and addends (cp), mover's view first."""
        q, part = [], []
        for them in (False, True):
            side = black ^ them
            b = cells.copy()
            b[side] = b[side][:, np.arange(64) ^ 56]
            b[side] = np.where(b[side] < 12, (b[side]+6) % 12, 12)
            king = (b == 5).argmax(1)
            f = (king & 7) >= 4
            b[f] = b[f][:, np.arange(64) ^ 7]
            index = b.astype(int)*64+np.arange(64)
            w = np.concatenate([self.w0, np.zeros((64, self.h), np.float32)])
            z = (self.b0+w[index].sum(1)).clip(0, 1)
            w1, u1, h1 = (c[head, int(them)] for c in self.curves)
            q.append(z)
            part.append(400*(w1*z*z+u1*z+h1*np.maximum(z-.5, 0)**2))
        return np.concatenate(q, 1), np.concatenate(part, 1)


def main():
    names = ("x1_check", "M0_H112", "M1_H224")
    sizes = (32, 48, 64, 96, 128, 192)
    nets = {n: Net(n) for n in names}
    err = {(n, k): [] for n in names for k in sizes}
    facts = {n: [] for n in names}
    for rows in groups():
        node = np.array([r[0] for r in rows])
        early, late = np.flatnonzero(node < 16384), np.flatnonzero(node >= 16384)
        if len(early) < 200 or len(late) < 200:
            continue
        cells = np.stack([board(r[3]) for r in rows])
        black = np.array([r[3].split()[1] == "b" for r in rows])
        count = np.stack([(cells == k).sum(1) for k in range(12)], 1)
        head = BUCKET[(count @ np.tile(WEIGHT, 2)).clip(0, 24)]
        c = np.stack([np.ones(len(rows)), np.where(black, -1., 1.)], 1)*4
        for n, net in nets.items():
            q, part = net.lanes(cells, black, head)
            full = part.sum(1)
            order = np.argsort(part[early].var(0))[::-1]
            on = q > 0
            facts[n].append([on.sum(1).mean(), (on.mean(0) > .01).sum(), full[late].std()])
            for k in sizes:
                keep = order[:k]
                part_k = part[:, keep].sum(1)
                phi = np.hstack([(q[:, keep]-q[early][:, keep].mean(0))*4, c])
                w = ridge(phi[early].astype(float), (full-part_k)[early], 3.)
                err[n, k].append(((full-part_k-phi @ w)[late]**2).mean())
    print("network      lanes  on/position  live in tree(>1%)  neural sd    RMS error of the best K lanes per root")
    print(" "*70+"".join(f"{k:7d}" for k in sizes))
    for n in names:
        a = np.mean(facts[n], 0)
        print(f"{n:12s} {2*nets[n].h:5d} {a[0]:10.1f} {a[1]:14.1f} {a[2]:15.0f} cp  "
              + "".join(f"{np.mean(err[n, k])**.5:7.1f}" for k in sizes))


if __name__ == "__main__":
    main()
