"""N1/N2 holdout audit. Descriptive diagnostics only; games decide advancement."""
import json
import subprocess as sp

import numpy as np
from scipy.optimize import least_squares
from scipy.special import expit

from lab import OUT, digest, guarded
from collect import DATA, identity
from v34.analyze import interval
from integer import ROW


def check_rows():
    seen = set()
    count = {}
    families = {}
    for group, size in (("warm", 65536), ("check", 4096), ("old", 65536),
                        ("common", 458752), ("prior", 4096)):
        before = len(seen)
        with (DATA/f"{group}.epd").open() as f:
            fens = [s.split(" | ")[0] for s in f]
        seen.update(map(identity, fens))
        count[group] = len(seen)-before
        assert count[group] == len(fens) == size
        if group in ("warm", "check", "old"):
            ids, orig = zip(*(s.split("|") for s in (DATA/f"{group}.txt").read_text().splitlines()))
            assert list(orig) == fens
            if group != "old":
                tags = np.array([list(map(int, s.split(":"))) for s in ids])
                assert 2 <= min(tags[:, 2]) <= max(tags[:, 2]) <= 6
                lines = set(tags[:, 0])
                assert lines == set(range(15000, 15144) if group == "warm" else range(15144, 15160))
                families[group] = len(lines)
                if group == "check":
                    check = tags
    return dict(distinct=count, opening_families=families), check


def rivals(tags, features, epd):
    """Cross-fit scale and tempo; judge siblings with training-independent labels."""
    teacher = [r for f in sorted((DATA/"blocks").glob("*.json"))
               for r in json.loads(f.read_text()) if r[0] == "check"]
    teacher.sort(key=lambda r: r[1])
    assert [r[1] for r in teacher] == list(range(len(tags)))
    assert [r[2] for r in teacher] == [s.split(" | ")[0] for s in epd.decode().splitlines()]
    labels = np.array([r[-2:] for r in teacher], float)
    left, right = np.flatnonzero(tags[:, 3] == 2).reshape(-1, 2).T
    assert len(left) == 1035 and np.all(right == 1+left)
    np.testing.assert_array_equal(tags[left], tags[right])
    families = tags[:, 0]
    ref = features["base"]
    stm = 1 - 2*ref["side"].astype(float)
    np.testing.assert_array_equal(stm[left], stm[right])
    margin = np.sign(labels[left]-labels[right])
    agree = margin[:, 0]*margin[:, 1] > 0
    k = np.log(10)/400
    target = expit(k*ref["label"].astype(float)*stm)
    order = np.sign(target[left]-target[right])
    cohorts = dict(non_tied=order != 0, agree=agree & (order != 0))
    aligned = {}
    for name, rows in features.items():
        np.testing.assert_array_equal(ref["side"], rows["side"])
        np.testing.assert_array_equal(ref["mat"], rows["mat"])
        raw, mat = [rows[key].astype(float)/1.57 for key in ("raw", "mat")]
        x = k*np.column_stack([raw-mat, mat, np.ones(len(raw))])
        adjusted = np.empty(len(x))
        fits = []
        for line in sorted(set(families)):
            test = families == line
            fit = least_squares(lambda p: expit(x[~test] @ p)-target[~test], [1, 1, 0])
            assert fit.success
            fits.append(fit.x)
            adjusted[test] = expit(x[test] @ fit.x)
        rec = dict(mean_coefficients=np.mean(fits, axis=0).round(4).tolist(),
                   adjusted_mse_x1e4=round(float(np.mean((adjusted-target)**2)*1e4), 4))
        for key, scores in (("raw", raw), ("adjusted", adjusted)):
            correct = np.sign(scores[left]-scores[right]) * order
            rec[key] = {group: dict(pairs=int(mask.sum()), correct=int(sum(correct[mask] > 0)),
                                    tied=int(sum(correct[mask] == 0)),
                                    pct=round(float(50+50*correct[mask].mean()), 2))
                        for group, mask in cohorts.items()}
        aligned[name] = rec
    return aligned


def audit():
    guarded()
    result, tags = check_rows()
    data = (DATA/"check.epd").read_bytes()
    family, kind = tags[:, 0], tags[:, 3]
    models = json.loads((DATA/"training.json").read_text())
    losses, features = {}, {}
    by_kind = {}
    for name in ("base", "older", "refresh", "taper"):
        if name != "base":
            assert models[name]["header"] == digest(OUT/name/"heracles/engine/nnue_data_v33.h")
        rows = np.frombuffer(sp.check_output([OUT/name/"features"], input=data), ROW)
        features[name] = rows
        # White POV, converted from the shipped cp scale to the label scale.
        cp = np.where(rows["side"], -rows["raw"], rows["raw"])/1.57
        prediction = 1/(1+10**(-cp/400))
        target = 1/(1+10**(-rows["label"].astype(float)/400))
        losses[name] = ((prediction-target)*100)**2
        assert round(float(losses[name].mean()), 4) == models[name]["check"]["mse_x1e4"]
    for k, label in enumerate(("uniform", "margin", "siblings", "all")):
        subset = kind == k if k < 3 else np.ones(len(tags), bool)
        family_mse = {n: np.array([l[subset & (family == i)].mean() for i in range(15144, 15160)])
                      for n, l in losses.items()}
        assert all(np.isfinite(v).all() for v in family_mse.values())
        by_kind[label] = dict(rows=int(subset.sum()), mse_x1e4={n: round(float(l[subset].mean()), 4)
                                                                for n, l in losses.items()},
                              paired_vs_older={n: interval(v-family_mse["older"]) for n, v in family_mse.items()
                                               if n != "older"})
    result["warm_holdout"] = by_kind
    result["rivals"] = rivals(tags, features, data)
    # A statistic for each arm at full step count; no holdout epoch selection.
    result["steps"] = {}
    for name in ("older", "refresh", "taper"):
        lines = (DATA/f"{name}.log").read_text().splitlines()
        epochs = [int(row.split(",")[1].split()[-1]) for row in lines if row.startswith("Epoch ")]
        assert epochs == list(range(128, 1025, 128))
        result["steps"][name] = epochs[-1]
    (DATA/"audit.json").write_text(json.dumps(result, indent=2)+"\n")
    print(result["rivals"])


if __name__ == "__main__":
    audit()
