"""Compare six-switch estimators under all partial assignments and installed caps."""
from itertools import combinations, product

import discover as d
from discover import KEYS, KNOBS, KNOWN, lab, p, read


def quadratic(train):
    estimates = {}
    for i, k in enumerate(KEYS):
        bits = [b for b in KNOBS if b & i]
        def price(s):
            base = train["00"][s]
            def delta(b):
                return train[KEYS[b]][s]-base
            return base+sum(map(delta, bits))+sum(delta(a|b)-delta(a)-delta(b) for a, b in combinations(bits, 2))
        estimates[k] = {s: price(s) for s in lab.PANEL}
    return estimates


def intervals(sizes):
    """Per feasible-set interval charge every integer byte cap once."""
    lo, hi = min(sizes.values()), max(sizes.values())
    tasks, empty = [], 0
    for spec in product("01*", repeat=len(KNOBS)):
        required = sum(b for bit, b in zip(spec, KNOBS) if bit == "1")
        allowed = sum(b for bit, b in zip(spec, KNOBS) if bit != "0")
        eligible = [k for i, k in enumerate(KEYS) if i & required == required and i & allowed == i]
        assert len(eligible) == 2**spec.count("*")
        steps = sorted({sizes[k] for k in eligible})
        empty += steps[0]-lo
        for cap, end in zip(steps, steps[1:]+[hi+1]):
            tasks.append(("".join(reversed(spec)), cap, end-cap, [k for k in eligible if sizes[k] <= cap]))
    assert sum(n for _, _, n, _ in tasks)+empty == 3**len(KNOBS)*(hi-lo+1)
    return tasks, dict(low=lo, high=hi, empty=empty, feasible=sum(n for _, _, n, _ in tasks))


def decisions(tasks, sizes, estimated, actual):
    def rank(v, k):
        return v[k], sizes[k], k
    def choose(v, menu):
        return min(menu, key=lambda k: rank(v, k))
    wrong, lost, ties, worst, example = 0, 0, 0, 0, None
    for spec, cap, n, menu in tasks:
        best = choose(actual, menu)
        trial = choose(estimated, menu)
        if best != trial:
            diff = actual[trial]-actual[best]
            assert diff >= 0
            if diff:
                wrong += n
                lost += n*diff
                if diff > worst:
                    worst = diff
                    example = dict(spec=spec, cap=cap, selected=trial, best=best)
            else:
                ties += n
    pairs = [[a, b] for a, b in combinations(KEYS, 2)
             if (rank(actual, a) < rank(actual, b)) != (rank(estimated, a) < rank(estimated, b))]
    nomination = choose(estimated, KEYS)
    return dict(wrong=wrong, sum=lost, ties=ties, max=worst, example=example, reversals=len(pairs),
                first=pairs[:3], nomination=nomination, regret=actual[nomination]-min(actual.values()))


def gate(left, right):
    return sum(left.values())*500 <= sum(right.values())*499 and all(left[s] < right[s] for s in lab.PANEL)


def error(actual, pred, keys, denominator=1):
    residuals = [actual[k]*denominator-pred[k] for k in keys]
    if not residuals:
        return None
    return dict(n=len(keys), exact=residuals.count(0), low=round(min(residuals)/denominator, 5),
                high=round(max(residuals)/denominator, 5),
                mae=round(sum(map(abs, residuals))/len(keys)/denominator, 5))


def evaluate(plan, observations, sizes):
    tasks, scope = intervals(sizes)
    print("Caps", scope, "intervals", len(tasks))
    actual = {k: sum(v.values()) for k, v in observations.items()}
    reports = {}
    for name, keys in plan["training"].items():
        sample = {k: observations[k] for k in keys}
        pred = quadratic(sample) if name == "quadratic" else d.predict(plan["methods"][name], sample)
        assert all(pred[k] == v for k, v in sample.items())
        total = {k: sum(v.values()) for k, v in pred.items()}
        held = [k for k in KEYS if k not in sample]
        new = [k for k in held if k not in KNOWN]
        subsets = {s: error({k: v[s] for k, v in observations.items()}, {k: v[s] for k, v in pred.items()}, held)
                   for s in lab.PANEL}
        bad = [(a, b) for a in KEYS for b in KEYS if a != b
               and gate(pred[a], pred[b]) != gate(observations[a], observations[b])]
        reports[name] = dict(training=len(sample), held=error(actual, total, held),
                             new=error(actual, total, new), subsets=subsets,
                             decisions=decisions(tasks, sizes, total, actual), gate_changes=len(bad),
                             first_gates=[list(pair) for pair in bad[:4]])
    pilot = read(p.bundle.callers, "prediction")["predicted"]
    unit = pilot["77"]["clocks"]
    total = {k: v["clocks"]*actual["77"] for k, v in pilot.items()}
    reports["pilot"] = dict(training=1, short_profiles=8, held=error(actual, total, KEYS[:-1], unit),
                            new=error(actual, total, [k for k in KEYS if k not in KNOWN], unit),
                            decisions=decisions(tasks, sizes, total, actual))
    for name, item in reports.items():
        v = item["decisions"]
        print(name, "train", item["training"], "MAE", item["held"]["mae"] if item["held"] else None,
              "gates", item.get("gate_changes"), "rank", v["reversals"], "wrong", v["wrong"],
              "loss", v["sum"], "max", v["max"], "pick", v["nomination"], v["regret"])
    print("Detected", reports["detected"], flush=True)
    return dict(scope=scope, estimators=reports)
