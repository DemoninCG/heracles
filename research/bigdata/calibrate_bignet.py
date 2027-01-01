"""Fast GPU per-bucket (cal_gain, cal_tempo) calibration for any .pt / .bignet / .envnet model,
matching Heracles 3.6's exact positional std & tempo (identical to check_tempo.c / net8.py)
on held-out split==1 validation boards (trees.bin or env_data.bin).
"""
import argparse
from pathlib import Path
import numpy as np
import torch

import eval_trees as et
import train_gpu as tg

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"


@torch.no_grad()
def calibrate_model(pt_path: Path, ref_bin: Path, out_bignet: Path = None, tempo_only: bool = False):
    ck = torch.load(pt_path, weights_only=False)
    a = ck["args"]
    fm = ck["feat_mode"]
    ht = ck["head_type"]
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = tg.BigNet(
        fm, ck["feat_dim"], a["H"], ht,
        a.get("l2", 16), a.get("l3", 16), a.get("H_tac", 64), a.get("qat_l1", False),
    ).to(device)
    model.load_state_dict(ck["state_dict"], strict=False)
    model.eval()

    rows = np.fromfile(ref_bin, dtype=tg.ENV_ROW)
    rows = rows[rows["split"] == 1]
    N = len(rows)
    # Extract features for BOTH side=0 (White to move) and side=1 (Black to move) to measure exact tempo!
    d0 = {
        "sq": np.ascontiguousarray(rows["sq"], dtype=np.uint8),
        "pc": np.ascontiguousarray(rows["pc"], dtype=np.uint8),
        "nf": np.ascontiguousarray(rows["nf"], dtype=np.uint8),
        "stm": np.zeros(N, dtype=np.uint8),
        "wk": np.ascontiguousarray(rows["wk"], dtype=np.uint8),
        "bk": np.ascontiguousarray(rows["bk"], dtype=np.uint8),
    }
    d1 = dict(d0, stm=np.ones(N, dtype=np.uint8))
    bkt = np.ascontiguousarray(rows["bkt"], dtype=np.int32)
    mat_w = rows["mat"].astype(np.float32)

    def run_side(dd, mat_s):
        us, th, _, _ = et.extract_features(fm, dd)
        out = np.empty(N, dtype=np.float32)
        for i in range(0, N, 32768):
            j = min(N, i + 32768)
            p, _, _ = model(
                torch.from_numpy(us[i:j]).to(device),
                torch.from_numpy(th[i:j]).to(device),
                torch.from_numpy(bkt[i:j]).to(device).long(),
                torch.from_numpy(mat_s[i:j]).to(device),
            )
            out[i:j] = p.cpu().numpy()
        return out

    mw = run_side(d0, mat_w)
    mb = run_side(d1, -mat_w)

    # Also evaluate exact H3.6 (x1_check.envnet) on both sides for reference std(H) and tempo(H)
    from check_scales import load_envnet_h112, eval_h112
    hnet = load_envnet_h112(ROOT / "research/envelope/models/x1_check.envnet")
    # Load x1_check_cal if available for exact 3.6 tempo
    cal_x1 = ROOT / "research/envelope/models/x1_check_cal.envnet"
    if cal_x1.exists():
        hnet = load_envnet_h112(cal_x1)
    u0, t0, _, _ = et.extract_features(0, d0)
    u1, t1, _, _ = et.extract_features(0, d1)
    hw = eval_h112(hnet, u0, t0, bkt, mat_w)
    hb = eval_h112(hnet, u1, t1, bkt, -mat_w)

    pm = 0.5 * (mw - mb) - mat_w
    tm = 0.5 * (mw + mb)
    ph = 0.5 * (hw - hb) - mat_w
    th = 0.5 * (hw + hb)

    cal_g = np.ones(8, dtype=np.float32)
    cal_t = np.zeros(8, dtype=np.float32)
    print(f"Calibrating {pt_path.name} on {ref_bin.name} (N_val={N}):")
    print("bkt      n  std(M) std(H)   t(M)   t(H)  cal_g   cal_t")
    for b in range(8):
        m = (bkt == b)
        if m.sum() < 10:
            continue
        sm = float(pm[m].std())
        sh = float(ph[m].std())
        g = 1.0 if tempo_only else (sh / max(sm, 1e-3))
        dt = float(th[m].mean()) - g * float(tm[m].mean())
        cal_g[b] = g
        cal_t[b] = dt
        print(f"  {b} {m.sum():6d}  {sm:6.1f} {sh:6.1f}  {tm[m].mean():+5.1f}  {th[m].mean():+5.1f}  {g:5.3f}  {dt:+6.2f}")

    if out_bignet is not None:
        tg.export_bignet(model, fm, out_bignet)
        # Patch trailing 16 floats (cal_gain[8], cal_tempo[8]) in place!
        raw = bytearray(out_bignet.read_bytes())
        tail = np.concatenate([cal_g, cal_t]).astype(np.float32).tobytes()
        raw[-64:] = tail
        out_bignet.write_bytes(bytes(raw))
        print(f"Saved calibrated .bignet -> {out_bignet}")
    return cal_g, cal_t


def main():
    p = argparse.ArgumentParser()
    p.add_argument("pt", type=Path)
    p.add_argument("--ref", type=Path, default=tg.TREES_BIN)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--tempo-only", action="store_true")
    a = p.parse_args()
    calibrate_model(a.pt, a.ref, a.out, a.tempo_only)


if __name__ == "__main__":
    main()
