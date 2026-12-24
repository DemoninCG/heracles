"""Recover positive enabling conditions and construct two different compile designs."""
from collections import defaultdict, deque
from fractions import Fraction


def discover(bits, ask, adaptive):
    # Keep requested keys (the charge), even if the result duplicates an earlier one.
    seen = {}
    def observe(key):
        if key not in seen:
            seen[key] = ask(key)
        return seen[key]

    def changes(context, bit):
        return tuple(j for j, (a, b) in enumerate(zip(observe(context), observe(context | bit), strict=True))
                     if a != b)

    effects = {b: changes(0, b) for b in bits}
    roots = sum(b for b in bits if effects[b])
    contexts = [x for x in range(1, roots+1) if x & roots == x]
    candidates = sorted((x for x in contexts if x.bit_count() <= 2), key=lambda x: (x.bit_count(), x))
    hidden = [b for b in bits if not effects[b]]
    need = {}
    if not adaptive:
        for bit in hidden:
            for c in candidates:
                effects[bit] = changes(c, bit)
                if effects[bit]:
                    need[bit] = c
                    break
    else:
        remaining = {b: candidates for b in hidden}
        while any(len(h) > 1 for h in remaining.values()):
            choices = []
            for b, hypotheses in remaining.items():
                n = len(hypotheses)
                if n == 1:
                    continue
                for c in contexts:
                    yes = sum(p & c == p for p in hypotheses)
                    if 0 < yes < n:
                        cost = int(c not in seen)+int((c | b) not in seen)
                        assert cost > 0
                        choices.append((-Fraction(2*yes*(n-yes), n*n*cost), cost, b, c))
            _, _, bit, context = min(choices)
            delta = changes(context, bit)
            if delta:
                assert not effects[bit] or effects[bit] == delta
                effects[bit] = delta
            remaining[bit] = [p for p in remaining[bit] if (context & p == p) == bool(delta)]
        for bit, (p,) in remaining.items():
            need[bit] = p
            if not effects[bit]:
                _, context = min((int(c not in seen)+int((c | bit) not in seen), c)
                                 for c in contexts if p & c == p)
                effects[bit] = changes(context, bit)
    assert set(need) == set(hidden) and all(effects.values())
    owners = tuple(sum(b for b in bits if j in effects[b]) for j in range(len(seen[0])))
    return list(seen), need, owners


def effective(x, rules):
    return x & ~sum(b for b, p in rules.items() if x & p != p)


def graph(legal, scopes):
    left, right = scopes
    assert left != right and all(x & (left | right) == x for x in legal)
    return {x: ((0, x & left), (1, x & right)) for x in sorted(legal)}


def donors(edges, probes):
    """Minimum extra edge cover. Only matching two *new* vertices saves an edge."""
    paid = {v for k in probes for v in edges[k]}
    possible = defaultdict(list)
    first = {}
    for k, (a, b) in edges.items():
        first.setdefault(a, k)
        first.setdefault(b, k)
        if a not in paid and b not in paid:
            possible[a].append((b, k))
    matched = {}

    def augment(a, marked):
        for b, edge in possible[a]:
            if b in marked:
                continue
            marked.add(b)
            if b not in matched or augment(edges[matched[b]][0], marked):
                matched[b] = edge
                return True
        return False

    for a in possible:
        augment(a, set())
    added = set(matched.values())
    todo = set(first)-paid
    unmatched = todo-{v for k in added for v in edges[k]}
    added.update(first[v] for v in unmatched)
    assert len(added) == len(todo)-len(matched)
    assert set(first) == paid | {v for k in added for v in edges[k]}
    return added


def forest(edges, paid):
    parent = {}
    def root(v):
        while v != parent.setdefault(v, v):
            v = parent[v]
        return v
    basis = []
    for k in sorted(edges, key=lambda k: (k not in paid, k)):
        a, b = map(root, edges[k])
        if a != b:
            basis.append(k)
            parent[b] = a
    return basis


def price(edges, samples):
    """Costs are sums at endpoints. Pick an arbitrary zero independently per tree."""
    adjacent = defaultdict(list)
    for k, values in samples.items():
        a, b = edges[k]
        adjacent[a].append((b, values))
        adjacent[b].append((a, values))
    values, depth = {}, {}
    width = len(next(iter(samples.values())))
    for v in sorted(adjacent):
        if v in values:
            continue
        values[v] = (0,)*width
        depth[v] = 0
        queue = deque([v])
        while queue:
            x = queue.popleft()
            for y, cost in adjacent[x]:
                if y not in values:
                    values[y] = tuple(a-b for a, b in zip(cost, values[x], strict=True))
                    depth[y] = depth[x]+1
                    queue.append(y)
    assert len(samples) == sum(d > 0 for d in depth.values())
    pred = {k: tuple(x+y for x, y in zip(values[a], values[b])) for k, (a, b) in edges.items()}
    assert all(pred[k] == v for k, v in samples.items())
    return pred
