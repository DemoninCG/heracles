"""Score Q1 and C2 by opening, from warm.py's sufficient statistics."""
import gzip
import json
import sys
from pathlib import Path

import numpy as np
from scipy.stats import t


def interval(x):
    x = np.asarray(x)
    w = t.ppf(.975, len(x)-1)*x.std(ddof=1)/np.sqrt(len(x))
    return [round(float(y), 4) for y in (x.mean(), x.mean()-w, x.mean()+w)]


def qsummary(a):
    value = a.sum(axis=0)
    assert np.all(a[:, 2] == a[:, 3:7].sum(axis=1))
    out = dict(stand_pat=int(value[0]), misses=int(value[1]), eligible=int(value[2]),
               absolute_rounding_error=value[3:7].tolist())
    cells = a[:, 7:].reshape(len(a), 3, 2, 3)
    for j, kind in enumerate(("parent", "table", "whole")):
        out[kind] = {}
        for k, margin in enumerate((64, 32)):
            c = cells[:, j, k]
            n, wrong, severe = map(int, c.sum(axis=0))
            assert n > 0 and n >= wrong >= severe
            out[kind][margin] = dict(skips=n, wrong=wrong, short_by_100=severe,
                                     openings_with_error=int((c[:, 1] > 0).sum()),
                                     wrong_pct=round(100*wrong/n, 4),
                                     skips_per_opening=interval(c[:, 0]))
    return out


def regression(stats):
    # Each row is an opening's SSE and the upper triangle of [X,y]'[X,y].
    m = np.zeros((len(stats), 6, 6))
    i, j = np.triu_indices(6)
    m[:, i, j] = m[:, j, i] = stats[:, 1:]
    fit, check = m[:32].sum(axis=0), m[32:]
    n = check[:, 0, 0]
    errors = {"fixed": stats[32:, 0]/n}
    coefficients = {}
    for name, cols in (("refit", [0, 1, 2]), ("add", [0, 1, 2, 3, 4]), ("replace", [0, 1, 3, 4])):
        v = np.zeros(6)
        v[cols] = np.linalg.solve(fit[np.ix_(cols, cols)], fit[cols, 5])
        v[5] = -1
        # Show slopes per cp, not per raw sixteenth of a cp.
        coefficients[name] = (v[:5]*[1, 16, 16, 16, 16]).round(4).tolist()
        errors[name] = np.einsum("i,nij,j->n", v, check, v)/n
    return dict(fit=int(fit[0, 0]), check=int(n.sum()), coefficients=coefficients,
                mse={k: round(float(v.mean()), 4) for k, v in errors.items()},
                mse_minus_refit={k: interval(v-errors["refit"]) for k, v in errors.items() if k != "refit"})


def summary(rows, turns):
    def totals(key):
        return np.array([np.sum([row for side in rec["players"] for row in side[key][turns]], axis=0)
                         for rec in rows], dtype=np.int64)
    q, c = totals("q"), totals("c")
    reuse = c[:, :8].reshape(len(rows), 2, 4)
    tables = c[:, 8:].reshape(len(rows), 3, 22)
    assert np.all(reuse.sum(axis=2) == tables[:, 0, 1:2])
    return dict(q=qsummary(q), last_writer=reuse.sum(axis=0).tolist(),
                correction={name: regression(tables[:, j, :])
                            for j, name in enumerate(("all", "exact", "different"))})


def analyze(path):
    rows = json.loads(gzip.decompress(path.read_bytes()))
    assert [r["line"] for r in rows] == list(range(18000, 18064))
    for r in rows:
        assert len(r["players"]) == 2
        for j, side in enumerate(r["players"]):
            assert r["moves"][j::2] == [s.split()[-4] for s in side["base"]]
            assert {len(x) for x in side.values()} == {6}
    return dict(searches=sum(len(r["moves"]) for r in rows),
                cold=summary(rows, slice(1)), warm=summary(rows, slice(1, None)))


if __name__ == "__main__":
    print(json.dumps(analyze(Path(sys.argv[1])), indent=2))
