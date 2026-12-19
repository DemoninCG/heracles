"""Exposed M8 diagnostics: decision noise and association beyond departure rate."""
import json

import numpy as np

from allocate import moments
from meters import HERE, data, digest, load, prices


def contrast(x, y, error):
    """Mean game response weighted by standardized grade, in pp."""
    w = x/np.sqrt(x@x*len(x))
    m, h = w@y, 1.96*np.linalg.norm(w*error)
    return np.round([m, m-h, m+h], 6).tolist()


def partial(f, results):
    y = np.array(results["scope"]["pooled"])
    se = np.array(results["scope"]["se"])
    a = np.array(f["methods"]["cold.agree"]["gap"])
    c = np.column_stack([np.ones_like(a), a])
    residual = np.eye(len(a))-c@np.linalg.pinv(c)
    rows = {}
    for k in ("cold.4096", "cold.16384", "cold.equal16384", "cold.external", "cold.blend",
              "cold.equalexternal", "film.recent"):
        x = np.array(f["methods"][k]["gap"])
        z = residual@x
        np.testing.assert_allclose(c.T@z, 0, atol=1e-9)
        rows[k] = dict(grade_rate_r=float(np.corrcoef(a, x)[0, 1]),
                       residual_r=float(np.corrcoef(z, residual@y)[0, 1]),
                       residual_fraction=float(z@z/np.sum((x-x.mean())**2)),
                       partial=contrast(z, y, se))
    return rows


def simulate(sample, plan, response, rng):
    n, sf, pat, goal, _ = sample
    s, p, h, a, b = plan
    assert h == 0.
    # One assignment per family, applied simultaneously to all gaps.
    # Integrate over judge assignment, holding openings and games fixed.
    base = n.mean(1)*(.5+.25*(a+b))
    x, y = (sf-a*n)/(4*s), (pat-b*n)/(4*p)
    estimates = []
    for _ in range(64):
        u = rng.random((512, n.shape[1]))
        estimates.append(base+((u < s)@x.T+((u >= s) & (u < s+p))@y.T)/n.shape[1])
    estimates = np.vstack(estimates)
    exact = goal.mean(1)
    sd = estimates.std(0)
    np.testing.assert_array_less(abs(estimates.mean(0)-exact), 5*sd/np.sqrt(len(estimates)))
    signs = np.sign(estimates)
    same = signs == np.sign(exact)
    return dict(plan=plan, draws=len(estimates), extra_se=sd.tolist(),
                rms_se=float(np.sqrt(np.mean(sd**2))), same=same.mean(0).tolist(),
                fraction=float(same.mean()), all_same=float(same.all(1).mean()),
                pp=float(signs.mean(0)@response/len(response)))


def run():
    files = ("forecast.json.gz", "results.json", "allocate.json", "timing.md", "sensitivity.py")
    pins = {k: digest(HERE/k) for k in files}
    f = load(HERE/"forecast.json.gz")
    r = load(HERE/"results.json")
    a = load(HERE/"allocate.json")
    assert r["forecast"] == a["pins"]["forecast.json.gz"] == pins["forecast.json.gz"]
    assert all(digest(HERE/k) == v for k, v in (a["pins"] | f["pins"]).items())
    d = data()
    sample = moments(d, prices(d), f["names"], slice(None))
    np.testing.assert_allclose(sample[3].mean(1), f["methods"]["cold.blend"]["gap"], atol=1e-12)
    rng = np.random.default_rng(321953)
    audits = {}
    for key in ("fit", "coin"):
        target = a["batch"]["full_panel"][key]
        trials = simulate(sample, target["policy"], r["scope"]["pooled"], rng)
        np.testing.assert_allclose(trials["rms_se"], target["extra_se"], rtol=.02)
        audits[key] = trials
    return dict(pins=pins, names=f["names"], audits=audits, residuals=partial(f, r))


if __name__ == "__main__":
    stats = run()
    path = HERE/"sensitivity.json"
    if path.exists():
        assert load(path) == stats
    else:
        path.write_text(json.dumps(stats, allow_nan=False, indent=2)+"\n")
    for k, item in stats["audits"].items():
        print(k, item["fraction"], item["all_same"], item["pp"])
    for k, item in stats["residuals"].items():
        print(k, item["partial"])
