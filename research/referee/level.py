"""Can a network learn the level of a family?

    research/bigdata/.venv/Scripts/python.exe -B research/referee/level.py            # what helps?
    research/bigdata/.venv/Scripts/python.exe -B research/referee/level.py --small    # what could the Mac afford?

Fits the mean of Stockfish's scores over a node's ordinary safe quiet children
on pilot.py's nodes, tests on inherit.py's nodes from later weeks, and compares
with what 3.6's own score of the parent gives. `flags` adds counts of the 13
move flags per piece type, which the move table computes anyway.
"""

import math
import sys
import time

import numpy as np

import pilot
from inherit import FULL
from make import BIG, OUT
from pilot import PLAIN

WORTH = [100, 320, 330, 500, 900, 0]


def main():
    import torch
    from torch import nn
    sys.path.append(str(BIG))
    from train_policy68k import Policy68kNet
    import train_gpu as tg
    device = torch.device("cuda")
    kb8 = torch.tensor(pilot.kb8_table(), device=device)
    worth = torch.tensor(WORTH, device=device).float()

    class Judge(nn.Module):
        def __init__(self, extra, flags, one=128, two=64, frozen=False):
            super().__init__()
            old = Policy68kNet(16, 16)
            old.load_frozen_h36(tg.X1_ENVNET)
            self.w = nn.Parameter(old.h36_w0.clone())
            self.b = nn.Parameter(old.h36_b0.clone())
            self.w.requires_grad_(not frozen)
            self.b.requires_grad_(not frozen)
            self.flags, self.extra = flags, extra
            if extra:
                self.more = nn.Embedding(769, extra)
                nn.init.normal_(self.more.weight, 0, 0.05)
                self.more_king = nn.Embedding(8*769, extra)
                nn.init.zeros_(self.more_king.weight)
            size = 2*(112+extra)+(78 if flags else 0)
            self.net = nn.Sequential(nn.Linear(size, one), nn.ReLU(), nn.Linear(one, two), nn.ReLU(), nn.Linear(two, 8))
            self.skip = nn.Linear(size, 8)
            self.scale = nn.Parameter(torch.tensor(1.0))

        def forward(self, b):
            there = (b["us"] < 768)[..., None]
            views = []
            for i in (b["us"], b["th"]):
                v = (self.w[i]*there).sum(1)+self.b
                if self.extra:
                    e = self.more(i)
                    if i is b["us"]:
                        e = e+self.more_king(kb8[b["king"]][:, None]*769+i)
                    v = torch.cat([v, (e*there).sum(1)], 1)
                views.append(v.clamp(0, 1))
            x = torch.cat(views, 1)
            if self.flags:
                bits = ((b["fl"][..., None] >> torch.arange(13, device=device)) & 1).float()
                bits = bits*(b["kind"] > 0)[..., None]
                x = torch.cat([x, torch.einsum("bmf,bmp->bpf", bits, nn.functional.one_hot(b["pt"], 6).float()).flatten(1)/4], 1)
            piece = b["us"] // 64
            side = torch.where(piece < 6, 1.0, -1.0)*(b["us"] < 768)
            material = (worth[piece.clamp(max=11) % 6]*side).sum(1)/100
            out = (self.net(x)+self.skip(x)).gather(1, b["bkt"][:, None])[:, 0]
            return self.scale*material+out

    def level(b):
        plain = (b["kind"] == PLAIN).float()
        return (b["value"].clamp(-3000, 3000)*plain).sum(1)/plain.sum(1)/100

    x = pilot.load()
    x = x[x["held"] == 0]
    test = np.concatenate([np.fromfile(p, FULL) for p in sorted(OUT.glob("full*.bin"))])
    ok = test["kind"] == PLAIN
    y = (test["value"].astype(float)*ok).sum(1)/ok.sum(1)
    keep = (np.abs(y) < 1000) & (np.abs(test["parent_own"]) < 1000)
    test, y = test[keep], y[keep]

    def left(*terms):
        a = np.column_stack([np.ones(len(y)), *terms])
        c = np.linalg.lstsq(a[::2], y[::2], rcond=None)[0]
        return np.sqrt(np.mean((a[1::2] @ c-y[1::2])**2))
    own, sf = test["parent_own"].astype(float), test["parent"].astype(float)
    print(f"{len(test):,} test families. From 3.6's parent score {left(own):.0f} cp, from Stockfish's {left(sf):.0f}", flush=True)
    mine = (test["own"].astype(float)*(test["kind"] == PLAIN)).sum(1)/(test["kind"] == PLAIN).sum(1)
    trials = (("3.6's inputs, retaught", 0, False), ("+ move flags", 0, True), ("+ 256 king-bucketed units, move flags", 256, True))
    if "--small" in sys.argv:
        trials = (("frozen inputs, 16 hidden", 0, False, 16, 16, True), ("frozen inputs, 32 hidden, flags", 0, True, 32, 16, True),
                  ("retaught inputs, 32 hidden, flags", 0, True, 32, 16, False))
    for name, *shape in trials:
        torch.manual_seed(1)
        net = Judge(*shape).to(device)
        opt = torch.optim.AdamW([v for v in net.parameters() if v.requires_grad], lr=2e-3, weight_decay=1e-3)
        rng, size, t0, epochs = np.random.default_rng(1), 4096, time.monotonic(), 3
        steps, step = epochs*(len(x)//size), 0
        for _ in range(epochs):
            order = rng.permutation(len(x))
            for i in range(0, len(x)-size+1, size):
                step += 1
                f = step/steps
                for g in opt.param_groups:
                    g["lr"] = 2e-3*f/0.05 if f < 0.05 else 2e-5+1e-3*(1+math.cos(math.pi*(f-0.05)/0.95))
                b = pilot.batch(x[np.sort(order[i:i+size])], device)
                loss = nn.functional.huber_loss(net(b), level(b), delta=2.0)
                opt.zero_grad(set_to_none=True)
                loss.backward()
                opt.step()
        with torch.no_grad():
            guess = np.concatenate([net(pilot.batch(test[i:i+8192], device)).cpu().numpy()*100 for i in range(0, len(test), 8192)])
        print(f"{name:40s} {left(guess):.0f} cp, with 3.6's parent score {left(guess, own):.0f}   ({time.monotonic()-t0:.0f}s)", flush=True)
        if "--small" in sys.argv:       # for familyplay.py, on 3.6's scale: same mean and spread as its own family levels
            gain = mine.std()/guess.std()
            head = [net.net[0], net.net[2], net.net[4], net.skip]
            with open(OUT / f"judge-{name.split()[0]}{shape[2]}{'f' if shape[1] else ''}.bin", "wb") as f:
                np.array([shape[1], shape[2], shape[3]], "<i4").tofile(f)
                np.array([gain*100, mine.mean()-gain*guess.mean(), net.scale.item()], "<f4").tofile(f)
                for v in (net.w, net.b, *(q for m in head for q in (m.weight, m.bias))):
                    v.detach().cpu().numpy().astype("<f4").tofile(f)
                keep = [0, 1, 1000, 77777]
                test[keep].tofile(OUT / "judge-check.bin")
            print("   check values:", " ".join(f"{gain*guess[i]+mine.mean()-gain*guess.mean():.2f}" for i in keep))


if __name__ == "__main__":
    main()
