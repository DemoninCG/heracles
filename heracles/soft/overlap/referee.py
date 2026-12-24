"""Simulate exact reveals near empirical gate margins, independently of product nomination."""
from collections import Counter
from itertools import permutations


def decide(a, b):
    return a["total"]*500 <= b["total"]*499 and all(a[s] < b[s] for s in a if s != "total")


def run(pred, truth, training, radii, fast):
    def bounds(k, sign):
        return {s: estimates[k][s]+(0 if k in known else sign*width) for s, width in radii.items()}
    estimates = dict(pred)
    known = set(training)
    assert all(estimates[k] == truth[k] for k in known)
    revealed = []
    history = []
    errors = set()
    while True:
        low = {k: bounds(k, -1) for k in estimates}
        high = {k: bounds(k, 1) for k in estimates}
        uncertain = Counter()
        count, wrong = 0, []
        for a, b in permutations(estimates, 2):
            if decide(low[a], high[b]) != decide(high[a], low[b]):
                count += 1
                uncertain.update({a, b}-known)
            else:
                outcome = decide(estimates[a], estimates[b])
                if outcome != decide(truth[a], truth[b]):
                    wrong.append([a, b, outcome])
                    errors.add((a, b))
        history.append([count, len(uncertain), len(wrong)])
        if not count:
            return dict(reveals=revealed, progress=history, ever_wrong=len(errors), final=sorted(wrong))
        if fast:
            key = min(set(pred)-known, key=lambda k: (pred[k]["total"], k))
        else:
            key = min(uncertain, key=lambda k: (-uncertain[k], k))
        revealed.append(key)
        estimates[key] = truth[key]
        known.add(key)


def evaluate(pred, truth, training, calibration):
    def totals(rows):
        return {k: dict(v, total=sum(v.values())) for k, v in rows.items()}
    radius = {s: int(max(abs(v["low"]), abs(v["high"])))
              for s, v in dict(calibration["subsets"], total=calibration["held"]).items()}
    pred, truth = totals(pred), totals(truth)
    outside = {s: [k for k in sorted(pred) if abs(pred[k][s]-truth[k][s]) > r] for s, r in radius.items()}
    result = {name: run(pred, truth, training, radius, fast) for name, fast in (("ambiguous", False), ("fast", True))}
    return dict(radius=radius, outside=outside, upfront=result["ambiguous"]["progress"][0][1], **result)
