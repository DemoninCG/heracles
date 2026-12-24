"""Validate every real install at capture; independently replay all selection decisions."""
from collections import Counter
import gzip
import json
from pathlib import Path
import shutil
import sys
import tempfile

import dominance
from dominance import f, grid
from grid import (GRID, HERE, KEYS, PAIRS, PLAYER, WORK, bundle, c, digest, lab, load,
                  o, read, relink, seal_relink)
import restore_product as player
from audit_contracts import hashes

LOCK = "a8342f3c72bfd272a728287145aea5683a51c40102fc5a3f40a786f15592449c"
RECORDS = HERE/"installs"
HASH = "edf7e0dc17c1b78ecbe97aeca40aceaf23210487a7588379fd61849a7a13c57b"


def raw(root):
    return json.loads(gzip.decompress((root/"cells.json.gz").read_bytes()))


def verify_inputs(train, cells, collect):
    assemblies = cells["builds"]
    protocol = read(seal_relink, "protocol")
    assert assemblies["00"]["object"] == protocol["common"][str(relink.COMMON[1])]
    assert len({v["object"] for v in assemblies.values()}) == len(PAIRS)
    assert all(len(v["times"]) == 3 and sum(v["times"][:2]) > 0 for v in assemblies.values())
    with tempfile.TemporaryDirectory(dir=c.OUT) as tmp:
        assert grid.assembly(Path(tmp)) == {k: v["source"] for k, v in assemblies.items()}
    prior = read(seal_relink, "report")["joined"]["rows"]
    assert all(r["total"] == prior[k]["resource_bytes"] for k, r in train["callers"].items())
    if collect:
        assert c.training() == train
        assert all(digest(GRID/"assembly"/(k+".obj")) == v["object"] for k, v in assemblies.items())
    caller_price = read(bundle.callers, "prediction")["predicted"]
    for k, v in train["callers"].items():
        assert v["clocks"] == caller_price[k]["clocks"] and v["local"] == caller_price[k]["bytes"]
    rows = cells["rows"]
    assert set(rows) == {k+s for k in KEYS for s in PAIRS[1:]}
    assert cells["cpu"] == round(sum(sum(r["record"]["times"][:2]) for r in rows.values()), 3)
    applications = {v["application"] for v in prior.values()}
    for key, row in rows.items():
        record = row["record"]
        assert record["object"] == protocol["emitted"][key[:2]]
        assert len(record["times"]) == 3 and sum(record["times"][:2]) > 0
        assert row["parts"]["total"] == record["resource_bytes"] <= 157184
        applications.add(record["application"])
        if collect:
            src = GRID/key[2:]/key[:2]
            seal_relink.check_disk(src, record)
            assert c.parts(src) == row["parts"]
    assert len(applications) == len(c.ALL)
    # Independent unity compile and independently applied edits in P13a.
    original = read(player, PLAYER+"-checked")
    measured = original["panel"]["build"]
    assert assemblies["rv"]["source"] == original["sources"]["heracles/mac/m68k_hot.S"]
    match = rows["77rv"]["record"]
    assert measured["application"] == match["application"] and measured["bytes"] == match["resource_bytes"]
    if collect:
        disk = (c.OUT/(PLAYER+"-"+bundle.ARM)/"mac.dsk").read_bytes()
        assert o.sha(disk) == measured["disk"] and relink.normalized(disk) == match["normalized"]
        seal_relink.match((GRID/"rv/77/mac.dsk").read_bytes(), disk)
    print("Distinct installed applications", len(applications), "matched 77rv", match["normalized"])


def direct(train, pred, rows, result):
    """No breakpoint sweep. Compare integer-by-integer to detect endpoint errors."""
    actual = {**{k+"00": v["total"] for k, v in train["callers"].items()},
              **{k: r["record"]["resource_bytes"] for k, r in rows.items()}}
    prices = {name: {k: v[name] for k, v in pred["cells"].items()} for name in ("local", "sum", "aligned")}
    objective = {k: v["cost"] for k, v in pred["cells"].items()}
    caps = range(result["low"], result["high"]+1)
    for name, table in prices.items():
        errors = result["accuracy"]["held_out"][name]
        yes = no = 0
        for k in rows:
            yes += sum(table[k] <= b < actual[k] for b in caps)
            no += sum(actual[k] <= b < table[k] for b in caps)
        assert yes == errors["false_fit"] and no == errors["false_reject"]
    for group, settings in (("joint", [None]), ("fixed", KEYS)):
        reports = result[group]
        counts = {name: Counter() for name in reports}
        loss = Counter()
        for ctx in settings:
            keys = list(actual) if not ctx else [ctx+s for s in PAIRS]
            def rank(menu, table):
                return sorted((objective[k], table[k], k) for k in menu)
            orders = {name: rank(keys, v) for name, v in prices.items()}
            for name, axes in result["axes"].items():
                orders[name] = rank([k for k in keys if all(k[i] in axes[i]
                                     for i in range(2 if ctx else 0, 4))], actual)
            oracle = rank(keys, actual)
            for b in caps:
                best = next((k for _, size, k in oracle if size <= b), None)
                for name, order in orders.items():
                    chosen = next((k for _, size, k in order if size <= b), None)
                    if chosen == best:
                        status = "same" if best else "empty"
                    elif not chosen:
                        status = "missed"
                    elif actual[chosen] > b:
                        status = "infeasible"
                    else:
                        diff = objective[chosen]-objective[best]
                        assert diff >= 0
                        loss[name] = max(loss[name], diff)
                        status = "lost" if diff else "tie"
                    counts[name][status] += 1
        assert all(counts[k] == v["counts"] and loss[k] == v["max_loss"] for k, v in reports.items())


def evaluate(root, collect=False):
    train, pred = grid.predictions(root)
    cells = raw(root)
    assert digest(root/"grid-lock.json") == LOCK
    assert load(root/"grid-lock.json") == grid.protocol() == cells["protocol"]
    verify_inputs(train, cells, collect)
    report = f.experiment(train, pred, cells["rows"])
    direct(train, pred, cells["rows"], report)
    f.describe(report)
    reduction = dominance.evaluate(train, pred, cells["rows"])
    return dict(layout=report, pruning=reduction, player=player.HASH,
                methods={n: digest(HERE/n) for n in ("frontier.py", "dominance.py", "dominance.md")})


if __name__ == "__main__":
    o.guarded()
    c.OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] == ["freeze"]:
        o.weave.init()
        assert not RECORDS.exists()
        with tempfile.TemporaryDirectory(dir=WORK) as tmp:
            root = Path(tmp)/"installs"
            root.mkdir()
            for name in ("lock", "training", "forecast", "grid-lock"):
                shutil.copyfile(WORK/(name+".json"), root/(name+".json"))
            (root/"cells.json.gz").write_bytes(gzip.compress((WORK/"cells.json").read_bytes(), mtime=0))
            o.save(root/"report.json", evaluate(root, True))
            o.save(root/"hashes.json", hashes(root))
            root.rename(RECORDS)
            print("Grid manifest", digest(RECORDS/"hashes.json"))
    else:
        assert not sys.argv[1:]
        assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
        assert evaluate(RECORDS) == load(RECORDS/"report.json")
