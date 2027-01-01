"""Independent finite checks of the three claims in geometry.md."""

from itertools import product
from random import Random

INF = 10**6


def backed(tree, scores, path=(), out=None):
    out = {} if out is None else out
    if isinstance(tree, int):
        out[path] = scores[tree]
    else:
        op, children = tree
        out[path] = op(backed(child, scores, path+(i,), out)[path+(i,)]
                       for i, child in enumerate(children))
    return out


def traverse(tree, scores, width, lo=-INF, hi=INF, path=(), out=None):
    out = {} if out is None else out
    if isinstance(tree, int):
        out[path] = scores[tree]
        return tree, out
    op, children = tree
    done = []
    best = -INF if op is max else INF
    for i, child in enumerate(children):
        small, _ = traverse(child, scores, width, lo, hi, path+(i,), out)
        done.append(small)
        best = op(best, out[path+(i,)])
        if op is max:
            lo = max(lo, best)
        else:
            hi = min(hi, best)
        if lo - hi > width:
            break
    out[path] = best
    return (op, done), out


def eligible(tree, values, width, path=(), lower=-INF, upper=INF):
    if isinstance(tree, int):
        h = values[path]
        v = [values[path[:i]] for i in range(len(path)+1)]
        d = max(v)-min(v)
        assert d == max(h, lower)-min(h, upper)
        if d <= width:
            yield tree, d
        return
    op, children = tree
    for i, child in enumerate(children):
        peers = [values[path+(j,)] for j in range(len(children)) if j != i]
        yield from eligible(child, values, width, path+(i,),
                            max([lower]+peers) if op is max else lower,
                            min([upper]+peers) if op is min else upper)


def verify(t, s, width, edits):
    solution = backed(t, s)
    pruned, trace = traverse(t, s, width)
    assert solution[()] == trace[()]
    assert list(eligible(t, solution, width)) == list(eligible(pruned, trace, width))
    count = 0
    for adjustment in edits:
        assert max(adjustment)-min(adjustment) <= width
        changed = [x+d for x, d in zip(s, adjustment, strict=True)]
        assert backed(t, changed)[()] == backed(pruned, changed)[()]
        count += 1
    return count, len(solution)-len(trace)


def main():
    total = checked = omitted = 0
    for root, left, right in product((min, max), repeat=3):
        t = (root, [(left, [0, 1]), (right, [2, 3])])
        for scores in product(range(-2, 3), repeat=4):
            for d in range(3):
                n, skipped = verify(t, scores, d, product(range(d+1), repeat=4))
                checked += 1
                total += n
                omitted += skipped
    print(f"Four leaves: {checked} games/windows, {total} edits, {omitted} omitted nodes")
    rng = Random(2026122702)
    checked = omitted = total = 0
    for i in range(3000):
        scores = []

        def grow(depth):
            if not depth or (scores and rng.random() < .35):
                scores.append(rng.randint(-32, 32))
                return len(scores)-1
            return rng.choice((min, max)), [grow(depth-1) for _ in range(rng.randrange(1, 5))]

        t = grow(rng.randrange(2, 8))
        d = rng.randrange(33)
        adjustment = [rng.randint(-(d//2), d-d//2) for _ in scores]
        n, skipped = verify(t, scores, d, [adjustment])
        checked += 1
        total += len(scores)
        omitted += skipped
    print(f"Random trees: {checked} games, {total} leaves, {omitted} omitted nodes")


if __name__ == "__main__":
    main()
