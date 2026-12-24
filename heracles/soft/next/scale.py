"""N1 optimizer scaling. Standalone workers; no numpy, compiler or guest in the budgets."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import resource
import subprocess as sp
import sys
import time

from flow import Contract, atoms, backward, cost, directed, execute, lookup, satisfies, step


class Index:
    """One depth-one producer library; build projections when first requested."""
    def __init__(self, task, alphabet, stats):
        self.stats = stats
        self.tables = {}
        self.states = [(task.start, ())]
        for ins in alphabet:
            out = step(task.start, ins)
            if out is not None:
                self.states.append((out, (ins,)))

    def find(self, need):
        keys = frozenset(need)
        if keys not in self.tables:
            projection = tuple(need)
            table = defaultdict(list)
            for state, prefix in self.states:
                table[tuple(lookup(state, s) for s in projection)].append(prefix)
            self.tables[keys] = projection, table
            self.stats["indexed"] += len(self.states)
        else:
            self.stats["hits"] += 1
        projection, table = self.tables[keys]
        return table.get(tuple(need[k] for k in projection), ())


def meet(task, stats, match, indexed, depth=3):
    """Backward suffix and forward producer. Baseline checks the Cartesian
    product of the same legal suffix requests and the same producers."""
    alphabet = tuple(atoms(task))
    index = Index(task, alphabet, stats)
    goal = task.request()
    front = [(goal, ())]
    for n in range(depth):
        new = []
        for need, tail in front:
            candidates = index.find(need) if indexed else (
                p for state, p in index.states if satisfies(state, need))
            stats["cartesian"] += len(index.states)
            if not indexed:
                stats["pairs"] += len(index.states)
            for prefix in candidates:
                if not prefix and tail:
                    continue  # already seen with one fewer suffix instruction
                if indexed:
                    stats["pairs"] += 1
                match(prefix+tail)
            if n+1 < depth:
                for ins in alphabet:
                    stats["attempts"] += 1
                    request = backward(task, need, ins)
                    if request is not None:
                        new.append((request, (ins,)+tail))
        front = new


def grow(task, stats, match, depth=3):
    """Cold forward growth, including partial-register alternatives."""
    alphabet = tuple(atoms(task))
    need = task.request()
    def walk(state, code):
        for ins in alphabet:
            stats["attempts"] += 1
            out = step(state, ins)
            if out is None:
                continue
            stats["pairs"] += 1
            if satisfies(out, need):
                match(code+(ins,))
            if len(code)+1 < depth:
                walk(out, code+(ins,))
    walk(task.start, ())


def task_for(name, regs):
    # Handoff after a last arithmetic instruction. The relocation task
    # forces an additional register move. Q uses the same high and score
    # registers with a live TT move and an additional singleton exit.
    if name == "save":
        return Contract(4, regs, 0, 0, "N", protected=tuple(range(1, regs)))
    if name == "rename":
        return Contract(2, regs, 0, regs-1, "NZV", 1)
    if name == "main":
        return Contract(2, 8, 1, 1, "NZV", 6, (0, 7))
    if name == "q":
        return Contract(2, 8, 1, 1, "NZV", 6, (0, 4, 7))
    raise KeyError(name)


def worker(arm, name, n, library):
    resource.setrlimit(resource.RLIMIT_AS, (256 << 20, 256 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (120, 120))
    start, wall = time.process_time_ns(), time.perf_counter_ns()
    task = task_for(name, n)
    need = task.request()
    stats = dict(hits=0, attempts=0, pairs=0, cartesian=0, indexed=0, proof_ns=0, matches=0)
    best = None
    valid = set()

    def match(code):
        nonlocal best
        t = time.process_time_ns()
        assert satisfies(execute(task.start, code), need)
        stats["proof_ns"] += time.process_time_ns()-t
        stats["matches"] += 1
        if best is None:
            stats["first_ns"] = time.process_time_ns()-start
            stats["first_wall_ns"] = time.perf_counter_ns()-wall
        best = min(best or (cost(code), code), (cost(code), code))
        valid.add(code)

    if arm == "grow":
        grow(task, stats, match)
    elif arm == "directed":
        directed(task, stats=stats, match=match)
    elif arm in ("scan", "hybrid"):
        meet(task, stats, match, arm == "hybrid")
    elif arm == "reuse":
        # Recheck the actual new contract; in particular D4 is now live.
        # A mandatory store plus one comparison is a tight lower bound.
        code = tuple(map(tuple, json.loads(library)))
        match(code)
        stats["hits"] += 1
        assert cost(code) == (12, 4) and task.compare >= 0 and task.width == 2
    else:
        raise ValueError(arm)
    assert best
    # Read the worker's own high-water mark. getrusage can include the
    # larger parent's pre-exec footprint after fork.
    peak = next(int(row.split()[1]) for row in Path("/proc/self/status").read_text().splitlines()
                if row.startswith("VmHWM:"))
    stats.update(arm=arm, task=name, regs=n, best=best, unique=len(valid),
                 fingerprint=hashlib.sha256(repr(sorted(valid)).encode()).hexdigest(),
                 rss_kib=peak,
                 cpu_ns=time.process_time_ns()-start, wall_ns=time.perf_counter_ns()-wall)
    print(json.dumps(stats))


def experiment(out):
    # Costlier exhaustive coverage is deliberate: compare *every* feasible
    # program for tiny registers. Larger cold runs stop at the same depth,
    # with the same independent per-arm limits. Do not time a timeout as a win.
    results = {}
    frozen_program = None
    for name, n in [("save", 2), ("rename", 3), ("rename", 4), ("rename", 6),
                    ("main", 8), ("q", 8)]:
        key = f"{name}-{n}"
        record = results[key] = {}
        arms = ["grow", "scan", "hybrid", "directed"]
        if name == "q":
            arms = ["scan", "hybrid", "directed", "reuse"]
        for arm in arms:
            cmd = [sys.executable, "-B", __file__, arm, name, str(n), json.dumps(frozen_program)]
            p = sp.run(cmd, capture_output=True, text=True)
            if p.returncode in (-9, -24) or (p.returncode and "MemoryError" in p.stderr):
                record[arm] = dict(unresolved=True, status=p.returncode)
                continue
            if p.returncode:
                raise RuntimeError(p.stderr)
            r = record[arm] = json.loads(p.stdout)
            print(key, arm, r["attempts"], r["pairs"], r["hits"], r["unique"], r["best"][0],
                  round(r["cpu_ns"]/1e6, 3), "ms", r["rss_kib"], "KiB", flush=True)
        check(record)
        if name == "main":
            frozen_program = record["directed"]["best"][1]
        out.write_text(json.dumps(results, indent=2)+"\n")


def check(record):
    done = {k: v for k, v in record.items() if not v.get("unresolved")}
    assert len({tuple(r["best"][0]) for r in done.values()}) == 1
    assert len({r["fingerprint"] for k, r in done.items() if k in ("grow", "scan", "hybrid")}) == 1
    for r in done.values():
        t = task_for(r["task"], r["regs"])
        assert satisfies(execute(t.start, r["best"][1]), t.request())
        assert cost(r["best"][1]) == tuple(r["best"][0])
        assert 0 <= r["first_ns"] <= r["cpu_ns"] and r["rss_kib"] <= 256*1024, r
        assert 0 < r["first_wall_ns"] <= r["wall_ns"]


if __name__ == "__main__":
    if len(sys.argv) == 5:
        worker(sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4])
    else:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from player import OUT, guarded
        guarded()
        experiment(OUT/"next/scale.json")
