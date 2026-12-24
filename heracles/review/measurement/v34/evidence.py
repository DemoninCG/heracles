"""Archive complete results and small replay ledgers, never partial scores."""
import gzip
import json
import math
import shutil
import sys

from lab import BOOK, HERE, OUT, REV, digest
from games import DESIGNS, analyze

DEST = HERE/"evidence"
SUITES = ("ordinary", "late", "second")


def load(path):
    return json.loads(path.read_text())


def save(name, obj):
    (DEST/f"{name}.json").write_text(json.dumps(obj, indent=2)+"\n")


def compress(name, path):
    (DEST/f"{name}.jsonl.gz").write_bytes(gzip.compress(path.read_bytes(), mtime=0))


def timing():
    table = {}
    gate = load(OUT/"gate.json")
    assert gate["revision"] == REV and gate["book"] == digest(BOOK)
    save("gate", gate)
    for d in sorted(OUT.iterdir()):
        if not (d/"jit.json").exists():
            continue
        name = d.name
        r = load(d/"jit.json")
        manifest = load(d/"manifest.json")
        assert r["tt_bytes"] == 2097152 and r["disk"] == digest(d/"mac.dsk") == manifest["disk"]
        assert r["flags"] == manifest["flags"] and manifest["uci"] == digest(d/"uci")
        assert sum(v["searches"] for v in r["suites"].values()) == 299
        total = {k: sum(r["suites"][s][k] for s in SUITES) for k in ("nodes", "ticks")}
        rec = dict(**total, uci=manifest["uci"], jit=r)
        for mode in ("profile", "interp", "verify", "stack"):
            if (d/f"{mode}.json").exists():
                extra = load(d/f"{mode}.json")
                assert extra["disk"] == r["disk"]
                if "suites" in extra:
                    for s, item in extra["suites"].items():
                        assert item["trace"] == r["suites"][s]["trace"]
                rec[mode] = extra
        table[name] = rec
    for name, ref in (("fast", "full"), ("key16", "full"), ("disabled", "base")):
        for s, item in table[name]["jit"]["suites"].items():
            assert item["trace"] == table[ref]["jit"]["suites"][s]["trace"]
    assert table["disabled"]["jit"]["application"] == gate["base"]["application"]
    for name, rec in table.items():
        ratio = rec["ticks"]/rec["nodes"] * table["base"]["nodes"]/table["base"]["ticks"]
        rec.update(overhead_pct=round(100*(ratio-1), 4), cost_at_98k=round(141*math.log2(ratio), 2))
        print(name, rec["nodes"], rec["ticks"], rec["overhead_pct"], rec["cost_at_98k"])
    save("guest", table)


def snapshot(stage):
    if stage == "guest":
        timing()
    elif stage == "openings":
        r = load(OUT/"openings.json")
        assert r["book"] == digest(BOOK)
        assert r["I1"]["lines"] == [18500, 19268] and r["R3"]["lines"] == [28000, 28256]
        assert {k: v["rows"] for k, v in r["samples"].items()} == load(DEST/"data.json")["audit"]["distinct"]
        save(stage, r)
    elif stage == "warm":
        from v34.analyze import analyze as observations
        path = OUT/"warm.json.gz"
        result = load(OUT/"warm.json")
        assert json.loads(json.dumps(observations(path))) == result
        save(stage, dict(sha256=digest(path), **result))
        shutil.copy(path, DEST)
    elif stage == "activity":
        result = load(OUT/"activity.json")
        assert result["warm"] == digest(OUT/"warm.json.gz")
        assert result["exact"]["searches"] == 768 and all(v["searches"] == 768 for v in result["changes"].values())
        save(stage, result)
    elif stage == "prices":
        result = load(OUT/"F3/prices.json")
        effects = load(DEST/"F3.json")["effects"]
        assert set(result) == {k for k, v in effects.items() if v["ci95"][0] > 0}
        timing()
        guest = load(DEST/"guest.json")
        for name, row in result.items():
            assert row["uci"] == guest[row["gate"]]["uci"]
            assert row["price"] == guest[row["gate"]]["cost_at_98k"]
            assert row["qualified"] == (effects[name]["elo"] > row["price"])
            assert row["price"] == min(p["price"] for p in row["ports"])
        if sum(row["qualified"] for row in result.values()) > 1:
            ports = load(OUT/"F3/combined.json")
            assert all(row["uci"] == guest[row["gate"]]["uci"] and
                       row["price"] == guest[row["gate"]]["cost_at_98k"] for row in ports)
            save("combined", ports)
        save(stage, result)
    elif stage == "crosscheck":
        record = load(OUT/"crosscheck.json")
        assert all(digest(OUT/k/"uci") == sha for k, sha in record["engines"].items())
        save(stage, record)
    elif stage == "search_audit":
        r = load(OUT/"search_audit.json")
        assert r["warm_source"] == digest(OUT/"warm.json.gz")
        assert r["player"] == digest(OUT/"solo-CONTH+SE/uci")
        assert r["reference"] == digest(OUT/"f3-CONTH+SE/probe")
        assert r["cold"]["searches"] == 128 and r["warm"]["searches"] == 640
        save(stage, r)
    elif stage == "parent_audit":
        r = load(OUT/"parent_audit.json")
        gate = load(DEST/"integrated.json")
        assert r["warm_source"] == digest(OUT/"warm.json.gz")
        assert r["player"] == gate["uci"] and r["probe"] == gate["probe"]
        for group, searches in (("cold", 128), ("warm", 640)):
            assert all(v["searches"] == searches for v in r[group].values())
        save(stage, r)
    elif stage == "quiet_audit":
        r = load(OUT/"quiet_audit.json")
        assert r["warm_source"] == digest(OUT/"warm.json.gz")
        assert r["probe"] == load(OUT/"q32/jit.json")["host"] == digest(OUT/"q32/probe")
        for group, searches in (("cold", 128), ("warm", 640)):
            assert all(v["searches"] == searches for v in r[group].values())
            ref = load(DEST/"warm.json")[group]["q"]["parent"]["32"]
            assert all(r[group]["stock"][key] == ref[key] for key in ("skips", "wrong", "short_by_100"))
        n = sum(r[k]["q32"]["moves_vs_stock"] for k in ("cold", "warm"))
        assert n == load(DEST/"activity.json")["changes"]["q32"]["moves"]
        save(stage, r)
    elif stage == "tempo":
        r = load(OUT/"tempo.json")
        assert r["warm"] == digest(OUT/"warm.json.gz")
        assert all(digest(OUT/k/"uci") == v for k, v in r["engines"].items())
        assert all(v["searches"] == 768 for v in r["iterations"].values())
        save(stage, r)
    elif stage == "data":
        details = {n: load(OUT/"N1"/(n+".json")) for n in ("sample", "labels", "training", "audit")}
        for fn, sha in details["sample"]["hashes"].items():
            assert digest(OUT/"N1"/fn) == sha
        for group in ("check", "old", "warm"):
            assert digest(OUT/"N1"/(group+".epd")) == details["labels"][group]
        save("data", details)
    elif stage == "F3":
        import factorial
        d = OUT/stage
        path = d/"games.jsonl"
        plan = load(d/"design.json")
        rows = sorted(json.loads(s) for s in path.read_text().splitlines())
        assert [[i, x, k] for i, x, k, *_ in rows] == [
            [i, x, k] for i, x in factorial.rows(plan).items() for k in range(2)]
        assert all(r[6:8] == [plan["nodes"]]*2 for r in rows)
        result = factorial.analyze(d/"design.json", path)
        assert result == load(d/"result.json")
        save(stage, dict(plan=plan, ledger=digest(path), gate=load(OUT/"switch/gate.json"), **result))
        compress(stage, path)
    elif stage == "T1":
        d = OUT/stage
        result = load(d/"result.json")
        training = d/"training.jsonl"
        assert digest(training) == result["training"]
        assert load(d/"frozen.json") == result["frozen"]
        assert len(training.read_text().splitlines()) == result["plan"]["batches"]
        for test in result["results"].values():
            if test.get("identical"):
                assert result["frozen"][test["test"]] == result["frozen"][test["base"]]
                continue
            tag = test["test"]+"-"+test["base"]
            path = d/(tag+".jsonl")
            assert digest(path) == test["ledger"]
            cfg = (test["test"], test["base"], test["nodes"], *test["lines"])
            assert all(test[k] == v for k, v in analyze(path, cfg).items())
            compress("T1-"+tag, path)
        save(stage, result)
        compress("T1-training", training)
    elif stage in ("R2", "R3"):
        import rt_match
        path = OUT/(stage+".jsonl")
        result = load(OUT/(stage+".json"))
        assert digest(path) == result["ledger"]
        assert digest(BOOK) == result["book"] and result["disks"] == json.loads(path.read_text().splitlines()[0])["sha256"]
        assert all(result[k] == v for k, v in rt_match.score(path).items())
        save(stage, result)
        compress(stage, path)
    elif stage in ("R2-stops", "R3-stops"):
        record = load(OUT/(stage+".json"))
        result = load(DEST/(record["match"]+".json"))
        assert record["source"] == result["ledger"]
        assert record["turns"] == [a["turns"] for a in result["audit"]]
        assert record["probes"] == [digest(OUT/k/"probe") for k in record["players"]]
        save(stage, record)
    elif stage in DESIGNS or stage == "I1":
        d = OUT/stage
        path = d/"pairs.jsonl"
        result = load(d/"result.json")
        assert digest(path) == result["ledger"] and digest(BOOK) == result["book"]
        assert all(result[k] == v for k, v in analyze(path, stage).items())
        assert all(digest(OUT/k/"uci") == v for k, v in result["engines"].items())
        assert all(result[k] == v for k, v in load(d/"design.json").items())
        if stage == "N4":
            result["transfer"] = load(OUT/"N1/big10.json")
        if stage == "D-tuned":
            result["gate"] = load(OUT/"tuned/gate.json")
        if stage == "N3a":
            save("blends", load(OUT/"blends.json"))
        if stage == "I1":
            choice = load(d/"choice.json")
            assert choice == load(DEST/"choice.json")
            assert choice["player"] == result["test"] and choice["uci"] == result["engines"][result["test"]]
            result["cost"] = choice["cost"]
            result["passed"] = result["ci95"][0] > 0 and result["elo"] > result["cost"]
        save(stage, result)
        compress(stage, path)
    else:
        raise ValueError(stage)


if __name__ == "__main__":
    DEST.mkdir(exist_ok=True)
    for stage in sys.argv[1:]:
        snapshot(stage)
