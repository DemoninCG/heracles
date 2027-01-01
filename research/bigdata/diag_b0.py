"""Diagnose B0_H112_test piece-value distortion and measure true material/score scaling
at large imbalances in test80 and sf-searchtree-000."""
from pathlib import Path
import numpy as np
import torch
import eval_trees as et
import check_scales as cs
import train_gpu as tg

ROOT = Path(__file__).resolve().parents[2]
d = et.load_unseen_trees()

# 1. Check B0_H112_test residual vs mat_stm
ck = torch.load(ROOT / "research/bigdata/models/B0_H112_test.pt", weights_only=False)
m = tg.BigNet(ck["feat_dim"], ck["args"]["H"], ck["head_type"]).cuda()
m.load_state_dict(ck["state_dict"]); m.eval()
us, th, _, _ = et.extract_features(0, d)
preds = []
with torch.no_grad():
    for i in range(0, len(us), 32768):
        out, _, _ = m(
            torch.from_numpy(us[i:i+32768]).cuda(),
            torch.from_numpy(th[i:i+32768]).cuda(),
            torch.from_numpy(d["bkt"][i:i+32768]).cuda().long(),
            torch.from_numpy(d["mat_stm"][i:i+32768]).cuda(),
        )
        preds.append(out.cpu().numpy())
b0 = np.concatenate(preds)

for label, arr in [("H3.6", d["h36"]), ("SF19", d["sf19"]), ("B0_H112_test", b0)]:
    ok = np.abs(d["mat_stm"]) >= 100
    slope_m = np.cov(arr[ok], d["mat_stm"][ok])[0, 1] / np.var(d["mat_stm"][ok])
    pos = arr - d["mat_stm"]
    print(f"Unseen trees {label:14s}: slope(eval~mat)={slope_m:.3f}  std(eval-mat)={pos.std():.1f}  "
          f"corr(eval-mat, mat)={np.corrcoef(pos, d['mat_stm'])[0,1]:+.3f}")

# 2. Check test80 and sf-searchtree raw_sc vs mat_stm at different |mat| bins!
for name, path, has_wdl, fcap in [
    ("test80_quiet", cs.T80_PATH, 1, 1),
    ("test80_all(incl_caps)", cs.T80_PATH, 1, 0),
    ("sf_searchtree", cs.ST_PATH, 0, 0),
]:
    _, _, _, mat, sc, _ = cs.sample_stream(path, has_wdl, fcap, 100000)
    print(f"\n=== {name} (N=100k) ===")
    for lo, hi in [(0, 50), (80, 150), (250, 450), (450, 700), (700, 1200)]:
        mask = (np.abs(mat) >= lo) & (np.abs(mat) < hi)
        if mask.sum() > 20:
            ratio = np.median(sc[mask] * np.sign(mat[mask])) / max(np.median(np.abs(mat[mask])), 1.0)
            print(f"  |mat| in [{lo:4d},{hi:4d}): n={mask.sum():6d}  med(signed_sc)={np.median(sc[mask]*np.sign(mat[mask])):+6.1f}  "
                  f"med|mat|={np.median(np.abs(mat[mask])):5.1f}  ratio(sc/mat)={ratio:.3f}")
