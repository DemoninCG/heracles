"""Compile an overlapping family of binary edit scopes into a sparse price table."""
from collections import Counter


def subsets(mask):
    bitset = mask
    while bitset:
        yield bitset
        bitset = (bitset-1) & mask
    yield 0


def samples(scopes):
    return {0}.union(*(set(subsets(mask)) for mask in scopes))


def differences(values):
    """Subset inversion on a downward-closed set; cost depends on training, not the product."""
    assert 0 in values
    delta = values.copy()
    for i in range(max(delta).bit_length()):
        for mask in delta:
            if mask & (1 << i):
                delta[mask] -= delta[mask ^ (1 << i)]
    return delta


def estimate(delta, mask):
    return sum(value for term, value in delta.items() if term & mask == term)


def corrections(scopes):
    """Inclusion-exclusion over distinct intersections. Combine duplicate terms eagerly."""
    prices = Counter()
    for mask in scopes:
        previous = list(prices.items())
        prices[mask] += 1
        for term, weight in previous:
            prices[mask & term] -= weight
    return {k: v for k, v in prices.items() if v} or {0: 1}


def project(table, masks, scopes):
    """Train all scalar fields at the same design points."""
    weights = corrections(scopes)
    measured = samples(scopes)
    assert set(table) == measured
    rows = {mask: {} for mask in masks}
    for name in table[0]:
        delta = differences({mask: row[name] for mask, row in table.items()})
        for mask, row in rows.items():
            value = estimate(delta, mask)
            assert value == sum(w*table[mask & region][name] for region, w in weights.items())
            row[name] = value
    return rows
