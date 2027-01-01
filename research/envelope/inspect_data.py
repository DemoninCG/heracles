"""Verify sign, orientation, balance, and baseline H112 error on env_data.bin."""

import sys
import numpy as np

DT = np.dtype([
    ("sq", "32u1"), ("pc", "32u1"), ("nf", "u1"), ("stm", "u1"), ("wk", "u1"), ("bk", "u1"),
    ("phase", "u1"), ("bkt", "u1"), ("src", "u1"), ("split", "u1"),
    ("mat", "<i2"), ("sf_eval", "<i2"), ("h_eval", "<i2"),
    ("sf_psqt", "<i2"), ("sf_pos", "<i2"), ("pad", "<i2"),
])


def main(path="research/envelope/data/env_data.bin"):
    d = np.fromfile(path, dtype=DT)
    sf = d["sf_eval"].astype(float)
    h = d["h_eval"].astype(float)
    mat = d["mat"].astype(float)
    print(f"count={len(d):,}  train={(d['split']==0).sum():,}  val={(d['split']==1).sum():,}  "
          f"quiet={(d['src']==0).sum():,}  off={(d['src']==1).sum():,}")
    for stm in (0, 1):
        m = d["stm"] == stm
        r = np.corrcoef(sf[m], h[m])[0, 1]
        diff = sf[m] - h[m]
        print(f"  stm={stm}: n={m.sum():,} corr={r:.4f} mean(sf)={sf[m].mean():+.1f} "
              f"mean(h)={h[m].mean():+.1f} mean(sf-h)={diff.mean():+.1f} rmse={np.sqrt((diff**2).mean()):.1f}")
    for src in (0, 1):
        m = d["src"] == src
        diff = sf[m] - h[m]
        print(f"  src={src}: n={m.sum():,} mean(|mat|)={np.abs(mat[m]).mean():.1f} "
              f"mean(|sf-mat|)={np.abs(sf[m]-mat[m]).mean():.1f} rmse(sf-h)={np.sqrt((diff**2).mean()):.1f}")
    print("  bkt hist:", np.bincount(d["bkt"], minlength=8).tolist())
    ks = np.log(10) / 400.0
    sig = lambda x: 1.0 / (1.0 + np.exp(-ks * np.clip(x, -3000, 3000)))
    y_sf, y_h = sig(sf), sig(h)
    val = d["split"] == 1
    print(f"  H112 WDL MSE vs SF19 (all): {((y_sf - y_h)**2).mean():.6f}  RMSE={100*np.sqrt(((y_sf - y_h)**2).mean()):.3f} pp")
    if val.any():
        print(f"  H112 WDL MSE vs SF19 (val): {((y_sf[val] - y_h[val])**2).mean():.6f}  RMSE={100*np.sqrt(((y_sf[val] - y_h[val])**2).mean()):.3f} pp")
    # Also check SF PSQT vs positional contribution
    psqt = d["sf_psqt"].astype(float)
    pos = d["sf_pos"].astype(float)
    print(f"  SF std(psqt)={psqt.std():.1f}  std(pos)={pos.std():.1f}  corr(sf, psqt)={np.corrcoef(sf, psqt)[0,1]:.4f}")


if __name__ == "__main__":
    main(*sys.argv[1:])
