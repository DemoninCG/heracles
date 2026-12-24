"""Reachability, eviction replay and failure witnesses from the design handoff."""
from itertools import combinations, product

from joins import IDENTITY, MC68, TOY, Library, pareto
from player import LAB, OUT, guarded, load, save

POLICIES = ("one", "pareto", "physical", "ends", "beam", "all")


def trial(lib, goal, width, right, k, observed):
    children = lib.generate(goal, width)
    parents = {x: lib.join(x, right, k, observed) for x in children}
    costs, keep = {}, {}
    for key in POLICIES:
        keep[key] = lib.retain(children, key, k)
        codes = {c for x in keep[key] for c in parents[x]}
        costs[key] = list(pareto(codes, lib.price))
    target = lib.effect(costs["all"][0])[:observed]
    assert all(lib.effect(c)[:observed] == target for codes in parents.values() for c in codes)
    full = list(pareto(lib.generate(target, observed), lib.price))
    best = costs["all"][0]
    rec = dict(k=k, children=len(children), retained={p: len(keep[p]) for p in POLICIES},
               costs={p: [lib.price(c) for c in cs] for p, cs in dict(costs, direct=full).items()})
    if lib.price(best) < lib.price(costs["one"][0]):
        runner = keep["one"][0]
        loser = next(x for x, cs in parents.items() if best in cs)
        rec["eviction"] = dict(kept=runner, discarded=loser, right=right,
                               from_kept=costs["one"][0], from_discarded=best)
        replay(lib, rec["eviction"], k, width, observed)
    return rec


def replay(lib, log, k, width, observed):
    a, b, r = (tuple(log[s]) for s in ("kept", "discarded", "right"))
    assert lib.effect(a)[:width] == lib.effect(b)[:width]
    assert lib.effect(a+r)[:observed] == lib.effect(b+r)[:observed]
    assert lib.price(a) <= lib.price(b)
    for child, key in ((a, "from_kept"), (b, "from_discarded")):
        assert lib.join(child, r, k, observed)[0] == tuple(log[key])
        assert lib.effect(tuple(log[key]))[:observed] == lib.effect(child+r)[:observed]
    assert lib.price(tuple(log["from_kept"])) > lib.price(tuple(log["from_discarded"]))


def reach():
    toy = Library(TOY, 3)
    rotations = [trial(toy, toy.effect(("L4", "L4")), 32, ("R6",), k, 32) for k in range(3)]
    assert [(r["costs"]["one"][0][0], r["costs"]["all"][0][0])
            for r in rotations] == [(3, 3), (3, 2), (2, 2)]
    assert rotations[1]["eviction"]["discarded"] == ("L1", "L1", "L6")
    # Producer shifts a long right by a, consumer shifts another b places
    # and reads only the word. Producer owes 16+b low bits, not just 16.
    lib = Library(MC68, 2)
    rows = []
    for shift in (10, 13):
        for b in range(1, 9):
            a = shift-b
            for k in range(3):
                rec = trial(lib, IDENTITY[a:], 16+b, (f"A{b}",), k, 16)
                rows.append(dict(shift=shift, left=a, right=b, **rec))
    return dict(rotation=rotations, cuts=rows)


def clip():
    """Request extra predicates from collisions visible at a lossy byte cut."""
    tests = {"negative": lambda x: x < 0, "large": lambda x: x > 127,
             "odd": lambda x: x & 1, "zero": lambda x: x == 0}
    labels = {x: max(0, min(127, x)) for x in range(-32768, 32768)}
    failures = [(-1, 255), (0, 256)]
    for a, b in failures:
        assert (a & 255) == (b & 255) and labels[a] != labels[b]
    # A cover only nominates a cut. In particular zero separates 0 and
    # 256 but doesn't separate 1 and 257. Verify before adding a primitive.
    rejected = []
    for n in range(len(tests)+1):
        for menu in combinations(tests, n):
            if not all(any(tests[k](a) != tests[k](b) for k in menu) for a, b in failures):
                continue
            table = {}
            for x, target in labels.items():
                key = (x & 255, *(tests[k](x) for k in menu))
                old = table.setdefault(key, x)
                if labels[old] != target:
                    rejected.append(dict(menu=menu, witness=[old, x]))
                    break
            else:
                assert set(menu) == {"negative", "large"}
                assert all((0 if x < 0 else 127 if x > 127 else x & 255) == y for x, y in labels.items())
                return dict(conflicts=failures, rejected=rejected, verified=menu, inputs=len(labels))
    raise AssertionError("no clip")


def r02():
    """Reconstruct the truth table, then find code widths and direct common answers."""
    m = load(LAB/"recursive/evidence/models.json")["programs"]["raw"]
    levels = (-48, -16, -4, 0, 4, 16, 48)
    truth = {(a, b, c): levels[m["outer"][8*m["inner"][8*a+b]+c]]
             for a, b, c in product(range(8), repeat=3)}
    result = {}
    for i, name in enumerate(m["features"]):
        table = {}
        for coords, y in truth.items():
            table.setdefault(coords[:i]+coords[i+1:], [None]*8)[coords[i]] = y
        rows = sorted(set(map(tuple, table.values())))
        rec = dict(rows=len(rows), bits=(len(rows)-1).bit_length())
        if rec["bits"] <= 3:
            # Is any column itself an injective code for the row?
            j = next(j for j in range(8) if len({r[j] for r in rows}) == len(rows))
            patches = {(r[j], c): y for r in rows for c, y in enumerate(r) if j != c and y}
            for coords, expected in truth.items():
                s = table[coords[:i]+coords[i+1:]][j]
                actual = s if coords[i] == j else patches.get((s, coords[i]), 0)
                assert expected == actual
            rec.update(common=j, exceptions=[[*key, y] for key, y in patches.items()], inputs=len(truth))
        result[name] = rec
    assert [v["rows"] for v in result.values()] == [15, 15, 7]
    return result


def run():
    return dict(contract="one-dn/wires32/cc-dead/v1", price="register-clocks+bytes/v1",
                **reach(), clip=clip(), r02=r02())


if __name__ == "__main__":
    guarded()
    rec = run()
    save(OUT/"oracles.json", rec)
    print(rec["rotation"][1], rec["clip"], rec["r02"])
    print("MC68000 evictions:", sum("eviction" in r for r in rec["cuts"]))
