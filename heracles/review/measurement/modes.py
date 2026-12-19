"""M2: estimate repeatability of four label-driven directions, no search."""
from pathlib import Path
import json
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
TRIALS = HERE.parents[1]/"trials"
sys.path.insert(0, str(TRIALS))
from build import OUT, digest
from integer import arrays, lut


def residual(y, controls):
    return y - controls @ np.linalg.lstsq(controls, y, rcond=None)[0]


def targets(sf, pat, raw, controls, contested):
    # trials/fit.py mapping, using only this fit's labels.
    xs, counts = np.unique(abs(sf), return_counts=True)
    ys = np.interp(counts.cumsum()-(counts+1)/2, np.arange(len(sf)), np.sort(abs(pat)))
    assert xs[0] == 0
    ys[0] = 0
    mapped = np.sign(sf)*np.interp(abs(sf), xs, ys)
    p = .5/(1+10**(-pat/400)) + .5/(1+10**(-mapped/400))
    consensus = (628*np.log10(p/(1-p))-raw).clip(-128, 128)
    cleaned = residual(consensus, controls)
    contrast = residual((1.57*(mapped-pat)).clip(-128, 128), controls)
    return np.column_stack((consensus, cleaned, contrast, cleaned*(2*contested-1)))


def rms(x):
    return np.sqrt(np.mean(x**2, axis=0))


def cos(a, b):
    return np.mean(a*b, axis=0)/(rms(a)*rms(b))


def run():
    net = OUT/"Bcheck/heracles/engine/nnue_data.h"
    pins = {f.name: digest(f) for f in (net, OUT/"sample.json", OUT/"visits.npy", OUT/"labels.jsonl",
                                       HERE/"modes.md", Path(__file__), TRIALS/"integer.py")}
    assert pins[net.name] == json.loads((TRIALS/"golden/builds.json").read_bytes())["Bsafe"]["network"]
    assert pins["labels.jsonl"] == json.loads((TRIALS/"golden/matches.json").read_bytes())["teachers"]["sha256"]
    with (OUT/"labels.jsonl").open() as stream:
        labels = {(e, fen): cp for e, d, fen, cp, _, _, _, tag in map(json.loads, stream)
                  if (e, d) in (("sf", 8), ("pat", 6)) and tag in ("wdl", "logistic")}
    root, kind, sf, pat = np.array([(i, k, labels["sf", f], labels["pat", f])
                                   for i, k, _, f in json.loads((OUT/"sample.json").read_bytes())["points"]
                                   if ("sf", f) in labels and ("pat", f) in labels]).T
    v = np.load(OUT/"visits.npy")
    assert len(root) == len(v) == 19261
    base = arrays(net.read_text())
    q, b, raw = v["q"], v["bucket"], v["raw"].astype(float)
    x = np.column_stack((np.ones(len(v)), (q/128)**2))
    controls = np.column_stack((np.eye(8)[b], raw, v["mat"]))
    test = root % 3 == 2

    def score(take, direction):
        delta = np.rint(16*direction).astype(int)
        heads = np.isin(np.arange(8), np.unique(b))[:, None]
        bias = base["NNUE_B1"] + heads[:, 0]*delta[0]
        weights = base["NNUE_W1"].reshape(8, 96) + heads*delta[1:]
        assert max(abs(bias).max(), abs(weights).max()) <= 30000
        table = lut(dict(NNUE_W1=weights.ravel(), NNUE_B1=bias))
        sums = table[b[take, None], np.arange(96), q[take]].sum(1)+bias[b[take]]
        return (sums >> 4)+v["mat"][take]

    np.testing.assert_array_equal(score(slice(None), np.zeros(97)), raw)
    responses, errors = [], []
    for i in (0, 1):
        use = root % 3 == i
        z = x[use]
        y = targets(sf[use], pat[use], raw[use], controls[use], kind[use])
        moves = np.linalg.solve(z.T@z + .002*len(z)*np.eye(97), z.T@y)
        moves *= 4/rms(z@moves)
        actual = np.column_stack([score(test, d)-raw[test] for d in moves.T])
        responses.append(actual)
        errors.append(rms(actual-x[test]@moves))
    clean = [residual(a, controls[test]) for a in responses]
    metrics = np.array([cos(*responses), cos(*clean), *map(rms, responses), *map(rms, clean), *errors])
    fields = ("cos", "partial_cos", "rms0", "rms1", "partial_rms0", "partial_rms1", "error0", "error1")
    names = ("consensus", "cleaned", "teacher_difference", "sampling_contrast")
    return dict(pins=pins, numpy=np.__version__, counts=np.bincount(root % 3).tolist(),
                roots=np.bincount(np.unique(root) % 3).tolist(),
                metrics={k: dict(zip(fields, row)) for k, row in zip(names, metrics.T.round(4).tolist())})


if __name__ == "__main__":
    assert __debug__
    result = run()
    with Path(sys.argv[1]).open("x") as out:
        json.dump(result, out, indent=2, allow_nan=False)
        out.write("\n")
    print(result)
