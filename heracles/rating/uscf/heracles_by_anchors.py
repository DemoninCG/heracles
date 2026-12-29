"""Heracles 3.3 from its 361 games against the vintage anchors, with the re-derived anchor ratings (era FIDE) in place of the old priors.
Uses the project's own fit unchanged (fit_ratings, fit_variant); only the priors differ. The four low-end machines have no usable conversion below
FIDE 1900: their priors are the extrapolated ones of rr_run.FIT_PRIORS, and a run without them is printed."""
import glob, json, sys, os
import numpy as np
sys.path.insert(0, "/home/corban/chessmaster/eval/scripts/anchor_rr_chess"); sys.dont_write_bytecode = True
import fit_ratings as F, fit_variant as V, rr_run
ROOT = "/home/corban/chessmaster/eval/runs/anchor_rr_chess"; V33 = "/home/corban/heracles/heracles/match/rr_runs_v33"
A = json.load(open("anchors.json")); OLD = dict(rr_run.PRIORS); LOW = ("savant", "arb:sargon25-L4", "const", "const36")


def run(lab, pri, drop=(), var="heracles-mac-40in2"):
    ex = set(rr_run.RETIRED) | set(rr_run.VARIANT_PRIORS) | set(drop) | {var}
    g, _ = F.load_games(ROOT, exclude=ex); an = sorted({x for q in g for x in q[:2]}, key=lambda a: (pri[a][0], a)); n = len(an)
    pm, ps = (np.array([pri[a][k] for a in an], float) for k in (0, 1)); w, b, o = F.encode(g, an)
    th, f, kw = F.fit(n, w, b, o, pm, ps, "posterior"); S = np.linalg.inv(F.hessian(th, n, w, b, o, kw)); S = (S + S.T) / 2
    vg, c = V.variant_games(V33, var, an); D = np.random.default_rng(7).multivariate_normal(th, S, size=3000); p = V.variant_posterior_draws(D, n, vg, (None, None))["flat_prior"]
    print(f"{lab:46s} pool games {len(g)}, kappa {np.exp(th[n + 2]):.2f}, 3.3: {p['median']:.0f} +- {p['sd']:.0f} ({len(vg)} games) | top anchors " + " ".join(f"{a} {pri[a][0]:.0f}->{th[i]:.0f}" for i, a in enumerate(an) if a in ("montreux", "port32t", "risc2500", "alm32")))
    pa = V.per_anchor(th, n, an, vg, p["median"]); return p, pa


new = dict(OLD); new.update({a: (v["fide_era"], v["se"]) for a, v in A.items()}); new.update({a: rr_run.FIT_PRIORS[a] for a in LOW})
run("old priors", OLD); p, pa = run("new conversions", new); run("new, without the four low-end machines", new, LOW)
wide = {a: (m, (s * s + 35 ** 2) ** .5) for a, (m, s) in new.items()}; run("new, anchor errors widened by 35", wide)
print("by opponent:", " ".join(f"{a} {r['n'] if 'n' in r else r.get('games')}: z {r['z']:+.1f}" for a, r in pa.items()))
