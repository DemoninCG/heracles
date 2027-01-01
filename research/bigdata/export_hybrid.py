"""Export & tempo-calibrate a trained HybridKB8GNN (.pt) to universal .hgnn binary format
for bit-exact C++ qsearch settlement (after_cap_sd) and live matches against Heracles 3.6!
"""
import argparse
from pathlib import Path
import numpy as np
import torch

import eval_trees as et
import train_gpu as tg
import train_hybrid_gnn as thg

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"
HGNN_MAGIC = 0x48474E31  # "HGN1"


@torch.no_grad()
def export_hgnn(pt_path: Path, out_path: Path, ref_bin: Path = None, tempo_only: bool = True):
    ck = torch.load(pt_path, weights_only=False)
    a = ck["args"]
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    m = thg.HybridKB8GNN(a["H_pos"], a["D"], a["rounds"], a["l2"], a["l3"], a["qat"]).to(device)
    m.load_state_dict(ck["state_dict"], strict=False)
    m.eval()

    cal_g = np.ones(8, dtype=np.float32)
    cal_t = np.zeros(8, dtype=np.float32)

    if ref_bin is not None:
        rows = np.fromfile(ref_bin, dtype=tg.ENV_ROW)
        rows = rows[rows["split"] == 1]
        N = len(rows)
        dll = thg.get_hdll()
        bkt = np.ascontiguousarray(rows["bkt"], dtype=np.int32)
        mat_w = rows["mat"].astype(np.float32)
        sq = np.ascontiguousarray(rows["sq"], dtype=np.uint8)
        pc = np.ascontiguousarray(rows["pc"], dtype=np.uint8)
        nf = np.ascontiguousarray(rows["nf"], dtype=np.uint8)
        wk = np.ascontiguousarray(rows["wk"], dtype=np.uint8)
        bk = np.ascontiguousarray(rows["bk"], dtype=np.uint8)

        def eval_side(side_val: int, mat_s: np.ndarray):
            stm = np.full(N, side_val, dtype=np.uint8)
            ut = np.empty((N, 32), np.int32); up = np.empty((N, 32), np.int32)
            tt = np.empty((N, 32), np.int32); tp = np.empty((N, 32), np.int32)
            fl = np.empty((N, 32), np.uint8); mk = np.empty((N, 32), np.uint8)
            adj = np.empty((N, 8, 32), np.int32)
            dll.extract_hybrid(
                N, sq.ctypes.data, pc.ctypes.data, nf.ctypes.data,
                stm.ctypes.data, wk.ctypes.data, bk.ctypes.data,
                ut.ctypes.data, up.ctypes.data, tt.ctypes.data, tp.ctypes.data,
                fl.ctypes.data, mk.ctypes.data, adj.ctypes.data,
            )
            preds = np.empty(N, dtype=np.float32)
            for i in range(0, N, 4096):
                j = min(N, i + 4096)
                out, _, _, _ = m(
                    torch.from_numpy(ut[i:j]).to(device).long(),
                    torch.from_numpy(up[i:j]).to(device).long(),
                    torch.from_numpy(tt[i:j]).to(device).long(),
                    torch.from_numpy(tp[i:j]).to(device).long(),
                    torch.from_numpy(fl[i:j]).to(device).long(),
                    torch.from_numpy(mk[i:j]).to(device).float(),
                    torch.from_numpy(adj[i:j]).to(device),
                    torch.from_numpy(bkt[i:j]).to(device).long(),
                    torch.from_numpy(mat_s[i:j]).to(device),
                )
                preds[i:j] = out.cpu().numpy()
            return preds

        mw = eval_side(0, mat_w)
        mb = eval_side(1, -mat_w)

        from check_scales import load_envnet_h112, eval_h112
        cal_x1 = ROOT / "research/envelope/models/x1_check_cal.envnet"
        hnet = load_envnet_h112(cal_x1 if cal_x1.exists() else tg.X1_ENVNET)
        d0 = {"sq": sq, "pc": pc, "nf": nf, "stm": np.zeros(N, np.uint8), "wk": wk, "bk": bk}
        d1 = dict(d0, stm=np.ones(N, np.uint8))
        u0, t0, _, _ = et.extract_features(0, d0)
        u1, t1, _, _ = et.extract_features(0, d1)
        hw = eval_h112(hnet, u0, t0, bkt, mat_w)
        hb = eval_h112(hnet, u1, t1, bkt, -mat_w)

        pm, tm = 0.5 * (mw - mb) - mat_w, 0.5 * (mw + mb)
        ph, th = 0.5 * (hw - hb) - mat_w, 0.5 * (hw + hb)
        print(f"Calibrating {pt_path.name} (tempo_only={tempo_only}) on {ref_bin.name}:")
        for b in range(8):
            mk = (bkt == b)
            if mk.sum() < 10:
                continue
            sm, sh = float(pm[mk].std()), float(ph[mk].std())
            g = 1.0 if tempo_only else (sh / max(sm, 1e-3))
            dt = float(th[mk].mean()) - g * float(tm[mk].mean())
            cal_g[b], cal_t[b] = g, dt
            print(f"  b{b}: std(M)={sm:5.1f} std(H)={sh:5.1f} t(M)={tm[mk].mean():+5.1f} t(H)={th[mk].mean():+5.1f} g={g:.3f} dt={dt:+6.2f}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        hdr = np.array([HGNN_MAGIC, m.H_pos, m.D, m.rounds, m.l2, m.l3, int(m.qat), 0], dtype=np.int32)
        hdr.tofile(f)
        tensors = [
            m.pos_plain.weight[:768], m.pos_kb8.weight[:6144], m.b0_pos,
            m.w1, m.u1, m.h1, m.b1,
            m.g_plain.weight[:768], m.g_kb8.weight[:6144], m.g_flags.weight[:256], m.gb0,
            m.w_rel, m.w_self, m.b_mp,
            m.w_pc, m.u_pc,
            m.w2, m.b2, m.w3, m.b3, m.w3_out,
        ]
        for t in tensors:
            t.detach().cpu().numpy().astype(np.float32).tofile(f)
        cal_g.tofile(f)
        cal_t.tofile(f)
    print(f"Exported .hgnn -> {out_path}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("pt", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--ref", type=Path, default=tg.GAMES_BIN)
    p.add_argument("--full-cal", action="store_true")
    a = p.parse_args()
    export_hgnn(a.pt, a.out, a.ref, tempo_only=not a.full_cal)


if __name__ == "__main__":
    main()
