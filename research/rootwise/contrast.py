"""Same metric, global refits against per-root ones, and what makes them differ.

`raw` and `U` are the readout study's global refits (3.3 million labels). In
games they scored 48.63% and 50.88%, so this shows what an improvement of the
size they achieved on this metric was worth.

    python -B research/rootwise/contrast.py
"""

import numpy as np

from locality import CLIP, load, ridge, roots
from collect import fields, score
from model import OUT as READOUT, read


def main():
    data = load("measure")
    spans = roots(data)
    pred = {"H": None}
    for name in ("C", "raw", "U"):
        pred[name] = score(data, *read(READOUT / f"{name}.lut"))
    names = list(pred)+["tempo", "root 200", "raw + root 200", "other root 200", "PC-32 root 200"]
    sums = {k: [] for k in names}
    agree = {k: [] for k in names}
    previous = None
    for first, end in spans:
        rows = np.array(data[first:end])
        x = fields(rows)
        node = x["node"].astype(int) & 0xffff
        early, late = np.flatnonzero(node < 8192), np.flatnonzero(node >= 8192)
        if len(early) < 100 or len(late) < 100:
            continue
        h, s = x["h"].astype(float), x["s"].astype(float)
        sign = 1.-2*x["side"]
        r = (s-h).clip(-CLIP, CLIP)
        rng = np.random.default_rng(int(x["id"][0]))
        pick = rng.permutation(early)[:200]
        q = rows["q"].astype(np.float32)/127*4
        c = np.stack([sign, np.ones_like(sign)], 1)*4
        phi = np.concatenate([q-q[early].mean(0), c], 1)
        change = {"H": 0*h}
        for k in ("C", "raw", "U"):
            change[k] = pred[k][first:end]-h
        change["tempo"] = c @ ridge(c[pick], r[pick], 300.)
        w = ridge(phi[pick], r[pick], 100.)
        change["root 200"] = phi @ w
        g = change["raw"]
        change["raw + root 200"] = g+phi @ ridge(phi[pick], (r-g)[pick], 100.)
        change["other root 200"] = phi @ previous if previous is not None else 0*h
        # Restrict the correction to the 32 lanes varying most in this tree.
        top = np.r_[np.argsort(q[early].var(0))[::-1][:32], 224, 225]
        change["PC-32 root 200"] = phi[:, top] @ ridge(phi[pick][:, top], r[pick], 100.)
        previous = w
        # Pairs of later positions the teacher separates by 20 cp or more.
        i, j = rng.choice(late, 600), rng.choice(late, 600)
        ds = (s*sign)[i]-(s*sign)[j]
        ok = np.abs(ds) >= 20
        for k in names:
            e = ((r-change[k])*sign)[late]
            sums[k].append([((e-e.mean())**2).mean(), np.median(np.abs(e-np.median(e)))])
            v = (h+change[k])*sign
            dv = (v[i]-v[j])[ok]
            agree[k].append(np.mean((dv*ds[ok] > 0)+.5*(dv == 0)))
    b = np.array(sums["H"])
    print(f"{len(b)} roots. Squared error and median absolute error within a tree; order of random later pairs")
    for k in names:
        e = np.array(sums[k])
        d = np.array(agree[k])-np.array(agree["H"])
        print(f"  {k:15s} mse {e[:, 0].mean():7.0f} ({100*(1-e[:, 0].mean()/b[:, 0].mean()):+5.1f}%)  "
              f"mad {e[:, 1].mean():5.1f}  pairs {100*np.mean(agree[k]):.2f}% "
              f"({100*d.mean():+.2f} +- {196*d.std()/len(d)**.5:.2f})")


if __name__ == "__main__":
    main()
