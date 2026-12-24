"""W1 incident 1 audit (plan.md "Incidents"): G1's worst-case bounds for all ten nets.

Lane bound, two sufficient conditions for "no packed 16-bit lane can overflow":
  * G1 as written (trials/integer.py): |B0| + the 33 largest |w| in the lane, any rows.
  * Per square: each square holds at most one piece and a position has at most 32,
    so |lane| <= |B0| + the 32 largest per-square maxima (max over the 12 piece rows).
Score bound: G1's (bound+15)//16 + 11247 < SCORE_MATE_IN_MAX (28872), for raw and k90t8 heads.
Empirical extremes on 240,000 real positions (big_avg_part02) for context.
"""
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import w1build  # noqa: E402

NETS = Path("/home/corban/heracles-tune-data/width/nets")
TUNE = Path("/home/corban/heracles-tune-data/nets")
DATA = "/home/corban/heracles-tune-data/sf/big_avg_part02.epd"
ARMS = {"C48_s1": (TUNE/"BIG20_s1.bin", None), "C48_s2": (TUNE/"BIG20_s2.bin", None)}
for a in ("N40", "W64", "W64q", "W80q"):
    for s in (1, 2):
        cb = NETS/f"{a}_s{s}.bin.cb"
        ARMS[f"{a}_s{s}"] = (NETS/f"{a}_s{s}.bin", cb if cb.exists() else None)


def quantized(model, cbfile):
    H, w0, b0, w1, b1 = w1build.read_model(model)
    cb = (w1build.exporter().make_qa128_codebook() if cbfile is None
          else [int(s) for s in Path(cbfile).read_text().split()])
    w = np.zeros((768, H), np.int64)
    w[w1build.ROWS] = np.asarray(cb)[w1build.nearest(w0[w1build.ROWS], cb)]
    qb0 = np.array([max(-30000, min(30000, int(round(float(v)*128)))) for v in b0])
    qw1 = np.array([max(-30000, min(30000, int(round(float(v)*400*1.57*16)))) for v in w1])
    qb1 = np.array([max(-30000, min(30000, int(round(float(v)*400*1.57*16)))) for v in b1])
    return H, w, qb0, qw1, qb1


def score_bound(w1, b1, H):
    q = np.arange(128)
    numer = w1[:, None]*q**2
    t = (np.sign(numer)*((abs(numer)+8192)//16384)).reshape(8, 2*H, 128)
    b = max(abs(t.min(2).sum(1)+b1).max(), abs(t.max(2).sum(1)+b1).max())
    return int(b), int((b+15)//16+11247)


def positions(n=240_000):
    P = "PNBRQKpnbrqk"
    pcs = np.full((n, 32), -1)
    sqs = np.zeros((n, 32), int)
    stm = np.zeros(n, int)
    with open(DATA) as fh:
        for i, line in enumerate(fh):
            if i >= n:
                break
            board, side = line.split("|")[0].split()[:2]
            sq, k = 56, 0
            for ch in board:
                if ch == "/":
                    sq -= 16
                elif ch <= "9":
                    sq += ord(ch)-48
                else:
                    pcs[i, k], sqs[i, k] = P.index(ch), sq
                    k += 1
                    sq += 1
            stm[i] = side == "b"
    valid = pcs >= 0
    ks = lambda c: (sqs*(valid & (pcs == 5+6*c))).sum(1)
    mw, mb = np.where(ks(0) & 4, 7, 0), 56 ^ np.where(ks(1) & 4, 7, 0)
    feats = []
    for c in (stm, 1-stm):
        m = np.where(c == 0, mw, mb)
        feats.append(np.where(valid, ((pcs+6*c[:, None]) % 12)*64+(sqs ^ m[:, None]), 768))
    phase = np.minimum(24, (np.array([0, 1, 1, 2, 4, 0])[np.where(valid, pcs % 6, 5)]*valid).sum(1))
    bkt = np.array([0, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5, 5, 6, 6, 6, 6, 7, 7, 7, 7, 7])[phase]
    return feats, bkt


def empirical(H, w, qb0, qw1, qb1, feats, bkt):
    wx = np.vstack([w, np.zeros((1, H), np.int64)])
    q = np.arange(128)
    numer = qw1[:, None]*q**2
    t = (np.sign(numer)*((abs(numer)+8192)//16384)).reshape(8, 2*H, 128)
    lane_max, nn_max = 0, 0
    for lo in range(0, len(bkt), 20000):
        lanes = np.concatenate([wx[f[lo:lo+20000]].sum(1)+qb0 for f in feats], 1)
        lane_max = max(lane_max, int(abs(lanes).max()))
        qq = np.clip(lanes, 0, 127)
        b = bkt[lo:lo+20000]
        s = t[b[:, None], np.arange(2*H), qq].sum(1)+qb1[b]
        nn_max = max(nn_max, int(abs(s).max()//16))
    return lane_max, nn_max


if __name__ == "__main__":
    feats, bkt = positions()
    out = {}
    for name, (model, cb) in ARMS.items():
        H, w, qb0, qw1, qb1 = quantized(model, cb)
        a = abs(w[w1build.ROWS])
        g1_lane = int((abs(qb0)+np.sort(a, axis=0)[-33:].sum(0)).max())
        per_sq = abs(w).reshape(12, 64, H).max(0)          # max over piece rows per square
        sq_lane = int((abs(qb0)+np.sort(per_sq, axis=0)[-32:].sum(0)).max())
        k = np.c_[qb1, qw1.reshape(8, 2*H)].astype(np.int64)
        k[3:] = np.rint(k[3:]*0.9).astype(np.int64)
        k[3:, 0] -= 128
        raw_b, raw_s = score_bound(qw1, qb1, H)
        k_b, k_s = score_bound(k[:, 1:].ravel(), k[:, 0], H)
        lane_e, nn_e = empirical(H, w, qb0, qw1, qb1, feats, bkt)
        out[name] = dict(H=H, g1_lane=g1_lane, per_square_lane=sq_lane, lane_ok=sq_lane <= 8191,
                         score_raw=raw_s, score_k90t8=k_s, score_ok=max(raw_s, k_s) < 28872,
                         empirical_max_lane=lane_e, empirical_max_nn_cp=nn_e)
        print(f"{name:8s} H{H:3d} lane: G1 {g1_lane:5d} per-square {sq_lane:5d} | score raw {raw_s:5d} k90t8 {k_s:5d}"
              f" (limit 28872) | empirical max lane {lane_e:5d}, max |NN| {nn_e:5d} cp", flush=True)
    Path(sys.argv[1] if len(sys.argv) > 1 else "g1_audit.json").write_text(json.dumps(out, indent=1)+"\n")
