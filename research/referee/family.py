"""Split evaluation error into what a family of siblings shares and what it does not.

    research/bigdata/.venv/Scripts/python.exe -B research/referee/family.py

Uses inherit.py's held-out nodes. A family is the ordinary safe quiet children
of one node. `level` is the family's mean score, `bias` the mean of
Stockfish's score minus 3.6's. Two halves of a family give unbiased estimates.
"""

import sys

import numpy as np

import pilot
from inherit import FULL, forward
from make import BIG, OUT
from pilot import M, PLAIN


def main():
    import torch
    sys.path.append(str(BIG))
    from train_policy68k import Policy68kNet
    x = np.concatenate([np.fromfile(p, FULL) for p in sorted(OUT.glob("full*.bin"))])
    device = torch.device("cuda")
    kb8 = torch.tensor(pilot.kb8_table(), device=device)
    saved = torch.load(OUT / "delta16.pt", map_location="cpu", weights_only=False)
    net = Policy68kNet(16, 16).to(device)
    net.load_state_dict(saved["state"])
    with torch.no_grad():
        d = np.concatenate([forward(net, pilot.batch(x[i:i+8192], device), kb8).cpu().numpy()*100 for i in range(0, len(x), 8192)])
    ok = (x["kind"] == PLAIN) & (np.abs(x["value"]) < 2000)
    use = (ok.sum(1) >= 4) & (np.abs(x["parent"]) < 1000)
    x, ok, d = x[use], ok[use], d[use]
    n = ok.sum(1)
    t, h = x["value"].astype(float), x["own"].astype(float)

    def split(v):
        """Shared and individual variance of v over families, by the usual one-way decomposition."""
        mean = (v*ok).sum(1)/n
        within = (((v-mean[:, None])**2*ok).sum(1)/(n-1)).mean()
        shared = mean.var()-(within/n).mean()
        return np.sqrt(shared), np.sqrt(within)
    fit = np.polyfit(h[ok], t[ok], 1)
    err = t-np.polyval(fit, h)
    print(f"{len(x):,} families, {n.mean():.0f} children each")
    s, w = split(err)
    print(f"3.6's error on a child: {np.hypot(s, w):.0f} cp = {s:.0f} shared by the family, {w:.0f} its own "
          f"(siblings' errors correlate at {s*s/(s*s+w*w):.2f})")
    _, w0 = split(t)
    a = ((d*ok).sum(1)/n)[:, None]
    b = ((t*ok).sum(1)/n)[:, None]
    g = ((d-a)*(t-b))[ok].sum()/((d-a)**2)[ok].sum()
    _, wd = split(t-g*(d-a))
    hc = h-((h*ok).sum(1)/n)[:, None]
    X = np.column_stack([(d-a)[ok], hc[ok]])
    c = np.linalg.lstsq(X, (t-b)[ok], rcond=None)[0]
    _, wb = split(t-c[0]*(d-a)-c[1]*hc)
    print(f"telling siblings apart: they differ by {w0:.0f} cp; left over after 3.6's scores {w:.0f}, "
          f"after the move table {wd:.0f}, after both {wb:.0f}")

    level, bias = (t*ok).sum(1)/n, (err*ok).sum(1)/n
    p, hp = x["parent"].astype(float), x["parent_own"].astype(float)

    def left(y, *terms):
        a_ = np.column_stack([np.ones(len(y)), *terms])
        c = np.linalg.lstsq(a_[::2], y[::2], rcond=None)[0]
        return np.sqrt(np.mean((a_[1::2] @ c-y[1::2])**2))
    print(f"\nguessing the family's level: from 3.6's parent score {left(level, hp):.0f} cp, "
          f"from Stockfish's parent score {left(level, p):.0f}, from both {left(level, p, hp):.0f}")
    print(f"guessing the family's bias {bias.std():.0f}: from Stockfish minus 3.6 at the parent {left(bias, p-hp):.0f}")
    rng = np.random.default_rng(1)
    for k in (1, 2, 3):
        order = np.argsort(np.where(ok, rng.random(ok.shape), 2), 1)[:, :k]
        some = np.take_along_axis(err, order, 1).mean(1)
        print(f"  from Stockfish minus 3.6 at {k} random child{'ren' if k > 1 else ''}: {left(bias, some):.0f}")
    print("\nerror on a child if the family's bias were known to within e cp, 3.6 still evaluating each child")
    print("   " + "  ".join(f"e={e}: {np.hypot(e, w):.0f}" for e in (0, 30, 60, 90)))
    print("the same if the family's level were known to within e and the move table told siblings apart")
    print("   " + "  ".join(f"e={e}: {np.hypot(e, wd):.0f}" for e in (0, 30, 60, 90)))


if __name__ == "__main__":
    main()
