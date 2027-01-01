"""Check orthogonality of novel PieceGNN (G1) vs Dual-Stream NNUE (M2_Dual_V3_32) and analyze
where the remaining ~92 cp error lives (by phase bucket, quiet vs tactical, material imbalance).
"""
from pathlib import Path
import numpy as np
import torch

import eval_trees as et
import train_gpu as tg
import train_gnn as gn

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"
device = torch.device("cuda")
d = et.load_unseen_trees()
N = len(d["nf"])

# 1. Load M2_Dual_V3_32
ck2 = torch.load(BIG / "models/M2_Dual_V3_32.pt", weights_only=False)
a2 = ck2["args"]
m2 = tg.BigNet(ck2["feat_mode"], ck2["feat_dim"], a2["H"], ck2["head_type"],
               a2["l2"], a2["l3"], a2["H_tac"], a2["qat_l1"]).to(device)
m2.load_state_dict(ck2["state_dict"], strict=False); m2.eval()
us2, th2, _, _ = et.extract_features(ck2["feat_mode"], d)
p_m2 = np.empty(N, dtype=np.float32)
with torch.no_grad():
    for i in range(0, N, 32768):
        j = min(N, i + 32768)
        out, _, _ = m2(torch.from_numpy(us2[i:j]).to(device), torch.from_numpy(th2[i:j]).to(device),
                       torch.from_numpy(d["bkt"][i:j]).to(device).long(), torch.from_numpy(d["mat_stm"][i:j]).to(device))
        p_m2[i:j] = out.cpu().numpy()

# 2. Load G1_PieceGNN_D24_R3
ckg = torch.load(BIG / "models/G1_PieceGNN_D24_R3.pt", weights_only=False)
ag = ckg["args"]
mg = gn.PieceGNN(ag["D"], ag["rounds"], ag["l2"], ag["l3"], ag["qat"]).to(device)
mg.load_state_dict(ckg["state_dict"], strict=False); mg.eval()
dll = gn.get_gdll()
v_tok = np.empty((N, 32), np.int32); v_pl = np.empty((N, 32), np.int32)
v_fl = np.empty((N, 32), np.uint8); v_mk = np.empty((N, 32), np.uint8)
v_adj = np.empty((N, 8, 32), np.int32)
dll.extract_graphs(N, np.ascontiguousarray(d["sq"]).ctypes.data, np.ascontiguousarray(d["pc"]).ctypes.data,
                   np.ascontiguousarray(d["nf"]).ctypes.data, np.ascontiguousarray(d["stm"]).ctypes.data,
                   np.ascontiguousarray(d["wk"]).ctypes.data, np.ascontiguousarray(d["bk"]).ctypes.data,
                   v_tok.ctypes.data, v_pl.ctypes.data, v_fl.ctypes.data, v_mk.ctypes.data, v_adj.ctypes.data)
p_g1 = np.empty(N, dtype=np.float32)
with torch.no_grad():
    for i in range(0, N, 4096):
        j = min(N, i + 4096)
        out, _ = mg(torch.from_numpy(v_tok[i:j]).to(device).long(), torch.from_numpy(v_pl[i:j]).to(device).long(),
                    torch.from_numpy(v_fl[i:j]).to(device).long(), torch.from_numpy(v_mk[i:j]).to(device).float(),
                    torch.from_numpy(v_adj[i:j]).to(device), torch.from_numpy(d["bkt"][i:j]).to(device).long(),
                    torch.from_numpy(d["mat_stm"][i:j]).to(device))
        p_g1[i:j] = out.cpu().numpy()

# 3. Blend test M2 + alpha * G1
print("=== Orthogonality Test: (1-a)*M2_Dual_V3_32 + a*G1_PieceGNN_D24_R3 ===")
for a in [0.0, 0.10, 0.15, 0.20, 0.25, 0.35, 1.0]:
    blend = (1.0 - a) * p_m2 + a * p_g1
    sd, ord_, sl = et.score_predictions(blend, d, "sf19")
    (q, _), (t, _) = et.score_quiet_tactical(blend, d)
    print(f"  alpha={a:4.2f} | all={sd:6.2f}  q={q:5.1f}  t={t:5.1f}  ord={ord_:5.2f}%  sl={sl:.3f}")

# 4. Also check residual correlation between (SF19 - M2) and (G1 - M2)
e_m2 = np.clip(d["sf19"] - 1.16 * p_m2, -400, 400)
e_g1 = np.clip(d["sf19"] - 1.00 * p_g1, -400, 400)
diff_gm = np.clip(p_g1 - 1.16 * p_m2, -400, 400)
print(f"\ncorr(err_M2, err_G1) = {np.corrcoef(e_m2, e_g1)[0,1]:.4f}  |  corr(err_M2, G1 - M2) = {np.corrcoef(e_m2, diff_gm)[0,1]:+.4f}")

# 5. Per-bucket breakdown of M2 error vs H3.6
print("\n=== M2_Dual_V3_32 Error by Phase Bucket (vs H3.6) ===")
for b in range(8):
    mk = (d["bkt"] == b)
    if mk.sum() < 200: continue
    y = np.clip(d["sf19"][mk], -1500, 1500)
    v2 = np.clip(p_m2[mk], -1500, 1500)
    vh = np.clip(d["h36"][mk], -1500, 1500)
    vg = np.clip(p_g1[mk], -1500, 1500)
    sl2 = np.cov(y, v2)[0,1] / np.var(v2)
    slg = np.cov(y, vg)[0,1] / np.var(vg)
    r2 = np.sqrt(np.mean(np.clip(y - sl2*v2, -400, 400)**2))
    rh = np.sqrt(np.mean(np.clip(y - vh, -400, 400)**2))
    rg = np.sqrt(np.mean(np.clip(y - slg*vg, -400, 400)**2))
    print(f"  bkt {b} (n={mk.sum():6d}): H3.6={rh:5.1f}  M2={r2:5.1f}  G1={rg:5.1f}")
