"""Can we predict a magnitude? Price a grade unit on M4 alone, test on M8."""
import json

import numpy as np

from meters import HERE, OLD, digest, load


def transfer(f, r):
    old = load(OLD/"ranking.json")
    assert digest(OLD/"ranking.json") == f["pins"]["../validation/ranking.json"]
    families = ("bias", "gain", "consensus", "split")
    # Rebuild M8's exact policy mixture from disjoint strata of the
    # exposed M4 data. Its work level, openings and menu are different.
    target = np.array([.375*(old["played"][k+"+"]["vs_X"]-old["played"][k+"-"]["vs_X"])
                       + .25*old["matchup_pp"][k+"+ v "+k+"-"] for k in families])
    scope = r["scope"]
    actual, se = np.array(scope["pooled"]), np.array(scope["se"])
    methods = {}
    for label, data in f["methods"].items():
        v = data["values"]
        x = np.array([v[k+"+"]-v[k+"-"] for k in families])
        # Do not secretly flip bad predictors.
        slope = max(0., (x@target)/(x@x)) if x@x else 0.
        pred = slope*np.array(data["gap"])
        # The unobserved true y^2 cancels from improvement over predicting zero.
        gain = np.mean(2*actual*pred-pred**2)
        h = 1.96*2*np.linalg.norm(se*pred)/len(actual)
        methods[label] = dict(slope=float(slope), old_gap=x.tolist(), forecast=pred.tolist(),
                              rms=float(np.sqrt(np.mean(pred**2))),
                              rmse=float(np.sqrt(np.mean((pred-actual)**2))),
                              gain=[float(gain), float(gain-h), float(gain+h)])
    return dict(old_margin=target.tolist(), rms_zero=float(np.sqrt(np.mean(actual**2))),
                methods=methods)


if __name__ == "__main__":
    results = load(HERE/"results.json")
    assert results["forecast"] == digest(HERE/"forecast.json.gz")
    answer = transfer(load(HERE/"forecast.json.gz"), results)
    out = HERE/"scale.json"
    if out.exists():
        assert load(out) == answer
    else:
        with out.open("x") as stream:
            json.dump(answer, stream, allow_nan=False, indent=2)
            stream.write("\n")
