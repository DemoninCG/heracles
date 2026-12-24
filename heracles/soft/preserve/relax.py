"""Sensitivity to missing continuation facts. Optimistic columns are not permissions."""
from collections import deque
import sys

import demand as d

LOCK = "b7dce3af92aa0e1e853149f57aae8c4b22d91f451b9ab388fd730097fa47b706"


def witness(rules, ops, start, r, barrier):
    todo = deque([(start, d.bits(r), [])])
    seen = set()
    while todo:
        i, m, path = todo.popleft()
        if (i, m) in seen:
            continue
        seen.add((i, m))
        uses, kills, succ = rules[i]
        path = [*path, i]
        if uses & m:
            if bool(succ) != barrier:
                return dict(path=path, at=ops[i], mask=m)
            continue
        if m & ~kills:
            todo.extend((pc, m & ~kills, path) for pc in succ)
    return None


def relax(block, level):
    _, rules = d.flow(block)
    ops = {i: op for i, op, _ in block}
    for (i, op, raw), (j, _, _) in zip(block, block[1:]):
        assert j == i+len(raw)//2
        if d.PRIVATE.fullmatch(op) and level >= 1:
            rules[i] = 0, 0, [j]
        elif op.startswith("jsr ") and level >= 2:
            # Counterfactual: all calls observe only explicit target registers,
            # passing every other tracked value through unchanged.
            rules[i] = d.mentions(op), 0, [j]
    if level == 3:
        for i, (uses, kills, succ) in rules.items():
            if not succ:
                assert uses == d.ALL
                rules[i] = (d.mentions(ops[i]) if ops[i].startswith("jmp ") else 0), d.ALL, []
    return ops, rules


def simulate(data, report, level):
    seen = {}
    sites = []
    inputs = []
    for site in report["sites"]:
        s = site["caller"]
        if s not in seen:
            seen[s] = relax(data["blocks"][s], level)
        ops, rules = seen[s]
        dead = []
        for r in report["ledger"][site["name"]]["mask"]:
            if r not in d.REGS:
                continue
            live = site["pc"]+6
            if d.confirm(rules, live, r):
                dead.append(r)
            elif not level:
                read = witness(rules, ops, live, r, False)
                stop = None if read else witness(rules, ops, live, r, True)
                assert read or stop
                inputs.append(dict(site=site["pc"], reg=r, read=read, barrier=stop))
        if not level:
            assert sorted(dead) == site["dead"]
        sites.append(dict(site, dead=sorted(dead)))
    levels = {name: d.optimize(sites, f) for name, f in (("kernel", None), ("caller", "caller"), ("site", "pc"))}
    if not level:
        assert levels == report["levels"]
    return dict(levels=levels, blockers=inputs)


def compare(root):
    assert d.digest(root/"lock.json") == LOCK
    lock = d.load(root/"lock.json")
    assert lock["p8"] == d.digest(root/"p8.json.gz")
    assert all(d.digest(d.HERE/k) == h for k, h in lock["files"].items())
    results = {}
    for k in ("p8", "p9"):
        row = d.mine.delta.unpack(root/(k+".json.gz"))
        stages = [simulate(row["data"], row["report"], i) for i in range(4)]
        print(k, "recognized reads / barriers", sum(bool(v["read"]) for v in stages[0]["blockers"]),
              sum(bool(v["barrier"]) for v in stages[0]["blockers"]))
        for i, stage in enumerate(stages):
            print(i, {k: v["total"] for k, v in stage["levels"].items()},
                  {k: v["drop"] for k, v in stage["levels"]["caller"]["groups"].items() if v["drop"]})
        results[k] = stages
    a, b = (results[k][0]["levels"]["caller"]["groups"] for k in ("p8", "p9"))
    assert a.keys() == b.keys()
    for group in a:
        for r in sorted(set(a[group]["drop"])-set(b[group]["drop"])):
            name, caller = group.split("/")
            sites = [t["pc"] for t in row["report"]["sites"] if t["caller"] == caller and t["name"] == name]
            rejected = [v for v in results["p9"][0]["blockers"] if v["site"] in sites and v["reg"] == r]
            assert rejected
            print("Failed transfer", group, r, rejected)
    return results


if __name__ == "__main__":
    d.guarded()
    assert len(sys.argv) == 1
    compare(d.OUT)
