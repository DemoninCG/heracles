"""Exact composition for a fixed fork with disjoint, non-rejoining repairs.

A row is (clocks, bytes, witness). Price each selected arm once in space
and by its integer traffic in time. Keep the shared materialization fixed
until all arms have been closed. Never mix rows from different wirings.
"""


def frontier(rows):
    best = {}
    for clocks, size, code in rows:
        if size not in best or (clocks, code) < best[size]:
            best[size] = clocks, code
    floor = float("inf")
    for size, (clocks, code) in sorted(best.items()):
        if clocks < floor:
            yield clocks, size, code
            floor = clocks


def compose(shared, arms, counts, *, stats=None):
    assert len(arms) == len(counts) and all(n > 0 for n in counts)
    c, b, code = shared
    partial = [(c*sum(counts), b, (code,))]
    for arm, n in zip(arms, counts):
        if stats is not None:
            stats["pairs"] += len(partial)*len(arm)
        partial = list(frontier((c+n*x, b+y, p+(q,)) for c, b, p in partial for x, y, q in arm))
        if stats is not None:
            stats["peak"] = max(stats["peak"], len(partial))
    return partial
