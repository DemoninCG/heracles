"""Export & tempo-calibrate a trained PairLUTNet (.pt) to universal .plut binary format
with pre-baked exact 16x16 2D-PairLUT tables (448 KiB int16 on 68000 RAM) and audit
int8 accumulator headroom on the 181k unseen search-tree positions.
"""
import argparse
from pathlib import Path
import numpy as np
import torch

import eval_trees as et
import train_gpu as tg
import train_pairlut as tpl

ROOT = Path(__file__).resolve().parents[2]
PLUT_MAGIC = 0x504C5531  # "PLU1"


@torch.no_grad()
def export_plut(pt_path: Path, out_path: Path, ref_bin: Path = None, tempo_only: bool = True, int8_audit: bool = True):
    ck = torch.load(pt_path, weights_only=False)
    a = ck["args"]
    fm = tg.FEAT_MAP[a["feat"]]
    fdim = int(ck["state_dict"]["emb.weight"].shape[0]) - 1
    H = a["H"]
    levels = int(a.get("levels", 16))
    rich2d = bool(a.get("rich2d", False))
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    m = tpl.PairLUTNet(fm, fdim, H, q4=True, levels=levels, rich2d=rich2d).to(device)
    m.load_state_dict(ck["state_dict"], strict=False)
    m.eval()

    cal_g = np.ones(8, dtype=np.float32)
    cal_t = np.zeros(8, dtype=np.float32)

    if ref_bin is not None:
        rows = np.fromfile(ref_bin, dtype=tg.ENV_ROW)
        rows = rows[rows["split"] == 1]
        N = len(rows)
        bkt = np.ascontiguousarray(rows["bkt"], dtype=np.int32)
        mat_w = rows["mat"].astype(np.float32)
        d0 = {
            "sq": np.ascontiguousarray(rows["sq"], dtype=np.uint8),
            "pc": np.ascontiguousarray(rows["pc"], dtype=np.uint8),
            "nf": np.ascontiguousarray(rows["nf"], dtype=np.uint8),
            "stm": np.zeros(N, dtype=np.uint8),
            "wk": np.ascontiguousarray(rows["wk"], dtype=np.uint8),
            "bk": np.ascontiguousarray(rows["bk"], dtype=np.uint8),
        }
        d1 = dict(d0, stm=np.ones(N, dtype=np.uint8))

        def eval_side(d_side, mat_s):
            us, th, _, _ = et.extract_features(fm, d_side)
            preds = np.empty(N, dtype=np.float32)
            for i in range(0, N, 32768):
                j = min(N, i + 32768)
                out = m(
                    torch.from_numpy(us[i:j]).to(device),
                    torch.from_numpy(th[i:j]).to(device),
                    torch.from_numpy(bkt[i:j]).to(device).long(),
                    torch.from_numpy(mat_s[i:j]).to(device),
                )[0]
                preds[i:j] = out.cpu().numpy()
            return preds

        mw = eval_side(d0, mat_w)
        mb = eval_side(d1, -mat_w)

        from check_scales import load_envnet_h112, eval_h112
        cal_x1 = ROOT / "research/envelope/models/x1_check_cal.envnet"
        hnet = load_envnet_h112(cal_x1 if cal_x1.exists() else tg.X1_ENVNET)
        u0, t0, _, _ = et.extract_features(0, d0)
        u1, t1, _, _ = et.extract_features(0, d1)
        hw = eval_h112(hnet, u0, t0, bkt, mat_w)
        hb = eval_h112(hnet, u1, t1, bkt, -mat_w)

        pm, tm = 0.5 * (mw - mb) - mat_w, 0.5 * (mw + mb)
        ph, th_ = 0.5 * (hw - hb) - mat_w, 0.5 * (hw + hb)
        print(f"Calibrating {pt_path.name} (tempo_only={tempo_only}) on {ref_bin.name}:")
        for b in range(8):
            mk = (bkt == b)
            if mk.sum() < 10:
                continue
            sm, sh = float(pm[mk].std()), float(ph[mk].std())
            g = 1.0 if tempo_only else (sh / max(sm, 1e-3))
            dt = float(th_[mk].mean()) - g * float(tm[mk].mean())
            cal_g[b], cal_t[b] = g, dt
            print(f"  b{b}: std(M)={sm:5.1f} std(H)={sh:5.1f} t(M)={tm[mk].mean():+5.1f} t(H)={th_[mk].mean():+5.1f} g={g:.3f} dt={dt:+6.2f}")

    # Pre-bake exact (levels x levels) 2D-PairLUT tables [8, 2, H//2, levels*levels]
    w1 = m.w1.detach().cpu().numpy()
    u1 = m.u1.detach().cpu().numpy()
    h1 = m.h1.detach().cpu().numpy()
    wxy = m.w_xy.detach().cpu().numpy()
    wmn = m.w_min.detach().cpu().numpy()
    b1 = m.b1.detach().cpu().numpy()
    if rich2d:
        wmx = m.w_max.detach().cpu().numpy()
        wdf = m.w_dif.detach().cpu().numpy()
        wsm = m.w_sum.detach().cpu().numpy()
        whx = m.w_hxy.detach().cpu().numpy()

    qs = np.arange(levels, dtype=np.float32) / float(levels - 1)
    x = qs[:, None]  # (L, 1)
    y = qs[None, :]  # (1, L)
    hx = np.maximum(x - 0.5, 0.0)
    hy = np.maximum(y - 0.5, 0.0)
    su = np.maximum(x + y - 1.0, 0.0)
    P = H // 2
    L2 = levels * levels
    lut = np.empty((8, 2, P, L2), dtype=np.float32)
    for b in range(8):
        for v in range(2):
            for p in range(P):
                i0, i1 = 2 * p, 2 * p + 1
                grid = (
                    w1[b, v, i0] * (x * x) + u1[b, v, i0] * x + h1[b, v, i0] * (hx * hx)
                    + w1[b, v, i1] * (y * y) + u1[b, v, i1] * y + h1[b, v, i1] * (hy * hy)
                    + wxy[b, v, p] * (x * y) + wmn[b, v, p] * np.minimum(x, y)
                )
                if rich2d:
                    grid = grid + (
                        wmx[b, v, p] * np.maximum(x, y)
                        + wdf[b, v, p] * ((x - y) ** 2)
                        + wsm[b, v, p] * (su * su)
                        + whx[b, v, p] * (hx * hy)
                    )
                lut[b, v, p] = grid.reshape(L2)

    if int8_audit:
        # Audit raw pre-clamp accumulator range for 4x int8 packed 68000 SIMD!
        d = et.load_unseen_trees()
        vus, vth, _, _ = et.extract_features(fm, d)
        w0_np = m.emb.weight[:fdim].detach().cpu().numpy()
        b0_np = m.b0.detach().cpu().numpy()
        w0_pad = np.vstack([w0_np, np.zeros((1, H), np.float32)])
        # Sample 30k positions for fast min/max & int8 quantization simulation
        sel = slice(0, min(30000, len(d["bkt"])))
        raw_u = w0_pad[vus[sel]].sum(axis=1) + b0_np
        raw_t = w0_pad[vth[sel]].sum(axis=1) + b0_np
        raw_all = np.concatenate([raw_u, raw_t], axis=0)
        p01, p99 = np.percentile(raw_all, [0.1, 99.9])
        mn, mx = float(raw_all.min()), float(raw_all.max())
        ov48 = float(((raw_all < -127.0 / 48.0) | (raw_all > 127.0 / 48.0)).mean()) * 100.0
        ov32 = float(((raw_all < -127.0 / 32.0) | (raw_all > 127.0 / 32.0)).mean()) * 100.0
        # Check exact LUT + 2D interaction gain vs univariate-only ablation!
        qu = np.clip(np.rint(np.clip(raw_u, 0, 1) * float(levels - 1)), 0, levels - 1).astype(np.int32)
        qt = np.clip(np.rint(np.clip(raw_t, 0, 1) * float(levels - 1)), 0, levels - 1).astype(np.int32)
        act_lane = float(((qu > 0).mean() + (qt > 0).mean()) * 0.5) * 100.0
        act_pair = float((((qu[:, 0::2] | qu[:, 1::2]) > 0).mean() + ((qt[:, 0::2] | qt[:, 1::2]) > 0).mean()) * 0.5) * 100.0
        act_quad = float((((qu.reshape(-1, H // 4, 4) > 0).any(axis=2)).mean() + ((qt.reshape(-1, H // 4, 4) > 0).any(axis=2)).mean()) * 0.5) * 100.0
        print(f"Int8-SIMD audit: raw acc min={mn:.2f} p0.1={p01:.2f} p99.9={p99:.2f} max={mx:.2f} | "
              f"overflow@48={ov48:.4f}% @32={ov32:.4f}%")
        print(f"Sparsity audit : active lane={act_lane:.1f}% | active pair(2)={act_pair:.1f}% | active quad(4)={act_quad:.1f}%")
        print(f"2D cross rms   : |w_xy|_rms={float(np.sqrt((wxy**2).mean())):.4f} |w_min|_rms={float(np.sqrt((wmn**2).mean())):.4f} "
              f"(vs |w1|_rms={float(np.sqrt((w1**2).mean())):.4f})")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        hdr = np.array([PLUT_MAGIC, fm, H, fdim, levels, 0, 0, 0], dtype=np.int32)
        hdr.tofile(f)
        m.emb.weight[:fdim].detach().cpu().numpy().astype(np.float32).tofile(f)
        m.b0.detach().cpu().numpy().astype(np.float32).tofile(f)
        lut.astype(np.float32).tofile(f)
        b1.astype(np.float32).tofile(f)
        cal_g.tofile(f)
        cal_t.tofile(f)
    print(f"Exported .plut -> {out_path}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("pt", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--ref", type=Path, default=tg.GAMES_BIN)
    p.add_argument("--full-cal", action="store_true")
    a = p.parse_args()
    export_plut(a.pt, a.out, a.ref, tempo_only=not a.full_cal)


if __name__ == "__main__":
    main()
