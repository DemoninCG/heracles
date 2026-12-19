"""M4: eight equal-RMS steps in the existing FE readout, in X01 lane order."""
import json
import sys
from pathlib import Path

import numpy as np

from games import HERE, SOURCE, digest, load, preflight, save

sys.path.insert(0, str(HERE.parent))
from modes import OUT, rms, targets
from integer import arrays, decode, lut


def samples():
    pins = load(HERE.parent/"modes.json")["pins"]
    net = OUT/"Bcheck/heracles/engine/nnue_data.h"
    for file in (net, OUT/"sample.json", OUT/"visits.npy", OUT/"labels.jsonl",
                 HERE.parent/"modes.py", HERE.parents[2]/"trials/integer.py"):
        assert digest(file) == pins[file.name]
    old = arrays(net.read_text())
    base = arrays((SOURCE/"nnue_data.h").read_text())
    # Match lanes by their complete projection, not just output coefficients.
    left, right = decode(old).T, decode(base).T
    index = {v.tobytes(): i for i, v in enumerate(left)}
    perm = np.array([index[v.tobytes()] for v in right])
    assert sorted(perm) == list(range(48))
    np.testing.assert_array_equal(old["NNUE_B0"][perm], base["NNUE_B0"])
    order = np.r_[perm, perm+48]
    w = base["NNUE_W1"].reshape(8, 96)
    np.testing.assert_array_equal(old["NNUE_W1"].reshape(8, 96)[:, order], w)
    np.testing.assert_array_equal(old["NNUE_B1"], base["NNUE_B1"])
    with (OUT/"labels.jsonl").open() as stream:
        label = {(e, fen): cp for e, d, fen, cp, _, _, _, tag in map(json.loads, stream)
                 if (e, d) in (("sf", 8), ("pat", 6)) and tag in ("wdl", "logistic")}
    rows = load(OUT/"sample.json")["points"]
    root, kind, sf, pat = np.array([(i, k, label["sf", f], label["pat", f]) for i, k, _, f in rows
                                   if ("sf", f) in label and ("pat", f) in label]).T
    v = np.load(OUT/"visits.npy")
    assert len(v) == len(root) == 19261
    use = root % 3 != 2
    assert use.sum() == 12773
    q, b = v["q"][:, order], v["bucket"]
    raw = v["raw"].astype(float)
    ctrl = np.column_stack((np.eye(8)[b], raw, v["mat"]))
    y = targets(sf[use], pat[use], raw[use], ctrl[use], kind[use])[:, 1:3]
    z = np.column_stack((np.ones(len(y)), (q[use]/128)**2))
    fit = np.linalg.solve(z.T@z + .002*len(z)*np.eye(97), z.T@y)
    original = np.column_stack((base["NNUE_B1"], w))
    return original, v, q, use, fit, pins


def build():
    pins = preflight("M4.md")
    base, v, q, use, fit, pins["M2"] = samples()
    pins["menu.py"] = digest(Path(__file__))
    b = v["bucket"]
    heads = np.unique(b[use])
    assert heads.tolist() == [3, 4, 5, 6, 7]
    actual = v["raw"].astype(float)
    target = 1/(1+10**(-v["label"].astype(float)*np.where(v["side"], -1, 1)/400))

    def score(p):
        table = lut(dict(NNUE_W1=p[:, 1:].ravel(), NNUE_B1=p[:, 0]))
        return ((table[b[:, None], np.arange(96), q].sum(1)+p[b, 0]) >> 4)+v["mat"]

    np.testing.assert_array_equal(score(base), actual)
    result = {}

    def store(name, p):
        response = score(p)
        errors = 1/(1+10**(-response[~use]/628))-target[~use]
        dist = rms(response[use]-actual[use])
        assert name == "X" or abs(dist-48) < 1
        result[name] = dict(head=p.tolist(), rms=float(dist), mse=float(np.mean(errors**2)))

    store("X", base)
    constant = np.zeros_like(base)
    constant[:, 0] = 1
    for family, direction in (("bias", constant), ("gain", base),
                              ("consensus", fit[:, 0]), ("split", fit[:, 1])):
        delta = np.broadcast_to(direction, base.shape).copy()
        delta[:3] = 0
        for sign, suffix in ((1, "+"), (-1, "-")):
            def moved(scale):
                return np.rint(base + (sign*scale)*delta).clip(-30000, 30000).astype(int)

            lo, hi = 0, 1
            while rms(score(moved(hi))[use]-actual[use]) < 48:
                hi *= 2
                assert hi < 2**20
            for _ in range(14):
                mid = (lo+hi)/2
                if rms(score(moved(mid))[use]-actual[use]) < 48:
                    lo = mid
                else:
                    hi = mid
            store(family+suffix, moved((lo+hi)/2))
    return dict(pins=pins, arms=result)


if __name__ == "__main__":
    data = build()
    print({k: round(v["rms"], 3) for k, v in data["arms"].items()})
    save(Path(sys.argv[1]), data)
