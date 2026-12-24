"""Minimize compiler invocations for two output regions, including shared switches."""
from functools import cache
from itertools import zip_longest

import forecast
from forecast import INITIAL, KEYS, factors, graft, o, relink


def pair(scopes, required):
    """Different shared settings cannot cohabit a donor; within one setting, pair freely."""
    a, b = scopes
    both = a & b
    chosen, counts = set(required), {}
    for state in sorted(factors.subsets(both)):
        def missing(region):
            seen = {row & region for row in required}
            return sorted(value for value in factors.subsets(region) if value & both == state and value not in seen)
        left, right = missing(a), missing(b)
        counts[KEYS[state]] = [len(left), len(right)]
        for x, y in zip_longest(left, right, fillvalue=state):
            key = x | y
            assert key & a == x and key & b == y and key not in chosen
            chosen.add(key)
    assert len(chosen) == len(required)+sum(map(max, counts.values()))
    return sorted(chosen), counts


def certify(scopes, required, chosen):
    """Solve general set cover, branching on suppliers of an uncovered output."""
    covers = [{(scope, i & scope) for scope in scopes} for i in range(len(KEYS))]
    need = set.union(*covers)
    assert required.issubset(chosen) and set.union(*(covers[i] for i in chosen)) == need
    residual = need-set.union(*(covers[i] for i in required))
    states = sorted(residual)
    options = {sum(1 << j for j, state in enumerate(states) if state in cover) for cover in covers}

    @cache
    def minimum(missing):
        if not missing:
            return 0
        first = missing & -missing
        return 1+min(minimum(missing & ~v) for v in options if v & first)

    assert minimum((1 << len(states))-1) == len(chosen)-len(required)
    return minimum.cache_info().currsize


def evaluate(raw, actual, emitted, costs):
    spec = forecast.run.infer({k: o.decode(raw[k]) for k in INITIAL})["normalized"]
    scopes = spec["maximal"]
    required = {int(k, 8) for k in INITIAL}
    chosen, counts = pair(scopes, required)
    weights = [KEYS[i] for i in chosen]
    checked = certify(scopes, required, chosen)
    gen = graft.prepare({i: o.decode(raw[KEYS[i]]) for i in chosen}, spec["owners"])
    wrong = []
    for i, k in enumerate(KEYS):
        obj = gen(i)
        encoded = relink.encode(raw["00"], obj)
        if o.describe(obj) != actual[k] or o.sha(encoded) != emitted[k]:
            wrong.append(k)
    return dict(compiles=weights, missing=counts, oracle_states=checked, mismatches=wrong,
                priced_cpu=round(sum(costs.get(k, 0) for k in weights), 3),
                unpriced=[k for k in weights if k not in costs])
