"""Audit original-object grouping, sealed forecasts, independent panels and all caps."""
import gzip
import json
from pathlib import Path
import shutil
import sys
import tempfile

import discover as d
from discover import (HERE, INITIAL, KEYS, KNOWN, OUT, PLAYER, digest, grid, lab, load, o, p,
                      read, seal_relink)
import compare
from audit_contracts import hashes

RECORDS = HERE/"evidence"
LOCK = "b4c28d3eb9914ea2aa64d4c26da66539576d8668b36f39c45c63e2539c092a41"
FORECAST = "e5f5592c01974e07338418bd80015736318f01c61b27f131ddc06c2454d40dc5"
HASH = "f8011f23caaecfb2b97205f1462bc5db1df33ed3d7ecc6595e14770cc2619b81"


def compiler(root, collect):
    """Keep actual single-edit donors. Replay held-out signatures via validated P9d."""
    report = read(grid.relink.evidence, "report")
    if collect:
        first = {k: d.original(k, report) for k in INITIAL}
        raw = json.dumps(first, separators=(",", ":")).encode()
        (root/"initial.json.gz").write_bytes(gzip.compress(raw, mtime=0))
    first = json.loads(gzip.decompress((root/"initial.json.gz").read_bytes()))
    assert list(first) == INITIAL
    assert all(o.describe(v) == report["actual"][k] for k, v in first.items())
    plan = d.learn({k: d.images(v) for k, v in first.items()})
    capsule = o.trio.verified(seal_relink, "template.gz")
    files, _ = grid.relink.products(gzip.decompress(capsule.read_bytes()), KEYS)
    images = {}
    for k, raw in files.items():
        obj = o.decode(raw)
        assert o.describe(obj) == report["actual"][k]
        if collect:
            assert obj == d.original(k, report)
        images[k] = d.images(obj)
    assert load(root/"validation.json") == d.check_images(images, plan)
    times = {k: round(sum(report["compile"][k]["times"][:2]), 3) for k in INITIAL}
    print("Original seven compiler CPU", round(sum(times.values()), 3), "footprints", plan["features"]["normalized"])
    return plan, times


def panel_prices(root, collect, records):
    if collect:
        data = {}
        for k in KEYS:
            path = grid.relink.ROOT/"result/joined"/k
            seal_relink.check_disk(path, records[k])
            if k not in KNOWN:
                data[k] = load(OUT/(k+".json"))
        o.save(root/"screens.json", data)
    fresh = load(root/"screens.json")
    assert set(fresh) == set(KEYS)-set(KNOWN) and len(fresh) == 52
    prices = {}
    for k in KEYS:
        if k in KNOWN:
            panel = p.baseline(k)
            assert panel["build"]["application"] == records[k]["application"]
            assert panel["build"]["bytes"] == records[k]["resource_bytes"]
            prices[k] = {s: v["ticks"] for s, v in panel["suites"].items()}
        else:
            v = fresh[k]
            assert v["disk"] == records[k]["disk"] and v["key"] == k and v["protocol"] == LOCK
            assert v["wall"] > 0 and v["tt"] == 2097152
            prices[k] = v["prices"]
        assert set(prices[k]) == set(lab.PANEL) and min(prices[k].values()) > 0
    return prices, sum(v["wall"] for v in fresh.values())


def evaluate(root, collect):
    if collect:
        for file in ("protocol.json", "validation.json", "forecast.json"):
            shutil.copyfile(OUT/file, root/file)
    assert digest(root/"protocol.json") == LOCK and digest(root/"forecast.json") == FORECAST
    records = read(seal_relink, "report")["joined"]["rows"]
    plan, cpu = compiler(root, collect)
    assert load(root/"protocol.json") == d.protocol(plan, records)
    observations, wall = panel_prices(root, collect, records)
    train = {k: observations[k] for k in plan["training"]["detected"]}
    predicted = d.predict(plan["methods"]["detected"], train)
    assert load(root/"forecast.json") == dict(protocol=LOCK, training=train, predicted=predicted)
    print("New screens wall", round(wall, 2), flush=True)
    sizes = {k: v["resource_bytes"] for k, v in records.items()}
    stats = compare.evaluate(plan, observations, sizes)
    return dict(protocol=LOCK, forecast=FORECAST, compiler_cpu=cpu, wall=wall,
                analyzer=digest(HERE/"compare.py"), **stats)


if __name__ == "__main__":
    o.guarded()
    if sys.argv[1:] == ["freeze"]:
        o.weave.init()
        assert not RECORDS.exists()
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)/"evidence"
            root.mkdir()
            o.save(root/"report.json", evaluate(root, True))
            o.save(root/"hashes.json", hashes(root))
            root.rename(RECORDS)
            print("Group manifest", digest(RECORDS/"hashes.json"))
    else:
        assert not sys.argv[1:]
        assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
        assert evaluate(RECORDS, False) == load(RECORDS/"report.json")
