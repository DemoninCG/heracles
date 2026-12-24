"""Two old targets as contract tests. No calls into D32 or S3 synthesis."""
from itertools import product
from functools import lru_cache
import json

# low-to-high symbolic wires, 32 = zero. A byte write leaves bits 8..15.
ZERO = (32,)
WIRE = tuple(range(16))
SHIFTS = {f"{op}{i}": (p, 6+2*i) for i in range(1, 9) for op, p in
          (("lsl", ZERO*i + WIRE[:-i]), ("lsr", WIRE[i:] + ZERO*i),
           ("rol", WIRE[-i:] + WIRE[:-i]), ("ror", WIRE[i:] + WIRE[:i]))}
SHIFTS.update(add=(ZERO+WIRE[:-1], 4), **{"load.b": (tuple(range(12, 16))+ZERO*4+WIRE[8:], 14)})


def address():
    # A permutation of ten live input bits into an even byte offset.
    # Start with either legal 6+6 layout. No assumption about load slot.
    f, t, pc = tuple(range(6)), tuple(range(6, 12)), set(range(12, 16))
    found = []
    attempts = 0
    # Order names are major dimension first, wire vectors low bit first.
    for order, layout in (("tf", f+t), ("ft", t+f)):
        init = ZERO+layout+ZERO*3
        level = [(init, (), 0)]
        for depth in range(3):
            new = []
            for r, code, cost in level:
                for op, (idx, price) in SHIFTS.items():
                    attempts += 1
                    out = tuple(i if op == "load.b" and j < 8 else 32 if i == 32 else r[i]
                                for j, i in enumerate(idx))
                    seq = code+(op,)
                    if out[0] == 32 and sorted(out) == sorted((*t, *pc, *ZERO*6)):
                        found.append((cost+price, order, seq, [out.index(i)-1 for i in range(6, 16)]))
                    elif depth < 2 and set(t) <= set(out) and seq.count("load.b") <= 1:
                        new.append((out, seq, cost+price))
            level = new
    cost, order, code, wires = min(found)
    # Independent numeric replay of the selected program, including piece 0.
    assert code == ("add", "load.b", "add") and order == "tf" and cost == 22
    for a, b, p in product(range(64), range(64), range(16)):
        start = 2*(a+64*b)
        result = ((((start*2) & 0xff00) | p)*2) & 65535
        assert result == sum(((b+64*p) >> j & 1) << (k+1) for j, k in enumerate(wires))
    return dict(tries=attempts, feasible=len(found), clocks=cost, order=order, ops=code, wires=wires)


def flags(x, y, bits=16):
    """NZVC for CMP x-y, including signed overflow, not Python comparison."""
    sign, mask = 1 << (bits-1), (1 << bits)-1
    x, y = x & mask, y & mask
    d = (x-y) & mask
    return bool(d & sign), d == 0, bool((x ^ y) & (x ^ d) & sign), x < y


@lru_cache(None)
def conditions(cc):
    n, z, v, c = cc
    return dict(ls=c or z, hi=not (c or z), le=z or n != v, gt=not z and n == v,
                mi=n, pl=not n, lt=n != v, ge=n == v, eq=z, ne=not z, cs=c, cc=not c,
                vs=v, vc=not v)


def dispatch(rows):
    """All non-retesting decision chains whose taken edge finishes an action."""
    def grow(left):
        if len(set(left.values())) == 1:
            yield (("else", next(iter(left.values()))),)
            return
        for cond in conditions(next(iter(left))):
            yes = {k: v for k, v in left.items() if conditions(k)[cond]}
            if 0 < len(yes) < len(left) and len(set(yes.values())) == 1:
                for tail in grow({k: v for k, v in left.items() if k not in yes}):
                    yield ((cond, next(iter(yes.values()))),)+tail
    yield from grow(rows)


def classify():
    # D32's negative-packed-long path: low lanes in [0,508] have a
    # valid lookup (including zero); negatives skip it, larger saturate.
    # Regenerate the alternatives for the *whole* signed word, even
    # though the actual accumulators are multiples of four.
    cases = range(-32768, 32768)
    solutions, rejected = [], {}
    for constant in (0, 1, 507, 508, 509):
        rows, witness = {}, {}
        for x in cases:
            active = "skip" if x < 0 else "lookup" if x <= 508 else "clip"
            f = flags(x, constant)
            if rows.setdefault(f, active) != active:
                rejected[constant] = [witness[f], x]
                break
            witness[f] = x
        else:
            for chain in dispatch(rows):
                solutions.append((constant, chain))
    # Rank by shortest path to the in-range lookup, then total bytes.
    def rank(z):
        return next(i for i, p in enumerate(z[1]) if p[1] == "lookup"), len(z[1])
    best = min(solutions, key=rank)
    tied = [s for s in solutions if rank(s) == rank(best)]
    assert best == (508, (("ls", "lookup"), ("le", "skip"), ("else", "clip")))
    for x in cases:
        c = conditions(flags(x, best[0]))
        assert ("lookup" if c["ls"] else "skip" if c["le"] else "clip") == (
            "skip" if x < 0 else "lookup" if x <= 508 else "clip")
    return dict(trials=len(solutions), winner=best, tied=tied, rejected=rejected, checked=len(cases))


def run():
    return dict(address=address(), classifier=classify())


if __name__ == "__main__":
    from lab_next import OUT, init, save
    init()
    data = run()
    print(json.dumps(data))
    save(OUT/"calibration.json", data)
