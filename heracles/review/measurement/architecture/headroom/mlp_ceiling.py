"""Is there readout interaction structure on frozen X01 lanes beyond unary curves
and pairwise tables? Fit a weight-decayed dense MLP (unaffordable on the 68000;
a ceiling only) on top of crossfit.py's best affordable predictor
(label-calibrated X01 + per-lane curves + top-24 pair tables, joint ridge),
ridge/decay chosen on validation, exact loss on holdout. Single thread."""
import json
import sys
import time

import numpy as np
from scipy.optimize import minimize

# reuse crossfit.py's data preparation and helpers without running its analysis
SRC = open("crossfit.py").read().split("# ---------------------------------------------------------------- candidate tables")[0]
SRC = SRC.replace('LOG["calibration"] = CAL', 'LOG["calibration"] = CAL\nprint("prep done", flush=True)')
exec(compile(SRC, "crossfit_prep", "exec"))                      # defines data, fb, J_all, r_all, S, ...
crossfit_rest = open("crossfit.py").read().split("# ---------------------------------------------------------------- candidate tables")[1]
setup = crossfit_rest.split("res = {}")[0]                         # codes, unary bins, single_gain()
exec(compile(setup, "crossfit_setup", "exec"))
joint_defs = crossfit_rest.split("# ---------------------------------------------------------------- joint sparse ridge fits")[1].split("J_RES = {}")[0]
exec(compile(joint_defs, "crossfit_joint", "exec"))

# pick the same top-24 pairs (in-sample GN gain on the calibrated base)
pairs, ins = [], []
for i in range(96):
    for j in range(i + 1, 96):
        pairs.append((i, j))
        ins.append(single_gain(code[:, i] * 8 + code[:, j], 64)[0])
order = np.argsort(-np.array(ins))
sel = [pairs[k] for k in order[:24]]
tables = [(ubin[:, l], 17) for l in range(96)] + [(code[:, i] * 8 + code[:, j], 64) for i, j in sel]
X, _, P = design(tables, tr)
d = lsqr(X, r_all[tr], damp=np.sqrt(1e4 * np.median(v_tr)), atol=1e-8, btol=1e-8, iter_lim=400)[0]
cols_all, _ = table_cols(tables, np.arange(N_TOTAL))
fu = fb + d[cols_all].sum(1)                                        # best affordable predictor
base_h = loss_vec(ho, fu[ho])
say("unary+top24 predictor: holdout gain over calibrated base %+.4f" %
    ((loss_vec(ho, fb[ho]) - base_h).mean() * 1e4))

A = ((q / 128.0) ** 2).astype(np.float32)


def fit_mlp(H, lam, seed=1, iters=200):
    rng_ = np.random.default_rng(seed)
    t0 = np.concatenate([rng_.normal(0, 0.2, 96 * H), np.zeros(H), np.zeros(8 * H)])
    At, bt = A[tr], bucket[tr]

    def unpack(t):
        return t[:96 * H].reshape(96, H), t[96 * H:97 * H], t[97 * H:].reshape(8, H)

    def fwd(t, idx):
        U, c, V = unpack(t)
        Z = A[idx] @ U.astype(np.float32) + c.astype(np.float32)
        Hh = np.maximum(Z, 0)
        return (Hh * V[bucket[idx]]).sum(1), Z, Hh

    def obj(t):
        U, c, V = unpack(t)
        f, Z, Hh = fwd(t, tr)
        p = sig(K * (sgn[tr] * (fu[tr] + f) + mat_w[tr]))
        e = p - y[tr]
        g = (2e4 * e * p * (1 - p) * K * sgn[tr] / len(tr)).astype(np.float32)
        gV = np.zeros((8, H))
        for k in range(8):
            m = bt == k
            gV[k] = g[m] @ Hh[m]
        gZ = g[:, None] * V[bt].astype(np.float32) * (Z > 0)
        gU = At.T @ gZ
        L = 1e4 * np.mean(e * e) + lam * (U * U).sum() + 0.01 * lam * (V * V).sum()
        return L, np.concatenate([(gU + 2 * lam * U).ravel(), gZ.sum(0), (gV + 0.02 * lam * V).ravel()])
    r = minimize(obj, t0, jac=True, method="L-BFGS-B", options=dict(maxiter=iters, ftol=1e-13, gtol=1e-9))
    lv = loss_vec(va, fu[va] + fwd(r.x, va)[0]).mean() * 1e4
    lh = loss_vec(ho, fu[ho] + fwd(r.x, ho)[0])
    return lv, lh, r.nit


OUTR = {}
best = None
for lam in (1e-4, 1e-3, 1e-2, 1e-1):
    lv, lh, nit = fit_mlp(32, lam)
    gain = (base_h - lh).mean() * 1e4
    OUTR[f"mlp32_decay_{lam:g}"] = dict(val=round(float(lv), 4), holdout_gain_over_unary_pairs_e4=round(float(gain), 4),
                                        se_e4=round(boot_se(base_h - lh), 4), iters=int(nit))
    say(f"MLP32 decay {lam:g}: val {lv:.4f}  holdout gain over unary+top24 {gain:+.4f} +- {boot_se(base_h - lh):.4f} (iters {nit})")
    if best is None or lv < best[0]:
        best = (lv, lam, gain)
OUTR["chosen_by_validation"] = dict(decay=best[1], holdout_gain_over_unary_pairs_e4=round(float(best[2]), 4))
json.dump(OUTR, open(sys.argv[1] if len(sys.argv) > 1 else "mlp_ceiling.json", "w"), indent=1)
say("done")
