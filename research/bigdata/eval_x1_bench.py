"""Offline multi-axis exact-integer evaluator for Track 1A (`*.nnue_data_v33.h` headers).
Evaluates every header using the exact Heracles 3.6 integer arithmetic (`nnue_lanes.Network` decode)
on 181,252 unseen `dev_trees` positions across:
  - SF19 static eval (`sf19`): all_sd, same-mover ord%, slope, quiet SD, tactical SD, per-bucket SD[0..7]
  - SF19 quiescence-settled eval (`sf19_q`): q_sd, q_ord%, q_slope
  - Sparsity & binary metadata: active/224, sat%, Rice L0 bytes, corr vs shipped x1 (pos_sym per bucket)
Does NOT touch any match book (`search37/dev`, `search37/final`, `second`, `confirm`).
"""
import re
import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"
ENGINE = ROOT / "heracles/engine"
MAC = ROOT / "heracles/mac"
sys.path.insert(0, str(BIG))
sys.path.insert(0, str(MAC))

import eval_trees as et
import nnue_lanes


def eval_header(hdr_path: Path, d_dev, vus, vth):
    net = nnue_lanes.Network(hdr_path)
    txt = hdr_path.read_text(encoding="utf8")
    m_l0 = re.search(r"NNUE_L0_COMP\[(\d+)\]", txt)
    rice_b = int(m_l0.group(1)) if m_l0 else -1

    x_q = np.arange(128, dtype=np.int64)
    v = (net.w1[..., None] * x_q * x_q
         + net.u1[..., None] * (128 * x_q)
         + net.h1[..., None] * np.maximum(x_q - 64, 0) ** 2)
    T = (np.sign(v) * ((np.abs(v) + 8192) >> 14)).reshape(8, 2, 112, 128).astype(np.int32)
    w_pad = np.zeros((769, 112), dtype=np.int32)
    w_pad[:768] = net.w0.reshape(768, 112).astype(np.int32)
    b0 = net.b0.astype(np.int32)
    B = net.b1.astype(np.int32)

    N = len(d_dev["bkt"])
    pred = np.empty(N, dtype=np.float64)
    pos_sym = np.empty(N, dtype=np.float64)
    act_sum = sat_sum = 0
    ar = np.arange(112)
    bkt = d_dev["bkt"].astype(np.int32)
    mat = d_dev["mat_stm"]
    for i in range(0, N, 8192):
        sl = slice(i, min(i + 8192, N))
        bk = bkt[sl]
        qu = np.clip(w_pad[vus[sl]].sum(1, dtype=np.int32) + b0, 0, 127)
        qt = np.clip(w_pad[vth[sl]].sum(1, dtype=np.int32) + b0, 0, 127)
        act_sum += int(np.count_nonzero(qu)) + int(np.count_nonzero(qt))
        sat_sum += int((qu == 127).sum()) + int((qt == 127).sum())
        sn = B[bk] + T[bk[:, None], 0, ar, qu].sum(1) + T[bk[:, None], 1, ar, qt].sum(1)
        sf = B[bk] + T[bk[:, None], 0, ar, qt].sum(1) + T[bk[:, None], 1, ar, qu].sum(1)
        qn = (sn >> 4).astype(np.float64)
        qf = (sf >> 4).astype(np.float64)
        pred[sl] = mat[sl] + qn
        pos_sym[sl] = 0.5 * (qn - qf)

    sd, ord_p, slp = et.score_predictions(pred, d_dev, "sf19")
    q_sd, q_ord, q_slp = et.score_predictions(pred, d_dev, "sf19_q")
    (qu_sd, _), (ta_sd, _) = et.score_quiet_tactical(pred, d_dev)
    y = d_dev["sf19"] * 0.90
    bkt_sds = [round(float(np.std(pred[(bkt == b) & (np.abs(y) < 1500)] - y[(bkt == b) & (np.abs(y) < 1500)])), 1) for b in range(8)]
    return dict(
        name=hdr_path.name.replace(".nnue_data_v33.h", ""),
        sd=sd, ord=ord_p, slp=slp,
        q_sd=q_sd, q_ord=q_ord, q_slp=q_slp,
        quiet_sd=qu_sd, tact_sd=ta_sd,
        act=act_sum / N, sat=100.0 * sat_sum / (N * 224.0),
        rice_b=rice_b, bkt_sds=bkt_sds, pos_sym=pos_sym,
    )


def main():
    paths = [ENGINE / "nnue_data_v33.h"] + [Path(p) for p in sys.argv[1:]]
    d_dev = et.load_unseen_trees()
    vus, vth, _, _ = et.extract_features(0, d_dev)
    res = [eval_header(p, d_dev, vus, vth) for p in paths]
    ref_pos = res[0]["pos_sym"]
    print(f"{'Name':14s} | {'sf19 SD':>7s} {'ord%':>6s} {'slp':>5s} | {'sf19_q SD':>9s} {'q_ord%':>6s} | {'quiet':>6s} {'tact':>6s} | {'act/224':>7s} {'sat%':>5s} {'L0 B':>6s} | {'corr':>5s}")
    print("-" * 116)
    for r in res:
        c = float(np.corrcoef(ref_pos, r["pos_sym"])[0, 1])
        nm = "x1 (3.6)" if r["name"] == "nnue_data_v33.h" else r["name"]
        print(f"{nm:14s} | {r['sd']:7.2f} {r['ord']:6.2f} {r['slp']:5.3f} | {r['q_sd']:9.2f} {r['q_ord']:6.2f} | "
              f"{r['quiet_sd']:6.2f} {r['tact_sd']:6.2f} | {r['act']:7.2f} {r['sat']:5.2f} {r['rice_b']:6d} | {c:5.3f}")
    print("\nPer-bucket SD (vs SF19*0.90, |y|<1500):")
    for r in res:
        nm = "x1 (3.6)" if r["name"] == "nnue_data_v33.h" else r["name"]
        print(f"  {nm:14s}: {r['bkt_sds']}")


if __name__ == "__main__":
    main()
