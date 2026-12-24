"""Identify edit scopes by equality queries, counting a compile only when requested."""
from collections import Counter
from math import lcm


def masks(bits):
    """Bit h of same[d] means hypothesis h predicts equal answers at x and x XOR d."""
    return [sum(1 << h for h in range(1 << bits) if not h & diff) for diff in range(1 << bits)]


def choose(same, hypotheses, probes, responses, discount):
    """Exact scores; divide by a common denominator only conceptually."""
    active = [(hs, hs.bit_count(), tuple(keys.values()))
              for hs, keys in zip(hypotheses, responses) if hs != 1]
    den = lcm(*(n for _, n, _ in active))
    best, leader, penalty, scale = None, 0, 0, 1
    for candidate in range(len(same)):
        if candidate in probes:
            continue
        gain, repeats = 0, 0
        for hs, n, representatives in active:
            old = [(hs & same[candidate ^ prev]).bit_count() for prev in representatives]
            count = sum(old)
            assert count <= n
            unit = den//n
            repeats += count*unit
            gain += (n*n-(n-count)**2-sum(v*v for v in old))*unit*unit
        weight = den+repeats if discount else den
        if gain*scale > leader*weight or (gain*scale == leader*weight and repeats < penalty):
            best, leader, penalty, scale = candidate, gain, repeats, weight
    assert leader > 0 and best is not None
    return best


def query(same, ask, discount):
    """ask(i) supplies one tuple of opaque hashable answers, never an influence set."""
    probes = [0]
    responses = [{value: 0} for value in ask(0)]
    hypotheses = [same[0]]*len(responses)
    while any(v.bit_count() > 1 for v in hypotheses):
        key = len(same)-1 if len(probes) == 1 else choose(same, hypotheses, probes, responses, discount)
        probes.append(key)
        for j, (seen, value) in enumerate(zip(responses, ask(key), strict=True)):
            if value in seen:
                hypotheses[j] &= same[key ^ seen[value]]
            else:
                for rep in seen.values():
                    hypotheses[j] &= ~same[key ^ rep]
                seen[value] = key
        if not all(hypotheses):
            return probes, None
    return probes, tuple(h.bit_length()-1 for h in hypotheses)


def single(bits, ask):
    keys = [0]+[1 << i for i in range(bits)]
    cols = zip(*(ask(i) for i in keys), strict=True)
    return keys, tuple(sum(k for k, v in zip(keys, col) if v != col[0]) for col in cols)


def support(column):
    """Exhaustive oracle: a bit is essential iff it changes at least one pair of inputs."""
    return sum(1 << j for j in range((len(column)-1).bit_length())
               if any(value != column[x ^ (1 << j)] for x, value in enumerate(column)))


def maximal(owners):
    scopes = sorted(set(owners))
    return [m for m in scopes if not any(n != m and n & m == m for n in scopes)]


def canonical(columns, order):
    """Cache identity only: identical answer partitions, modulo column order."""
    def classes(col):
        ids = {}
        return bytes(ids.setdefault(col[i], len(ids)) for i in order)
    return tuple(sorted(classes(c) for c in columns))


def validate(columns, owners, chosen):
    """Check donors for conflicts, missing true images, and wrong complete requests."""
    inconsistent, mismatch, missing = set(), set(), 0
    for j, (col, mask) in enumerate(zip(columns, owners, strict=True)):
        lookup = {}
        for x in chosen:
            if lookup.setdefault(x & mask, col[x]) != col[x]:
                inconsistent.add(j)
        missing += len(set(col)-{col[x] for x in chosen})
        mismatch.update(x for x, value in enumerate(col) if lookup[x & mask] != value)
    return dict(conflicts=len(inconsistent), missing=missing, wrong=sorted(mismatch))


def check_choices(same, table, discount, probes, owners):
    """Independent uncompressed version on the original labels, using rational probabilities."""
    from fractions import Fraction

    candidates = [range(len(same)) for _ in table[0]]
    prefix = []
    for key in probes:
        if len(prefix) >= 2:
            active = [(j, hs) for j, hs in enumerate(candidates) if list(hs) != [0]]
            def score(i):
                gain, repeats = 0, 0
                for j, hs in active:
                    answers = Counter(next((p for p in prefix if (i & h) == (p & h)), None) for h in hs)
                    gain += 1-sum(Fraction(n, len(hs))**2 for n in answers.values())
                    repeats += 1-Fraction(answers[None], len(hs))
                return (gain/(1+repeats) if discount else gain), -repeats, -i
            assert key == max(set(range(len(same)))-set(prefix), key=score)
        candidates = [[m for m in hs if all(((p & m) == (key & m)) == (table[p][j] == table[key][j])
                                            for p in prefix)] for j, hs in enumerate(candidates)]
        prefix.append(key)
    if owners is None:
        assert not all(candidates)
    else:
        assert candidates == [[m] for m in owners]
