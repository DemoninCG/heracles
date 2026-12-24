"""P14. Freeze optimal subsets to time before measuring the remaining product."""
from contextlib import closing
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"product"))
import dominance as solver
from dominance import f, grid, load
from grid import PAIRS, PLAYER, WORK, bundle, digest, lab, o, read, seal_relink

OUT = WORK.parents[1]/"portfolio"
CONTEXTS = ("00", "77")
KNOWN = ("0000", "7700", "77rv")
KEYS = [m+k for k in PAIRS for m in CONTEXTS]
NEW = [k for k in KEYS if k not in KNOWN]
BUDGETS = range(1, 7)
GRID_LOCK = "a8342f3c72bfd272a728287145aea5683a51c40102fc5a3f40a786f15592449c"


def schedule(data, baseline, keys):
    """Shortest path over feasible intervals; each new record costs one run."""
    lo, hi = data[baseline][1], max(s for _, s in data.values())
    assert min(s for _, s in data.values()) == lo
    start = data[baseline][0]
    eligible = {k: data[k] for k in keys if data[k][0] < start}
    # A cheaper program may already fit at lo. Allow this first edge to
    # have length zero. Subsequent edges always advance the size.
    states = {baseline: (0, ())}
    best = (start*(hi+1-lo), 0, ())
    plans = {}
    for limit in BUDGETS:
        edges = {}
        for k, (cost, size) in eligible.items():
            possible = [(prefix+data[j][0]*(size-data[j][1]), path+(k,))
                        for j, (prefix, path) in states.items()
                        if (j == baseline or data[j][1] < size) and cost < data[j][0]]
            if possible:
                edges[k] = min(possible)
                paid, path = edges[k]
                best = min(best, (paid+cost*(hi+1-size), limit, path))
        states = edges
        plans[str(limit)] = dict(keys=list(best[2]), sum=best[0])
    return plans


def nominations(train, pred):
    model = solver.sparse(train)
    plans = {}
    for ctx in CONTEXTS:
        baseline = ctx+"00"
        full = {ctx+k: (pred["cells"][ctx+k]["cost"], pred["cells"][ctx+k]["aligned"]) for k in PAIRS}
        eager = f.retained(f.keep(f.axes(train), 0), ctx)
        nested = solver.solve(model, (*ctx, None, None), 2)[0]
        assert all(full[k] == v for k, v in nested.items())
        picks = {name: schedule(full, baseline, keys)
                 for name, keys in (("eager", eager), ("nested", nested), ("all", full))}
        fast = sorted(set(full)-{baseline}, key=lambda k: (*full[k], k))
        picks["fast"] = {str(b): dict(keys=fast[:b]) for b in BUDGETS}
        plans[ctx] = dict(eligible=dict(eager=eager, nested=list(nested)), panels=picks)
    return plans


def baseline(ctx):
    return read(bundle.callers, PLAYER+"-"+ctx+"-panel")["panel"]


def protocol(train, pred, records, grid_lock):
    assert grid_lock == GRID_LOCK and len(NEW) == 27
    ref = baseline("77")
    names = ("maxplus", "rom", "inputs", "host")
    assert all(ref[n] == baseline("00")[n] for n in names)
    return dict(files={p.name: digest(p) for p in (HERE/"plan.md", HERE/"portfolio.py",
                grid.HERE/"dominance.py", grid.HERE/"frontier.py")}, grid=grid_lock,
                forecast=bundle.FORECAST, callers=bundle.callers.HASH, parents=list(KNOWN), fresh=NEW,
                records={k: records[k]["record"]["disk"] for k in KEYS if k[2:] != "00"},
                inputs={n: ref[n] for n in names}, plans=nominations(train, pred))


def references():
    panel = baseline("77")
    probe = o.folder(PLAYER, "77")/"probe"
    assert digest(probe) == panel["host"]
    tasks = {}
    for suite, limit, lines in lab.panel():
        assert panel["inputs"][suite] == [limit, lab.hash_rows(lines)]
        rows = lab.bench.trace(probe, limit, lines)
        assert lab.hash_rows(rows) == panel["suites"][suite]["trace"]
        assert sum(int(v.split()[-1]) for v in rows) == panel["suites"][suite]["nodes"]
        tasks[suite] = (limit, lines, rows)
    return tasks


def check(key, row, records, lock):
    assert row["protocol"] == lock and row["key"] == key and row["wall"] > 0
    assert row["disk"] == records[key]["record"]["disk"] and row["tt"] == 2097152
    ref = baseline(key[:2])["suites"]
    assert row["suites"] == {s: dict(v, ticks=row["suites"][s]["ticks"]) for s, v in ref.items()}
    assert row["ticks"] == sum(v["ticks"] for v in row["suites"].values())
    return row


def run(key, tasks, records, lock):
    directory = grid.GRID/key[2:]/key[:2]
    record = records[key]["record"]
    seal_relink.check_disk(directory, record)
    assert record["object"] == read(seal_relink, "protocol")["emitted"][key[:2]]
    saved = OUT/(key+".json")
    if not saved.exists():
        start = time.monotonic()
        panel = {}
        with closing(lab.bench.guest.HeraclesMacWorker(str(directory/"mac.dsk"), core="jit")) as worker:
            assert worker.tt_bytes == 2097152
            for name, (limit, lines, rows) in tasks.items():
                lab.bench.guest.REF[name] = rows
                ticks = lab.bench.guest.drive(worker, name, limit, lines)
                panel[name] = dict(ticks=ticks, trace=lab.hash_rows(rows),
                                   nodes=sum(int(v.split()[-1]) for v in rows))
        assert digest(directory/"mac.dsk") == record["disk"]
        total = sum(v["ticks"] for v in panel.values())
        row = dict(protocol=lock, key=key, disk=record["disk"], tt=worker.tt_bytes, suites=panel,
                   ticks=total, wall=time.monotonic()-start)
        o.save(saved, check(key, row, records, lock))
    return check(key, load(saved), records, lock)


if __name__ == "__main__":
    assert not sys.argv[1:]
    o.weave.init()
    OUT.mkdir(exist_ok=True)
    train, pred = grid.predictions(WORK)
    cells = load(WORK/"cells.json")
    assert cells["protocol"] == grid.protocol()
    records = cells["rows"]
    for key in NEW:
        assert records[key]["parts"]["total"] == pred["cells"][key]["aligned"]
    path = OUT/"protocol.json"
    o.fixed(path, protocol(train, pred, records, digest(WORK/"grid-lock.json")))
    lock = digest(path)
    print("Portfolio", lock, flush=True)
    tasks = references()
    for key in NEW:
        row = run(key, tasks, records, lock)
        print(key, row["ticks"], round(row["wall"], 2), flush=True)
