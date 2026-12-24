"""P16 measurement comparisons. Enumerate alternate scopes at matched training budgets."""
from collections import Counter
from itertools import combinations, permutations, product

from forecast import KEYS, d, factors, lab
import compare


def models(spec):
    masks = list(range(len(KEYS)))
    single = d.KNOBS
    quadratic = [mask for mask in masks if mask.bit_count() == 2]
    fours = [mask for mask in masks if mask.bit_count() == 4]
    others = {KEYS[a]+"+"+KEYS[b]: [a, b] for a, b in combinations(fours, 2) if a | b == d.MASK}
    assert len(others) == 45
    return dict(individual=single, quadratic=quadratic, detected=spec["maximal"], **others)


def policies(spec, rows, predicted):
    actual = {k: v["panel"]["prices"] for k, v in rows.items()}
    totals = {k: sum(v.values()) for k, v in actual.items()}
    sizes = {k: v["parts"]["total"] for k, v in rows.items()}
    tasks, scope = compare.intervals(sizes)
    gates = {(a, b) for a, b in permutations(KEYS, 2) if compare.gate(actual[a], actual[b])}
    reports = {}
    for name, regions in models(spec).items():
        train = {i: actual[KEYS[i]] for i in factors.samples(regions)}
        values = factors.project(train, range(len(KEYS)), regions)
        price = {KEYS[i]: v for i, v in values.items()}
        if name == "detected":
            assert price == predicted
        if name == "quadratic":
            assert price == compare.quadratic({KEYS[i]: v for i, v in train.items()})
        total = {k: sum(v.values()) for k, v in price.items()}
        held = [k for i, k in enumerate(KEYS) if i not in train]
        subsets = {s: compare.error({k: v[s] for k, v in actual.items()}, {k: v[s] for k, v in price.items()}, held)
                   for s in lab.PANEL}
        passes = {(a, b) for a, b in permutations(KEYS, 2) if compare.gate(price[a], price[b])}
        stats = compare.decisions(tasks, sizes, total, totals)
        reports[name] = dict(training=len(train), held=compare.error(totals, total, held), subsets=subsets,
                             mistaken_pass=len(passes-gates), mistaken_refusal=len(gates-passes), decisions=stats)
        if name == "detected":
            reports[name].update(passes=[list(v) for v in sorted(passes-gates)],
                                 refusals=[list(v) for v in sorted(gates-passes)])
    winners = sorted((r["decisions"]["sum"], n) for n, r in reports.items() if "+" in n)
    leaders = sorted((value, sizes[k], k) for k, value in totals.items())
    return dict(scope=scope, models=reports, leaders=[list(v) for v in leaders[:5]],
                ranked=[[loss, name] for loss, name in winners])


def fit(rows, forecast, train):
    """Handle the two failure directions even when a task has no real fit."""
    truth = {k: r["parts"]["total"] for k, r in rows.items()}
    ticks = {k: sum(r["panel"]["prices"].values()) for k, r in rows.items()}
    costs = {k: sum(v["fields"][s] for s in lab.PANEL) for k, v in forecast.items()}
    lo, hi = min(truth.values()), max(truth.values())
    unseen = sorted(set(rows)-set(train))
    parts = {s: [k for k in unseen if rows[k]["parts"][s] != forecast[k]["aligned"][s]]
             for s in rows["00"]["parts"]}
    result = {}
    for name in ("actual", "fields", "aligned"):
        guesses = truth if name == "actual" else {k: v[name]["total"] for k, v in forecast.items()}
        residuals = {k: truth[k]-guesses[k] for k in unseen}
        counter, losses, worst = Counter(), 0, 0
        for spec in product("01*", repeat=len(d.KNOBS)):
            choices = [k for i, k in enumerate(KEYS) if all(a == "*" or a == b
                       for a, b in zip(spec, format(i, "06b")))]
            left, right = lo, hi+1
            cuts = {left, right}
            for k in choices:
                cuts.update(v for v in (truth[k], guesses[k]) if left < v < right)
            ordered = sorted(cuts)
            for b, end in zip(ordered, ordered[1:]):
                n = end-b
                target = min(((ticks[k], truth[k], k) for k in choices if truth[k] <= b), default=None)
                picked = min(((costs[k], guesses[k], k) for k in choices if guesses[k] <= b), default=None)
                if not picked:
                    status = "missing" if target else "empty"
                elif truth[picked[2]] > b:
                    status = "infeasible"
                elif target[2] == picked[2]:
                    status = "same"
                else:
                    loss = ticks[picked[2]]-target[0]
                    assert loss >= 0
                    losses += loss*n
                    worst = max(worst, loss)
                    status = "lost" if loss else "tie"
                counter[status] += n
        assert sum(counter.values()) == 3**len(d.KNOBS)*(hi-lo+1)
        caps = range(lo, hi+1)
        result[name] = dict(residuals=dict(sorted(Counter(map(str, residuals.values())).items())),
                            false_fit=sum(guesses[k] <= b < truth[k] for k in unseen for b in caps),
                            false_reject=sum(truth[k] <= b < guesses[k] for k in unseen for b in caps),
                            outcomes=dict(counter), sum=losses, max=worst)
    return dict(parts=parts, selection=result)


def evaluate(spec, rows, forecasts):
    proposed = {k: {s: v["fields"][s] for s in lab.PANEL} for k, v in forecasts.items()}
    report = policies(spec, rows, proposed)
    sizes = fit(rows, forecasts, spec["training"])
    # Independent mask order, breakpoint generation and pricing loop.
    direct = sizes["selection"]["actual"]
    target = report["models"]["detected"]["decisions"]
    assert direct["sum"] == target["sum"] and direct["max"] == target["max"]
    assert direct["outcomes"].get("lost", 0) == target["wrong"]
    assert direct["outcomes"].get("tie", 0) == target["ties"]
    assert direct["outcomes"].get("empty", 0) == report["scope"]["empty"]
    return dict(report, sizes=sizes)
