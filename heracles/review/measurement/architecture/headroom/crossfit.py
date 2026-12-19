"""Cross-fitted headroom of readout tables on frozen X01 lanes (better-powered
follow-up to readout_probe.py, whose large models early-stopped near their
starting points at 130k training positions).

1. Calibration: per-bucket gain and offset on X01's own output, fitted to labels.
   K90T8 (found by games) corresponds to gain .9 and offset -128/25.12 = -5.1 cp
   (training scale) above phase six.
2. Every candidate table is scored by one Gauss-Newton ridge step fitted on the
   train split and evaluated with the exact loss on holdout, alongside its
   in-sample gain and the in-sample gain expected from noise alone.
3. Sets of tables are fitted jointly by sparse ridge regression on the
   linearised problem, ridge chosen on validation, exact loss on holdout.
Single thread. Same data, lanes, splits and loss as readout_probe.py.
"""
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import scipy.sparse as sp
from scipy.optimize import minimize
from scipy.sparse.linalg import lsqr

sys.path.insert(0, "/home/corban/heracles/heracles/trials")
from integer import arrays, decode, lut  # noqa: E402

NET = "/home/corban/heracles-exact/heracles/build/exact/X01/heracles/engine/nnue_data.h"
DATA = "/home/corban/heracles-tune-data/sf/big_avg_part02.epd"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("crossfit_result.json")
N_TOTAL = int(os.environ.get("PROBE_N", 240_000))
BLOCK = int(os.environ.get("PROBE_BLOCK", 5_000))
K = np.log(10) / 400
MAT_TRAIN = np.array([60, 215, 225, 330, 625, 0])
PHASE_WT = np.array([0, 1, 1, 2, 4, 0])
BKT = np.array([0, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5, 5, 6, 6, 6, 6, 7, 7, 7, 7, 7])
T0 = time.time()
LOG = dict(data=DATA, n_total=N_TOTAL, block=BLOCK)


def say(*a):
    print(f"[{time.time()-T0:7.1f}s]", *a, flush=True)


net = arrays(Path(NET).read_text())
W0x = np.vstack([decode(net), np.zeros((1, 48), int)]).astype(np.int32)
B0 = net["NNUE_B0"].astype(np.int32)
TLUT = lut(net).astype(np.int64)
B1 = net["NNUE_B1"].astype(np.int64)

PIECES = "PNBRQKpnbrqk"
pcs = np.full((N_TOTAL, 32), -1, np.int16)
sqs = np.zeros((N_TOTAL, 32), np.int16)
stm = np.zeros(N_TOTAL, np.int8)
label = np.zeros(N_TOTAL)
with open(DATA) as fh:
    for i, line in enumerate(fh):
        if i >= N_TOTAL:
            break
        fen, lab, _ = line.split("|")
        board, side = fen.split()[:2]
        sq, k = 56, 0
        for ch in board:
            if ch == "/":
                sq -= 16
            elif ch <= "9":
                sq += ord(ch) - 48
            else:
                pcs[i, k], sqs[i, k] = PIECES.index(ch), sq
                k += 1
                sq += 1
        stm[i] = side == "b"
        label[i] = int(lab)
valid = pcs >= 0
pt = np.where(valid, pcs % 6, 5)
col = np.where(valid, pcs // 6, 0)
bucket = BKT[np.minimum(24, (PHASE_WT[pt] * valid).sum(1))]
mat_w = (np.where(col == 0, 1, -1) * MAT_TRAIN[pt] * valid).sum(1).astype(float)
sgn = np.where(stm == 0, 1.0, -1.0)
y = 1 / (1 + np.exp(-K * label))
ksq = lambda c: (sqs * (valid & (pcs == 5 + 6 * c))).sum(1)
mw, mb = np.where(ksq(0) & 4, 7, 0), 56 ^ np.where(ksq(1) & 4, 7, 0)
c_us = stm.astype(np.int64)
raw = np.zeros((N_TOTAL, 96), np.int32)
for v, c in enumerate((c_us, 1 - c_us)):
    m = np.where(c == 0, mw, mb)
    f = np.where(valid, ((pcs + 6 * c[:, None]) % 12) * 64 + (sqs ^ m[:, None]), 768).astype(np.int32)
    for lo in range(0, N_TOTAL, 20_000):
        raw[lo:lo + 20_000, 48 * v:48 * v + 48] = W0x[f[lo:lo + 20_000]].sum(1) + B0
q = np.clip(raw, 0, 127)
fx = (TLUT[bucket[:, None], np.arange(96), q].sum(1) + B1[bucket]) / 16.0 / 1.57   # X01, stm cp, train scale
blk = np.arange(N_TOTAL) // BLOCK
split = np.where(blk % 3 == 2, "hold", np.where(blk % 9 == 0, "va", "tr"))
S = {k: np.nonzero(split == k)[0] for k in ("tr", "va", "hold")}
say("data ready", {k: len(v) for k, v in S.items()})


def sig(x):
    return 1 / (1 + np.exp(-x))


def loss_vec(idx, f):
    e = sig(K * (sgn[idx] * f + mat_w[idx])) - y[idx]
    return e * e


# ---------------------------------------------------------------- 1. calibration on X01's output
def fit_calib(per_bucket, use_gain=True, use_off=True):
    tr = S["tr"]
    nb = 8 if per_bucket else 1
    bi = bucket[tr] if per_bucket else np.zeros(len(tr), int)

    def unpack(t):
        g = t[:nb] if use_gain else np.ones(nb)
        o = t[(nb if use_gain else 0):] if use_off else np.zeros(nb)
        return g, o

    def obj(t):
        g, o = unpack(t)
        f = g[bi] * fx[tr] + o[bi]
        p = sig(K * (sgn[tr] * f + mat_w[tr]))
        e = p - y[tr]
        d = 2e4 * e * p * (1 - p) * K * sgn[tr] / len(tr)
        gg = np.bincount(bi, d * fx[tr], nb) if use_gain else np.zeros(0)
        go = np.bincount(bi, d, nb) if use_off else np.zeros(0)
        return 1e4 * np.mean(e * e), np.concatenate([gg, go])
    t0 = np.concatenate([np.ones(nb) if use_gain else [], np.zeros(nb) if use_off else []])
    r = minimize(obj, t0, jac=True, method="L-BFGS-B", options=dict(maxiter=200, ftol=1e-14, gtol=1e-10))
    g, o = unpack(r.x)
    return g, o


CAL = {}
base_hold = loss_vec(S["hold"], fx[S["hold"]])
LOG["x01_hold_mse_e4"] = float(base_hold.mean() * 1e4)
for name, pb, ug, uo in [("global_gain_offset", False, True, True), ("bucket_gain_offset", True, True, True),
                         ("bucket_gain_only", True, True, False), ("bucket_offset_only", True, False, True)]:
    g, o = fit_calib(pb, ug, uo)
    bi = bucket if pb else np.zeros(N_TOTAL, int)
    fc = g[bi] * fx + o[bi]
    lh = loss_vec(S["hold"], fc[S["hold"]])
    CAL[name] = dict(gain=np.round(g, 4).tolist(), offset_cp=np.round(o, 2).tolist(),
                     offset_engine_cp=np.round(o * 1.57, 2).tolist(),
                     hold_mse_e4=float(lh.mean() * 1e4), delta_vs_x01_e4=float((lh - base_hold).mean() * 1e4))
    say(f"calib {name:20s} gain {np.round(g, 3)} offset(engine cp) {np.round(o * 1.57, 1)} "
        f"hold {lh.mean()*1e4:.4f} (d {((lh - base_hold).mean()*1e4):+.4f})")
# K90T8 itself, applied as in the 3.3 head (buckets 3-7 only)
k9 = np.where(bucket >= 3, 0.9 * fx - 128 / 25.12, fx)
lh = loss_vec(S["hold"], k9[S["hold"]])
CAL["K90T8_as_shipped_in_3.3"] = dict(hold_mse_e4=float(lh.mean() * 1e4), delta_vs_x01_e4=float((lh - base_hold).mean() * 1e4))
say(f"calib K90T8 (games' choice)   hold {lh.mean()*1e4:.4f} (d {((lh - base_hold).mean()*1e4):+.4f})")
LOG["calibration"] = CAL

# base for the table analysis: X01 with per-bucket gain+offset
g, o = fit_calib(True, True, True)
fb = g[bucket] * fx + o[bucket]
p_all = sig(K * (sgn * fb + mat_w))
J_all = p_all * (1 - p_all) * K * sgn                       # d p / d f
r_all = y - p_all
base_hold = loss_vec(S["hold"], fb[S["hold"]])
LOG["base_hold_mse_e4"] = float(base_hold.mean() * 1e4)

# ---------------------------------------------------------------- candidate tables
edges = []
trq = q[S["tr"]]
for l in range(96):
    pos = trq[:, l][trq[:, l] > 0]
    edges.append(np.quantile(pos, np.linspace(0, 1, 8)[1:-1]))
code = np.zeros((N_TOTAL, 96), np.int32)
for l in range(96):
    code[:, l] = np.minimum(np.where(q[:, l] > 0, 1 + np.searchsorted(edges[l], q[:, l], "right"), 0), 7)
ubin = np.where(q > 0, 1 + (q - 1) // 8, 0).astype(np.int32)  # 17 unary bins
act = (q > 0).astype(np.int32)
pat = np.stack([(act[:, 8 * g_:8 * g_ + 8] << np.arange(8)).sum(1) for g_ in range(12)], 1)

tr, va, ho = S["tr"], S["va"], S["hold"]
u_tr, v_tr = r_all[tr] * J_all[tr], J_all[tr] ** 2
w2_tr = (J_all[tr] * r_all[tr]) ** 2
NTR = len(tr)
LAM_CELL = 50 * np.median(v_tr)          # ridge per cell, ~ 50 positions of prior weight at zero


def single_gain(cell, C):
    """In-sample GN gain, null-expected in-sample gain, cross-fitted exact holdout gain (all x1e4)."""
    ct = cell[tr]
    s1, s2, s3 = np.bincount(ct, u_tr, C), np.bincount(ct, v_tr, C), np.bincount(ct, w2_tr, C)
    delta = s1 / (s2 + LAM_CELL)
    ins = (s1 * s1 / (s2 + LAM_CELL)).sum() / NTR * 1e4
    null = (s3 / (s2 + LAM_CELL)).sum() / NTR * 1e4
    fh = fb[ho] + delta[cell[ho]]
    out = (base_hold - loss_vec(ho, fh)).mean() * 1e4
    return ins, null, out


res = {}
# unary curves, one lane at a time
un = np.array([single_gain(ubin[:, l], 17) for l in range(96)])
res["unary_single_lane"] = dict(insample=un[:, 0].round(4).tolist(), null=un[:, 1].round(4).tolist(),
                                holdout=un[:, 2].round(4).tolist())
say("unary single lanes: holdout gain x1e4 sum %.4f  max %.4f  (insample-null sum %.4f)" %
    (un[:, 2].sum(), un[:, 2].max(), (un[:, 0] - un[:, 1]).sum()))
# all 4,560 pairs
pairs, pg = [], []
for i in range(96):
    for j in range(i + 1, 96):
        pairs.append((i, j))
        pg.append(single_gain(code[:, i] * 8 + code[:, j], 64))
pg = np.array(pg)
exc = pg[:, 0] - pg[:, 1]
LOG["pairs"] = dict(n=len(pairs),
                    insample_quantiles=np.quantile(pg[:, 0], [.5, .9, .99, 1]).round(4).tolist(),
                    null_quantiles=np.quantile(pg[:, 1], [.5, .9, .99, 1]).round(4).tolist(),
                    excess_quantiles=np.quantile(exc, [.5, .9, .99, 1]).round(4).tolist(),
                    holdout_quantiles=np.quantile(pg[:, 2], [.01, .5, .9, .99, 1]).round(4).tolist(),
                    frac_holdout_positive=float((pg[:, 2] > 0).mean()))
order = np.argsort(-pg[:, 0])
LOG["pairs"]["top10_by_insample"] = [dict(pair=pairs[k], insample=round(pg[k, 0], 4), null=round(pg[k, 1], 4),
                                          holdout=round(pg[k, 2], 4)) for k in order[:10]]
say("pairs: in-sample q50/90/99/max", LOG["pairs"]["insample_quantiles"], " null", LOG["pairs"]["null_quantiles"])
say("pairs: holdout q01/50/90/99/max", LOG["pairs"]["holdout_quantiles"], " frac>0", LOG["pairs"]["frac_holdout_positive"])
# do in-sample excess and holdout agree pair by pair? (is there real structure?)
LOG["pairs"]["corr_excess_vs_holdout"] = float(np.corrcoef(exc, pg[:, 2])[0, 1])
# sign patterns
pp = np.array([single_gain(pat[:, g_], 256) for g_ in range(12)])
res["sign_pattern_single_group"] = dict(insample=pp[:, 0].round(4).tolist(), null=pp[:, 1].round(4).tolist(),
                                        holdout=pp[:, 2].round(4).tolist())
say("sign-pattern groups: holdout gains", pp[:, 2].round(4))
LOG["single"] = res


# ---------------------------------------------------------------- joint sparse ridge fits
def table_cols(tables, idx):
    cols, off = [], 0
    for cell, C in tables:
        cols.append(cell[idx] + off)
        off += C
    return np.stack(cols, 1), off


def design(tables, idx):
    cols, off = table_cols(tables, idx)
    n = len(idx)
    data = np.repeat(J_all[idx], cols.shape[1])
    return sp.csr_matrix((data, (np.repeat(np.arange(n), cols.shape[1]), cols.ravel())), shape=(n, off)), cols, off


hb = blk[ho]
ub, inv = np.unique(hb, return_inverse=True)
cnt = np.bincount(inv, minlength=len(ub))
boots = np.random.default_rng(7).integers(0, len(ub), (2000, len(ub)))


def boot_se(dl):
    sums = np.bincount(inv, dl, len(ub))
    return float((sums[boots].sum(1) / cnt[boots].sum(1)).std() * 1e4)


def joint(name, tables, lams=(1, 10, 100, 1000, 1e4, 1e5)):
    X, _, P = design(tables, tr)
    cva, _ = table_cols(tables, va)
    cho, _ = table_cols(tables, ho)
    best = None
    scale = np.median(v_tr)
    for lam in lams:
        d = lsqr(X, r_all[tr], damp=np.sqrt(lam * scale), atol=1e-8, btol=1e-8, iter_lim=400)[0]
        lv = loss_vec(va, fb[va] + d[cva].sum(1)).mean()
        if best is None or lv < best[0]:
            best = (lv, lam, d)
    _, lam, d = best
    dl = base_hold - loss_vec(ho, fb[ho] + d[cho].sum(1))
    out = dict(params=int(P), ridge=lam, holdout_gain_e4=round(float(dl.mean() * 1e4), 4), se_e4=round(boot_se(dl), 4),
               rms_change_cp=round(float(np.sqrt(np.mean(d[cho].sum(1) ** 2))), 3))
    say(f"joint {name:28s} params {P:6d} ridge {lam:g}  holdout gain {out['holdout_gain_e4']:+.4f} +- {out['se_e4']:.4f}"
        f"  rms change {out['rms_change_cp']:.2f} cp")
    return out


J_RES = {}
UN = [(ubin[:, l] , 17) for l in range(96)]
J_RES["unary_all_96"] = joint("unary curves, 96 lanes", UN)
for kj in (8, 24, 48, 96):
    sel = [pairs[k] for k in order[:kj]]
    J_RES[f"pairs_top{kj}"] = joint(f"top {kj} pairs (8x8)", [(code[:, i] * 8 + code[:, j], 64) for i, j in sel])
rsel = [pairs[k] for k in np.random.default_rng(3).choice(len(pairs), 24, replace=False)]
J_RES["pairs_random24"] = joint("24 random pairs (8x8)", [(code[:, i] * 8 + code[:, j], 64) for i, j in rsel])
J_RES["sign_patterns_12"] = joint("12 sign-pattern tables", [(pat[:, g_], 256) for g_ in range(12)])
sel = [pairs[k] for k in order[:24]]
J_RES["unary_plus_top24"] = joint("unary + top 24 pairs", UN + [(code[:, i] * 8 + code[:, j], 64) for i, j in sel])
LOG["joint"] = J_RES
LOG["elapsed_s"] = round(time.time() - T0, 1)
OUT.write_text(json.dumps(LOG, indent=1, default=float))
say("wrote", OUT)
