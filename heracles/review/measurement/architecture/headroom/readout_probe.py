"""Frozen-L0 readout capacity probe on X01 (evidence for round-table entry 10).

Question: holding X01's 48 input-layer neurons fixed, how much held-out
loss can different *readout* families remove? This sizes the prize for
entry 9's readout-level primitives (borrow gates, JOIN tables, codes)
against free per-lane curves, extra width, and an unaffordable dense MLP
used only as a ceiling.

Data: Stockfish/Patricia averaged labels in big_avg_part02.epd, which
neither FE/X01 nor BIG10 trained on. Loss: the trainer's sigmoid-space MSE
(K = ln10/400, White-POV cp, trainer material skip), reported x1e4.
Splits by contiguous 5,000-line blocks: train / validation (early stopping)
/ holdout (reported). Float fits; integer export is not modelled.
Single thread, no games, no engine builds.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import scipy.sparse as sp
from scipy.optimize import minimize

sys.path.insert(0, "/home/corban/heracles/heracles/trials")
from integer import arrays, decode, lut  # noqa: E402

NET = "/home/corban/heracles-exact/heracles/build/exact/X01/heracles/engine/nnue_data.h"
FEAT = "/home/corban/heracles-exact/heracles/build/exact/X01/features"
DATA = "/home/corban/heracles-tune-data/sf/big_avg_part02.epd"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("probe_result.json")
N_TOTAL = int(os.environ.get("PROBE_N", 240_000))
BLOCK = int(os.environ.get("PROBE_BLOCK", 5_000))
K = np.log(10) / 400
SCALE = 1e4                                   # objective in x1e4 units
OPTS = dict(ftol=1e-13, gtol=1e-9, maxcor=20)
MAT_TRAIN = np.array([60, 215, 225, 330, 625, 0])
PHASE_WT = np.array([0, 1, 1, 2, 4, 0])
BKT = np.array([0, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5, 5, 6, 6, 6, 6, 7, 7, 7, 7, 7])
T0 = time.time()
LOG = dict(data=DATA, net=NET, n_total=N_TOTAL, block=BLOCK)


def say(*a):
    print(f"[{time.time()-T0:7.1f}s]", *a, flush=True)


# ---------------------------------------------------------------- net
net = arrays(Path(NET).read_text())
W0 = decode(net).astype(np.int32)                 # (768, 48), J lane order
W0x = np.vstack([W0, np.zeros((1, 48), np.int32)])
B0 = net["NNUE_B0"].astype(np.int32)
TLUT = lut(net).astype(np.int64)                  # (8, 96, 128), 1/16 engine cp
B1 = net["NNUE_B1"].astype(np.int64)
W1 = net["NNUE_W1"].reshape(8, 96).astype(np.float64)

# ---------------------------------------------------------------- data
PIECES = "PNBRQKpnbrqk"
pcs = np.full((N_TOTAL, 32), -1, np.int16)
sqs = np.zeros((N_TOTAL, 32), np.int16)
stm = np.zeros(N_TOTAL, np.int8)
label = np.zeros(N_TOTAL)
fens = []
with open(DATA) as fh:
    for i, line in enumerate(fh):
        if i >= N_TOTAL:
            break
        fen, lab, _ = line.split("|")
        board, side = fen.split()[:2]
        if i < 3000:
            fens.append(line)
        sq, k = 56, 0
        for ch in board:
            if ch == "/":
                sq -= 16
            elif ch <= "9":
                sq += ord(ch) - 48
            else:
                pcs[i, k] = PIECES.index(ch)
                sqs[i, k] = sq
                k += 1
                sq += 1
        stm[i] = side == "b"
        label[i] = int(lab)
say("parsed", N_TOTAL)

valid = pcs >= 0
pt = np.where(valid, pcs % 6, 5)
col = np.where(valid, pcs // 6, 0)
phase = np.minimum(24, (PHASE_WT[pt] * valid).sum(1))
bucket = BKT[phase]
mat_w = (np.where(col == 0, 1, -1) * MAT_TRAIN[pt] * valid).sum(1).astype(float)
sgn = np.where(stm == 0, 1.0, -1.0)
y = 1 / (1 + np.exp(-K * label))


def king_sq(c):
    return (sqs * (valid & (pcs == 5 + 6 * c))).sum(1)


mask_w = np.where(king_sq(0) & 4, 7, 0)
mask_b = 56 ^ np.where(king_sq(1) & 4, 7, 0)
c_us = stm.astype(np.int64)
F = {}
for name, c in (("us", c_us), ("them", 1 - c_us)):
    m = np.where(c == 0, mask_w, mask_b)
    f = ((pcs + 6 * c[:, None]) % 12) * 64 + (sqs ^ m[:, None])
    F[name] = np.where(valid, f, 768).astype(np.int32)
raw = np.zeros((N_TOTAL, 96), np.int32)
for v, name in enumerate(("us", "them")):
    for lo in range(0, N_TOTAL, 20_000):
        raw[lo:lo + 20_000, 48 * v:48 * v + 48] = W0x[F[name][lo:lo + 20_000]].sum(1) + B0
q = np.clip(raw, 0, 127)

ROW = np.dtype([("q", "u1", (96,)), ("bucket", "u1"), ("side", "u1"), ("mat", "<i2"),
                ("raw", "<i2"), ("eval", "<i2"), ("label", "<i2"), ("result", "<i2")])
rows = np.frombuffer(subprocess.check_output([FEAT], input="".join(fens).encode()), ROW)
n_chk = len(fens)
assert len(rows) == n_chk
assert np.array_equal(rows["q"], q[:n_chk]) and np.array_equal(rows["bucket"], bucket[:n_chk])
base = TLUT[bucket[:n_chk, None], np.arange(96), q[:n_chk]].sum(1) + B1[bucket[:n_chk]]
assert np.array_equal((base >> 4) + rows["mat"], rows["raw"])
LOG["x01_extractor_check"] = f"q, bucket and integer score matched X01 features on {n_chk} positions"
say(LOG["x01_extractor_check"])
del fens

# ---------------------------------------------------------------- splits
blk = np.arange(N_TOTAL) // BLOCK
split = np.where(blk % 3 == 2, "hold", np.where(blk % 9 == 0, "va", "tr"))


def subset(sel):
    idx = np.nonzero(sel)[0]
    idx = idx[np.argsort(bucket[idx], kind="stable")]
    b = bucket[idx]
    sl = [(int(np.searchsorted(b, k)), int(np.searchsorted(b, k, "right"))) for k in range(8)]
    return dict(idx=idx, sl=sl, y=y[idx], s=sgn[idx], m=mat_w[idx], b=b, q=q[idx], raw=raw[idx],
                A=((q[idx] / 128.0) ** 2).astype(np.float32), blk=blk[idx])


D = {k: subset(split == k) for k in ("tr", "va", "hold")}
LOG["sizes"] = {k: int(len(d["y"])) for k, d in D.items()}
say("sizes", LOG["sizes"], "train bucket counts", [b - a for a, b in D["tr"]["sl"]])


def sig(x):
    return 1 / (1 + np.exp(-x))


def sqerr(d, f):
    e = sig(K * (d["s"] * f + d["m"])) - d["y"]
    return e * e


def lossgrad(d, f):
    p = sig(K * (d["s"] * f + d["m"]))
    e = p - d["y"]
    return SCALE * np.mean(e * e), SCALE * 2 * e * p * (1 - p) * K * d["s"] / len(e)


def lbfgs(obj, x0, maxiter, val):
    """L-BFGS with early stopping on the validation split (checked every iteration)."""
    best = [val(x0), x0.copy(), 0]
    it = [0]

    def cb(xk):
        it[0] += 1
        v = val(xk)
        if v < best[0]:
            best[:] = [v, xk.copy(), it[0]]
    r = minimize(obj, x0, jac=True, method="L-BFGS-B", callback=cb,
                 options=dict(maxiter=maxiter, **OPTS))
    v = val(r.x)
    if v < best[0]:
        best[:] = [v, r.x.copy(), r.nit]
    return best[1], dict(val=float(best[0]), best_iter=int(best[2]), iters=int(r.nit), train=float(r.fun))


RES, PERPOS = {}, {}


def record(name, f_hold, params, info=None, note=""):
    se = sqerr(D["hold"], f_hold)
    PERPOS[name] = se
    RES[name] = dict(hold_mse_e4=float(se.mean() * 1e4), params=int(params), note=note, fit=info)
    extra = f"(val {info['val']:.4f} @it {info['best_iter']}/{info['iters']})" if info else ""
    say(f"{name:34s} hold {se.mean()*1e4:.4f}  params {params:6d} {extra} {note}")


# ---------------------------------------------------------------- M0, M1
def f_x01(d):
    return (TLUT[d["b"][:, None], np.arange(96), d["q"]].sum(1) + B1[d["b"]]) / 16.0 / 1.57


record("M0_x01_as_shipped", f_x01(D["hold"]), 0)


def lin_f(theta, d, A=None):
    A = d["A"] if A is None else A
    W = theta.reshape(8, 97)
    f = np.empty(len(d["y"]))
    for k, (a, b) in enumerate(d["sl"]):
        f[a:b] = A[a:b] @ W[k, :96] + W[k, 96]
    return f


def lin_grad(g, d, A=None):
    A = d["A"] if A is None else A
    G = np.zeros((8, 97))
    for k, (a, b) in enumerate(d["sl"]):
        G[k, :96] = A[a:b].T @ g[a:b]
        G[k, 96] = g[a:b].sum()
    return G.ravel()


TH_X01 = np.concatenate([W1 / 25.12, (B1 / 25.12)[:, None]], 1).ravel()


def fit_lin(A=None, theta0=TH_X01, maxiter=300, drop=None):
    A = A or {}
    mask = np.ones((8, 97))
    if drop is not None:
        mask[:, drop] = 0
    mask = mask.ravel()

    def obj(t):
        L, g = lossgrad(D["tr"], lin_f(t * mask, D["tr"], A.get("tr")))
        return L, lin_grad(g, D["tr"], A.get("tr")) * mask

    def val(t):
        return sqerr(D["va"], lin_f(t * mask, D["va"], A.get("va"))).mean() * 1e4
    th, info = lbfgs(obj, theta0 * mask, maxiter, val)
    return th * mask, info


th1, info = fit_lin()
record("M1_refit_screlu_readout", lin_f(th1, D["hold"]), 776, info)

# yardstick: remove 8 random neurons (both views) from the frozen layer, refit readout
rng = np.random.default_rng(20261220)
n8 = rng.choice(48, 8, replace=False)
th, info = fit_lin(theta0=th1, drop=np.concatenate([n8, n8 + 48]), maxiter=200)
record("Y_drop_8_random_neurons", lin_f(th, D["hold"]), 776 - 128, info, f"neurons {sorted(n8.tolist())}")

# ---------------------------------------------------------------- M2: free unary curves
NB = 17                                           # bin 0 = inactive (pinned 0), 16 bins of width 8
for d in D.values():
    binq = np.where(d["q"] > 0, 1 + (d["q"] - 1) // 8, 0)
    d["cidx"] = (np.arange(96)[None, :] * NB + binq).astype(np.int32)
cpin = np.zeros(96 * NB, bool)
cpin[::NB] = True


def curve_f(t, d):
    c = t[776:].copy()
    c[cpin] = 0
    return lin_f(t[:776], d) + c[d["cidx"]].sum(1)


def fit_curve(maxiter=300, lam=1e-7):
    def obj(t):
        c = t[776:].copy()
        c[cpin] = 0
        L, g = lossgrad(D["tr"], curve_f(t, D["tr"]))
        gc = np.bincount(D["tr"]["cidx"].ravel(), weights=np.repeat(g, 96), minlength=96 * NB)
        gc[cpin] = 0
        return L + lam * (c @ c), np.concatenate([lin_grad(g, D["tr"]), gc + 2 * lam * c])

    def val(t):
        return sqerr(D["va"], curve_f(t, D["va"])).mean() * 1e4
    return lbfgs(obj, np.concatenate([th1, np.zeros(96 * NB)]), maxiter, val)


th2, info = fit_curve()
F2 = {k: curve_f(th2, d) for k, d in D.items()}
record("M2_plus_unary_curves", F2["hold"], 776 + 96 * 16, info, "per-lane LUT shape, shared by buckets")

# ---------------------------------------------------------------- M3: borrow gates (entry 9 sec 9.3)
LOW, HIGH = np.arange(0, 96, 2), np.arange(1, 96, 2)


def gated_A(d, m24):
    m = np.concatenate([m24, m24]).astype(np.int32)          # one bit per pair, both views
    qq = d["q"].copy()
    qq[:, HIGH] = np.clip(d["raw"][:, HIGH] - m[None, :] * (d["raw"][:, LOW] < 0), 0, 127)
    return ((qq / 128.0) ** 2).astype(np.float32)


on = np.ones(24, int)
A_on = {k: gated_A(d, on) for k, d in D.items()}
LOG["gate_all_on_changed_high_codes_frac"] = float((A_on["hold"] != D["hold"]["A"]).mean() * 2)
th, info = fit_lin(A=A_on, theta0=th1, maxiter=200)
record("M3_gates_all_on", lin_f(th, D["hold"], A_on["hold"]), 776, info)
# choose gates by the linearised effect at M1 on the train split, then refit
_, g = lossgrad(D["tr"], lin_f(th1, D["tr"]))
Wm = th1.reshape(8, 97)[:, :96]
dA = A_on["tr"] - D["tr"]["A"]
eff = np.zeros(96)
for k, (a, b) in enumerate(D["tr"]["sl"]):
    eff += (g[a:b, None] * dA[a:b]).sum(0) * Wm[k]
eff24 = eff[HIGH][:24] + eff[HIGH][24:]
pick = (eff24 < 0).astype(int)
A_pk = {k: gated_A(d, pick) for k, d in D.items()}
th, info = fit_lin(A=A_pk, theta0=th1, maxiter=200)
record("M3_gates_selected", lin_f(th, D["hold"], A_pk["hold"]), 776, info, f"{int(pick.sum())}/24 on")
LOG["gate_pick"] = pick.tolist()


# ---------------------------------------------------------------- additive tables on frozen M2
def fit_table(idx, ntab, lam=1e-7, maxiter=200):
    G = idx["tr"].shape[1]

    def obj(t):
        L, g = lossgrad(D["tr"], F2["tr"] + t[idx["tr"]].sum(1))
        gt = np.bincount(idx["tr"].ravel(), weights=np.repeat(g, G), minlength=ntab)
        return L + lam * (t @ t), gt + 2 * lam * t

    def val(t):
        return sqerr(D["va"], F2["va"] + t[idx["va"]].sum(1)).mean() * 1e4
    return lbfgs(obj, np.zeros(ntab), maxiter, val)


# lane codes: 0 = inactive, 1..7 = septiles of the lane's positive values on train
edges = []
for l in range(96):
    pos = D["tr"]["q"][:, l]
    pos = pos[pos > 0]
    edges.append(np.quantile(pos, np.linspace(0, 1, 8)[1:-1]) if len(pos) > 50 else np.arange(1, 7) * 18)
for d in D.values():
    c = np.zeros(d["q"].shape, np.int32)
    for l in range(96):
        ql = d["q"][:, l]
        c[:, l] = np.where(ql > 0, 1 + np.searchsorted(edges[l], ql, "right"), 0)
    d["code"] = np.minimum(c, 7)

# Gauss-Newton score of all 4,560 lane pairs (8x8 table) on the M2 residual, train split
d = D["tr"]
p = sig(K * (d["s"] * F2["tr"] + d["m"]))
J = p * (1 - p) * K * d["s"]
u, v = (d["y"] - p) * J, J * J
lamGN = 1e-3 * v.sum() / 64
pairs, gains = [], []
for i in range(96):
    for j in range(i + 1, 96):
        cell = d["code"][:, i] * 8 + d["code"][:, j]
        s1, s2 = np.bincount(cell, u, 64), np.bincount(cell, v, 64)
        pairs.append((i, j))
        gains.append((s1 * s1 / (s2 + lamGN)).sum() / len(u) * 1e4)
gains = np.array(gains)
order = np.argsort(-gains)
kind = lambda i, j: "same-view" if (i < 48) == (j < 48) else "cross-view"
LOG["pair_gn_gain_e4_quantiles"] = np.quantile(gains, [0.5, 0.9, 0.99, 1.0]).round(4).tolist()
LOG["top_pairs"] = [dict(pair=list(pairs[k]), kind=kind(*pairs[k]), gn_e4=round(float(gains[k]), 4))
                    for k in order[:16]]
LOG["borrow_pair_gn_e4"] = [round(float(gains[pairs.index((2 * t, 2 * t + 1))]), 4) for t in range(24)]
say("pair GN gains x1e4: median/p90/p99/max", LOG["pair_gn_gain_e4_quantiles"])


def join_idx(sel):
    return {nm: np.stack([dd["code"][:, i] * 8 + dd["code"][:, j] + 64 * t
                          for t, (i, j) in enumerate(sel)], 1) for nm, dd in D.items()}


for kj in (8, 24):
    idx = join_idx([pairs[k] for k in order[:kj]])
    tab, info = fit_table(idx, 64 * kj)
    record(f"M4_curves_plus_{kj}_JOIN8x8", F2["hold"] + tab[idx["hold"]].sum(1), 64 * kj, info, "top pairs by GN")
idx = join_idx([pairs[k] for k in rng.choice(len(pairs), 24, replace=False)])
tab, info = fit_table(idx, 64 * 24)
record("M4r_curves_plus_24_random_JOIN", F2["hold"] + tab[idx["hold"]].sum(1), 64 * 24, info, "random pairs")

# activation-sign patterns: 12 groups of 8 adjacent lanes (J order) -> 256-entry tables
for d in D.values():
    act = (d["q"] > 0).astype(np.int32)
    d["pat"] = np.stack([(act[:, 8 * g:8 * g + 8] << np.arange(8)).sum(1) + 256 * g for g in range(12)], 1)
tab, info = fit_table({k: d["pat"] for k, d in D.items()}, 256 * 12)
record("M6_curves_plus_12_sign_patterns", F2["hold"] + tab[D["hold"]["pat"]].sum(1), 256 * 12, info)


# ---------------------------------------------------------------- M5: dense MLP ceiling (unaffordable)
def fit_mlp(H, seed=1, maxiter=250):
    r_ = np.random.default_rng(seed)
    t0 = np.concatenate([(r_.normal(0, 4 / np.sqrt(96), (96, H))).ravel(), np.zeros(H), np.zeros(8 * H)])

    def unpack(t):
        return t[:96 * H].reshape(96, H), t[96 * H:97 * H], t[97 * H:].reshape(8, H)

    def fwd(t, d):
        U, c, V = unpack(t)
        Z = d["A"].astype(float) @ U + c
        Hh = np.maximum(Z, 0)
        return (Hh * V[d["b"]]).sum(1), Z, Hh

    def obj(t):
        U, c, V = unpack(t)
        d = D["tr"]
        f, Z, Hh = fwd(t, d)
        L, g = lossgrad(d, F2["tr"] + f)
        gV = np.zeros((8, H))
        for k, (a, b) in enumerate(d["sl"]):
            gV[k] = g[a:b] @ Hh[a:b]
        gZ = g[:, None] * V[d["b"]] * (Z > 0)
        return L, np.concatenate([(d["A"].T.astype(float) @ gZ).ravel(), gZ.sum(0), gV.ravel()])

    def val(t):
        return sqerr(D["va"], F2["va"] + fwd(t, D["va"])[0]).mean() * 1e4
    t, info = lbfgs(obj, t0, maxiter, val)
    return F2["hold"] + fwd(t, D["hold"])[0], info


for H in (8, 32):
    fh, info = fit_mlp(H)
    record(f"M5_curves_plus_MLP{H}_ceiling", fh, 105 * H, info, "dense, unaffordable on 68000")


# ---------------------------------------------------------------- M7: width control, new L0 neurons
def sparse_view(d, name):
    f = F[name][d["idx"]]
    n = len(d["idx"])
    X = sp.csr_matrix((np.ones(n * 32), (np.repeat(np.arange(n), 32), f.ravel())), shape=(n, 769))
    return X[:, :768].tocsr()


for d in D.values():
    d["Xu"], d["Xt"] = sparse_view(d, "us"), sparse_view(d, "them")


def fit_width(k, seed=1, maxiter=300):
    r_ = np.random.default_rng(seed)
    t0 = np.concatenate([r_.normal(0, 0.1, 768 * k), np.full(k, 0.2), np.zeros(16 * k)])

    def unpack(t):
        return t[:768 * k].reshape(768, k), t[768 * k:769 * k], t[769 * k:].reshape(8, 2 * k)

    def fwd(t, d):
        Wn, bn, V = unpack(t)
        Zu, Zt = d["Xu"] @ Wn + bn, d["Xt"] @ Wn + bn
        Au, At = np.clip(Zu, 0, 1) ** 2, np.clip(Zt, 0, 1) ** 2
        Vb = V[d["b"]]
        return (Au * Vb[:, :k]).sum(1) + (At * Vb[:, k:]).sum(1), Zu, Zt, Au, At, Vb

    def obj(t):
        d = D["tr"]
        f, Zu, Zt, Au, At, Vb = fwd(t, d)
        L, g = lossgrad(d, F2["tr"] + f)
        gV = np.zeros((8, 2 * k))
        for kk, (a, b) in enumerate(d["sl"]):
            gV[kk, :k], gV[kk, k:] = g[a:b] @ Au[a:b], g[a:b] @ At[a:b]
        dZu = g[:, None] * Vb[:, :k] * 2 * np.clip(Zu, 0, 1) * ((Zu > 0) & (Zu < 1))
        dZt = g[:, None] * Vb[:, k:] * 2 * np.clip(Zt, 0, 1) * ((Zt > 0) & (Zt < 1))
        gW = d["Xu"].T @ dZu + d["Xt"].T @ dZt
        return L, np.concatenate([np.asarray(gW).ravel(), dZu.sum(0) + dZt.sum(0), gV.ravel()])

    def val(t):
        return sqerr(D["va"], F2["va"] + fwd(t, D["va"])[0]).mean() * 1e4
    t, info = lbfgs(obj, t0, maxiter, val)
    return F2["hold"] + fwd(t, D["hold"])[0], info


for k in (4, 8):
    fh, info = fit_width(k)
    record(f"M7_curves_plus_{k}_new_L0_neurons", fh, 785 * k, info, "ordinary width on frozen base")

# ---------------------------------------------------------------- paired differences (block bootstrap)
hb = D["hold"]["blk"]
ub, inv = np.unique(hb, return_inverse=True)
cnt = np.bincount(inv, minlength=len(ub))
rb = np.random.default_rng(7)
boots = rb.integers(0, len(ub), (2000, len(ub)))


def paired(a, b):
    dl = PERPOS[a] - PERPOS[b]
    sums = np.bincount(inv, dl, len(ub))
    bs = sums[boots].sum(1) / cnt[boots].sum(1)
    return round(float(dl.mean() * 1e4), 4), round(float(bs.std() * 1e4), 4)


for name in RES:
    for ref in ("M1_refit_screlu_readout", "M2_plus_unary_curves"):
        if name != ref:
            RES[name]["delta_vs_" + ref[:2]] = paired(name, ref)
LOG["results"] = RES
LOG["elapsed_s"] = round(time.time() - T0, 1)
OUT.write_text(json.dumps(LOG, indent=1))
say("wrote", OUT)
for name, r in RES.items():
    print(f"{name:34s} {r['hold_mse_e4']:8.4f}  dM1 {r.get('delta_vs_M1')}  dM2 {r.get('delta_vs_M2')}")
