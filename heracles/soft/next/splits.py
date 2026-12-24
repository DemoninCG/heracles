"""Discover distinguishing MC68000 tests with an exact finite oracle.

The input is Dn.W. A clause is a flag producer and a short taken branch
to *one complete action*. On fallthrough Bcc leaves its flags available.
The only incoming fact allowed here is the flags of MOVE.W for moves.
There are no arbitrary Boolean predicates, register changes, or new tables.
"""
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import resource
import subprocess as sp
import sys
import time

from anchors import conditions, flags


PHASE = (0, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5, 5, 6, 6, 6, 6, 7, 7, 7, 7, 7)
TACTICAL = {0x8000: "capture", 0x8008: "ep", 0x888: "promote", 0x8888: "both"}
WORDS = 65536
FULL = (1 << WORDS)-1
TASKS = ("tactical", "clip", "tt", "delta", "phase", "evasion")


def oracle(name, x):
    s = x-65536 if x >= 32768 else x
    if name == "tactical":
        return TACTICAL.get(x & 0x8888)
    if name == "evasion":
        # Unlike a tactical list, evasions can include quiet moves and
        # underpromotions. Distinguish the scoring/legality routes.
        if x & 128:
            return "promo"
        if x & 32768:
            return {0x8000: "capture", 0x8008: "ep"}.get(x & 0x8888)
        return "quiet"
    if name == "tt":
        return "add" if s < -28872 else "sub" if s > 28872 else "pass"
    if name == "delta":
        return ("king" if s > 1020 else "queen" if s > 500 else "rook" if s > 400
                else "knight" if s > 95 else "pawn")
    if name == "clip":
        return "skip" if s < 0 else "lookup" if s <= 508 else "clip"
    if name == "phase":
        return str(PHASE[min(x, 24)]) if x < 256 else None
    raise KeyError(name)


def alphabet():
    # Same constants on every task. Includes neighbours (both ways of
    # encoding strict tests), not branch order or signedness.
    bounds = (-28872, 0, 3, 6, 9, 12, 15, 19, 95, 400, 500, 508, 1020, 28872)
    costs = {"word": (4, 2), "byte": (4, 2)}
    costs.update({f"cmp{n}": (8, 4) for n in sorted({b+i for b in bounds for i in (-1, 0, 1)})})
    costs.update({f"bit{n}": (10, 4) for n in range(16)})
    return costs


def test(op, x):
    if op.startswith("bit"):
        return {"eq": not x & (1 << int(op[3:])), "ne": bool(x & (1 << int(op[3:])))}
    if op == "byte":
        return conditions(flags(x, 0, 8))
    return conditions(flags(x, 0 if op == "word" else int(op[3:])))


def mask(op, cond):
    """Generate a complete truth table from the flag discontinuities."""
    if op.startswith("bit"):
        n = 1 << int(op[3:])
        low = FULL//((1 << n)+1)
        return low if cond == "eq" else FULL ^ low
    bits = 8 if op == "byte" else 16
    y = int(op[3:]) & 65535 if op.startswith("cmp") else 0
    sign = 1 << (bits-1)
    cuts = sorted({0, sign, sign*2, y, y+1, y ^ sign})
    out = sum((1 << b)-(1 << a) for a, b in zip(cuts, cuts[1:]) if test(op, a)[cond])
    return out if bits == 16 else out*(FULL//((1 << 256)-1))


def first(bits):
    assert bits
    return (bits & -bits).bit_length()-1


def domain(task):
    buffers = {}
    for x in range(WORDS):
        label = oracle(task, x)
        if label is not None:
            if label not in buffers:
                buffers[label] = bytearray(WORDS//8)
            buffers[label][x//8] |= 1 << (x % 8)
    return {k: int.from_bytes(v, "little") for k, v in buffers.items()}


def verify(task, code):
    """Scalar replay, independent of both the bitset and the sampled proof."""
    clocks, size, checked = 0, 0, 0
    live = "word" if task in ("tactical", "evasion") else ""
    isa = alphabet()
    for op, _, _ in code[:-1]:
        size += 2+(isa[op][1] if op != live else 0)
        live = op
    for x in range(WORDS):
        want = oracle(task, x)
        if want is None:
            continue
        checked += 1
        live = "word" if task in ("tactical", "evasion") else ""
        label = code[-1][2]
        for op, cond, action in code[:-1]:
            if op != live:
                clocks += isa[op][0]
                live = op
            if test(op, x)[cond]:
                label = action
                clocks += 10
                break
            clocks += 8
        assert label == want, (x, code)
    return clocks, size, checked


def solve(task, arm, frozen=None):
    """Growth uses all complete columns. Directed initially sees one
    example per action and refines the cheapest wrong parent. The hybrid
    asks for matching tests and proves those *before* growing a parent.
    """
    stats = Counter()
    start, wall = time.process_time_ns(), time.perf_counter_ns()
    words, costs = domain(task), alphabet()
    labels = tuple(words)
    if frozen is not None:
        costs = {op: costs[op] for op in frozen}
    tests = tuple((op, cond) for op in costs for cond in test(op, 0))
    failures = []
    examples = {k: {first(v)} for k, v in words.items()}
    incoming = "word" if task in ("tactical", "evasion") else ""

    @lru_cache(None)
    def truth(op, cond):
        stats["tables"] += 1
        return mask(op, cond)

    @lru_cache(None)
    def observed(op, cond, x):
        stats["evaluations"] += 1
        return test(op, x)[cond]

    def refute(op, cond, action, left):
        bits = truth(op, cond)
        for k in left:
            wrong = words[k] & (~bits if k == action else bits)
            if wrong:
                x = first(wrong)
                assert x not in examples[k]
                examples[k].add(x)
                failures.append([op, cond, action, k, x])
                return True
        return False

    @lru_cache(None)
    def candidates(left):
        for_action = []
        for op, cond in tests:
            stats["clauses"] += 1
            if arm in ("grow", "reuse"):
                taken = truth(op, cond) & sum(words[k] for k in left)
                action = next((k for k in left if taken == words[k]), None)
                if action is None:
                    continue
            else:
                yes = [k for k in left if observed(op, cond, first(words[k]))]
                if len(yes) != 1:
                    continue
                action, = yes
                if any(observed(op, cond, x) != (k == action) for k in left for x in examples[k]):
                    continue
                if arm == "hybrid" and refute(op, cond, action, left):
                    continue
            for_action.append((op, cond, action))
        return for_action

    # Each transition removes exactly one class. Equal outstanding classes
    # and live flags have identical future prices. A complete class has the
    # same weight even when the learning arm has only seen one example.
    @lru_cache(None)
    def parent(left, live):
        stats["states"] += 1
        if len(left) == 1:
            return 0, 0, (("", "", left[0]),)
        count = sum(words[k].bit_count() for k in left)
        best = None
        for op, cond, action in candidates(left):
            stats["joins"] += 1
            tail = parent(tuple(k for k in left if k != action), op)
            if tail is None:
                continue
            cycles, size = costs[op] if live != op else (0, 0)
            t = tail[0]+(cycles+8)*count+2*words[action].bit_count()
            choice = (t, tail[1]+size+2, ((op, cond, action),)+tail[2])
            best = min(best or choice, choice)
        return best

    while True:
        stats["rounds"] += 1
        result = parent(labels, incoming)
        assert result, (task, arm, frozen)
        ticks, size, code = result
        left = list(labels)
        for op, cond, action in code[:-1]:
            if refute(op, cond, action, left):
                assert arm == "directed"
                stats["parent_hits"] += parent.cache_info().hits
                parent.cache_clear()
                candidates.cache_clear()
                break
            left.remove(action)
        else:
            break
    stats["parent_hits"] += parent.cache_info().hits
    stats["fact_hits"] = truth.cache_info().hits+observed.cache_info().hits
    t = time.perf_counter_ns()
    a, b, checked = verify(task, code)
    assert (a, b) == (ticks, size)
    stop = time.perf_counter_ns()
    return dict(task=task, arm=arm, tests=len(tests), stats=stats, failures=failures, checked=checked,
                clocks=ticks, size=size, code=code, proof_wall_ns=stop-t,
                first_wall_ns=stop-wall, cpu_ns=time.process_time_ns()-start,
                rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def audit(data):
    for task, trials in data.items():
        assert len({(r["clocks"], r["size"]) for a, r in trials.items() if a != "reuse"}) == 1
        for arm, r in trials.items():
            assert r["task"] == task and r["arm"] == arm
            assert verify(task, r["code"]) == (r["clocks"], r["size"], r["checked"])
            for op, cond, action, k, x in r["failures"]:
                assert oracle(task, x) == k and test(op, x)[cond] != (action == k)
            if arm == "reuse":
                assert {p[0] for p in r["code"]} <= {p[0] for p in data["tactical"]["grow"]["code"]}


def run():
    data = {}
    for task in TASKS:
        record = data[task] = {}
        for arm in ("grow", "directed", "hybrid", *(("reuse",) if task == "evasion" else ())):
            ops = None
            if arm == "reuse":
                ops = sorted({p[0] for p in data["tactical"]["grow"]["code"][:-1]})
            cmd = [sys.executable, "-B", __file__, task, arm, json.dumps(ops)]
            r = record[arm] = json.loads(sp.check_output(cmd))
            print(task, arm, r["clocks"], r["size"], r["stats"]["joins"], len(r["failures"]),
                  round(r["cpu_ns"]/1e6, 1), "ms", flush=True)
    return data


if __name__ == "__main__":
    if len(sys.argv) == 4:
        resource.setrlimit(resource.RLIMIT_CPU, (120, 120))
        resource.setrlimit(resource.RLIMIT_AS, (256 << 20, 256 << 20))
        r = solve(sys.argv[1], sys.argv[2], json.loads(sys.argv[3]))
        r["rss_kib"] = next(int(l.split()[1]) for l in Path("/proc/self/status").read_text().splitlines()
                            if l.startswith("VmHWM:"))
        print(json.dumps(r))
    else:
        from lab_next import OUT, init, save
        init()
        results = run()
        audit(results)
        save(OUT/"splits.json", results)
