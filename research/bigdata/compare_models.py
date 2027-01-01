"""Compare models on unseen dev search trees broken down into quiet vs tactical nodes."""
from pathlib import Path
import numpy as np
import torch
import eval_trees as et
import train_gpu as tg

ROOT = Path(__file__).resolve().parents[2]
d = et.load_unseen_trees()
quiet = np.abs(d["sf19"] - d["sf19_q"]) < 30.0
print(f"Unseen trees N={len(quiet)}: quiet={quiet.sum()} ({100*quiet.mean():.1f}%), "
      f"tactical={(~quiet).sum()} ({100*(~quiet).mean():.1f}%)")
print(f"  quiet std(sf19)={d['sf19'][quiet].std():.1f}  tactical std(sf19)={d['sf19'][~quiet].std():.1f}")

rows = [
    ("mat_stm only", d["mat_stm"]),
    ("H3.6 shipped", d["h36"]),
]
for label, fname in [
    ("games-H112", "judged-games-H112.npy"),
    ("both-H112", "judged-both-H112.npy"),
    ("games-threats", "judged-games-threats.npy"),
    ("both-threats", "judged-both-threats.npy"),
]:
    p = ROOT / "research/rootwise/build" / fname
    if p.exists():
        rows.append((label, np.load(p)[:, 0]))

for pt in sorted((ROOT / "research/bigdata/models").glob("*.pt")):
    ck = torch.load(pt, weights_only=False)
    a = ck["args"]
    m = tg.BigNet(ck["feat_mode"], ck["feat_dim"], a["H"], ck["head_type"], a.get("l2", 16), a.get("l3", 16), a.get("H_tac", 64), a.get("qat_l1", False)).cuda()
    m.load_state_dict(ck["state_dict"], strict=False)
    m.eval()
    us, th, _, _ = et.extract_features(ck["feat_mode"], d)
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
    rows.append((pt.stem, np.concatenate(preds)))

print(f"\n{'model':24s} {'all_sd':>7s} {'order':>7s} {'slope':>6s} | {'quiet_sd':>8s} {'q_sl':>5s} | {'tact_sd':>8s} {'t_sl':>5s}")
print("-" * 82)
for name, pred in rows:
    sd_all, o_all, sl_all = et.score_predictions(pred, d, "sf19")
    (sd_q, sl_q), (sd_t, sl_t) = et.score_quiet_tactical(pred, d)
    print(f"{name:24s} {sd_all:7.1f} {o_all:6.2f}% {sl_all:6.3f} | {sd_q:8.1f} {sl_q:5.2f} | {sd_t:8.1f} {sl_t:5.2f}")
