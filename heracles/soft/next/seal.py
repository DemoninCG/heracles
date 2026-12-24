"""Seal N1 records once, replay the decisions, or reproduce the actual disks."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile

from restore_next import MANIFEST, SEALED, TARGETS, extract, inventory, sources
from lab_next import (HERE, OUT, PANEL, PLAYER, WIDE, bench, binary, digest, directory, disks,
                      init, installed, load, reference, rematched, save, verify_rebuild)
from player import W2, guarded
import anchors
import census
import checks
import context
import gates
import generate
import neural
import pass68
import reader
import scale
import splits
import windows


RECORDS = ("census", "calibration", "main", "neural", "transfer", "blocks", "reduce",
           "picks", "entries", "views", "p1-views", "reader", "windows", "scale",
           "splits", "sweep", "context", "auto")
EXTRA = {PLAYER: ("control", "producer", "joined", "p1-control", "p1-joined"),
         WIDE: ("control", "scalar8", "combined", "joined", "p1-control", "p1-batch", "p1-joined")}


def canon(x):
    return json.loads(json.dumps(x))


def kernels(folder, player, arm, records):
    expected = {}
    if arm.endswith("joined"):
        expected.update(load(records/"entries.json")["signatures"])
    if player == WIDE:
        expected.update(load(records/"views.json")["signatures"])
        pair = bytes.fromhex(load(records/"census.json")[WIDE]["code"]["pair"])
        tail = reader.body(pair)
        assert binary(folder, "n1_sync")[1].endswith(tail)
        assert (folder/"mac.dsk").read_bytes().count(tail) == 1
    actual = {k: checks.normalized(folder, k) for k in expected}
    assert actual == expected
    return actual


def collect(dest):
    for key in RECORDS:
        shutil.copyfile(OUT/(key+".json"), dest/(key+".json"))
    panels = {p: {a: load(directory(p, a)/"screen.json") for a in arms} for p, arms in EXTRA.items()}
    save(dest/"panels.json", panels)
    save(dest/"prototypes.json", {p: load(directory(p, a)/"result.json")
                                  for p, a in ((PLAYER, "grown"), (WIDE, "combined"))})
    for player, arms in TARGETS.items():
        assert census.check_link(directory(player, "control"), player) == load(dest/"census.json")[player]["code"]
        for arm in arms:
            d = directory(player, arm)
            row = load(d/"result.json")
            assert digest(d/"mac.dsk") == row["jit"]["disk"]
            assert installed(d) == row["installed"] and bench.application(d) == row["jit"]["application"]
            assert digest(d/"uci") == row["jit"]["uci"] and digest(d/"probe") == row["jit"]["host"]
            row["kernels"] = kernels(d, player, arm, dest)
            row["runtime"] = checks.installed_state(d, arm.endswith("joined"))
            row["sources"] = bench.manifest(d)["source"]
            assert row["sources"] == bench.manifest(directory(player, arm+"-mem"))["source"]
            assert digest(d/"changes.patch") == row["jit"]["patch"]
            if not arm.startswith("p1-"):
                shutil.copyfile(d/"changes.patch", dest/(d.name+".patch"))
            save(dest/(d.name+".json"), row)
    save(dest/"hashes.json", {p.name: digest(p) for p in sorted(dest.iterdir())})


def compiler(folder):
    data = load(folder/"census.json")
    for player, row in data.items():
        assert row["budget"] == census.price(player, row["events"], row["base"]["ticks"])
        assert row["budget"]["advances"]
    assert canon(anchors.run()) == load(folder/"calibration.json")
    assert canon(neural.nominate(data[WIDE])) == load(folder/"blocks.json")
    assert canon(generate.reduce_plan(data[PLAYER]["budget"]["counts"])) == load(folder/"reduce.json")
    assert canon(dict(controls=windows.rejects(), **windows.replay())) == load(folder/"windows.json")
    runs = load(folder/"scale.json")
    for group in runs.values():
        scale.check(group)
        # Reconstruct all completed depth-three sets via the fast arm.
        index = group["hybrid"]
        task = scale.task_for(index["task"], index["regs"])
        seen, stats = set(), Counter()
        scale.meet(task, stats, seen.add, True)
        assert hashlib.sha256(repr(sorted(seen)).encode()).hexdigest() == index["fingerprint"]
        assert all(index[k] == v for k, v in stats.items())
        assert tuple(index["best"][0]) == min(map(scale.cost, seen))
    assert runs["main-8"]["directed"]["best"] == runs["q-8"]["reuse"]["best"]
    splits.audit(load(folder/"splits.json"))
    sweep = load(folder/"sweep.json")
    for player, row in load(folder/"context.json").items():
        context.audit(row)
        short = sweep[player]
        assert row["decoded"] == short["disassembled"] == short["barriers"]+short["counts"]["instructions"]
        assert short["application"] == reference(player)["jit"]["application"]
        assert short["hits"]+short["new"] == sum(v for k, v in short["counts"].items() if k.startswith("length"))
    pair = bytes.fromhex(data[WIDE]["code"]["pair"])
    assert pair.hex() == rematched(WIDE)["linked"]["pair_body"]
    assert reader.paths(pair) == load(folder/"reader.json")
    print("Replayed calibration, handoffs, retention, control logic and linked certificates.", flush=True)


def screens(folder):
    panels = load(folder/"panels.json")
    context_data = load(folder/"context.json")
    for player, r in load(folder/"auto.json").items():
        pass68.audit(r, context_data[player])
        base = panels[player]["control"]
        assert all(r["control"][k] == base["build"][k] for k in ("application", "uci", "bytes", "free"))
        assert not gates.wins(r["panel"], base)
        panels[player]["auto"] = r["panel"]
    census_data = load(folder/"census.json")
    for player, key in ((PLAYER, "main"), (PLAYER, "transfer"), (WIDE, "neural")):
        trial = load(folder/(key+".json"))
        rows = trial["arms"]
        pick = min(rows, key=lambda k: (rows[k]["ticks"], rows[k]["build"]["bytes"]))
        assert pick == trial["choice"] and trial["advances"] == gates.wins(rows[pick], panels[player]["control"])
        panels[player].update(rows)
    for player, group in panels.items():
        original = group["control"]
        assert original == census_data[player]["base"]
        for arm, row in group.items():
            ref = rematched(player) if arm.startswith("p1-") else reference(player)
            assert row["inputs"] == original["inputs"] and row["build"]["player"] == player
            assert row["build"]["arm"] == arm and row["build"]["flags"] == ref["jit"]["flags"]
            assert row.get("p1", row["s3"]) == ref["jit"]["disk"]
            assert all(row[k] == original[k] for k in ("gcc", "retro68", "maxplus", "rom", "s3"))
            assert row["ticks"] == sum(r["ticks"] for r in row["suites"].values())
            assert all(row["suites"][s] == dict(original["suites"][s], ticks=row["suites"][s]["ticks"]) for s in PANEL)
            if arm.endswith("control"):
                assert all(row["build"][k] == ref["jit"][k] for k in ("uci", "application", "free"))
        for prefix in ("", "p1-"):
            base = group[prefix+"control"]
            if player == WIDE:
                assert gates.wins(group[prefix+"batch"], base)
                base = group[prefix+"batch"]
            assert gates.wins(group[prefix+"joined"], base)
    assert not gates.wins(panels[PLAYER]["grown-q"], panels[PLAYER]["grown"])
    for player, rec in load(folder/"prototypes.json").items():
        measurements(player, rec, panels[player][rec["jit"]["arm"]])
    return panels


def measurements(player, report, screen):
    jit, interp, mem = (report[k] for k in ("jit", "interp", "memory"))
    matched = jit["arm"].startswith("p1-")
    ref = rematched(player) if matched else reference(player)
    assert all(jit[k] == v for k, v in screen["build"].items())
    assert report["reference"] == ref["jit"]["disk"] and report["baseline"] == ref["total"]
    assert report["screen"] == ref["screen"] and report["guest_tables"] == ref["guest_tables"]
    assert jit["decoder"] == ref["jit"]["decoder"]
    bank = ref["bank"] if matched else load(W2/"evidence"/(player+".json"))["bank"]
    assert report["bank"] == dict(bank, disk=jit["disk"])
    assert jit["host"] == screen["host"] and jit["disk"] == interp["disk"] == mem["disk"]
    assert report["installed"]["resource_bytes"] == jit["bytes"] <= 157184
    assert jit["free"] >= 0 and mem["free_heap"] > 120*1024
    assert mem["tt"] == jit["tt_bytes"] == interp["tt_bytes"] == 2**21
    assert mem["accelerator_mask"] == ref["memory"]["accelerator_mask"]
    assert mem["guest_perft"] == ref["memory"]["guest_perft"] and min(jit["remaining"].values()) > 0
    assert set(report["startup"]) == {"jit", "interp"} and max(report["startup"].values()) <= 2400
    for key in ("application", "flags", "rom", "maxplus", "host", "free"):
        assert jit[key] == interp[key]
    for mode, record, count in (("jit", jit, 299), ("interp", interp, 51)):
        assert sum(r["searches"] for r in record["suites"].values()) == count
        assert record["suites"].keys() == ref[mode]["suites"].keys()
        for k, row in record["suites"].items():
            assert row == dict(ref[mode]["suites"][k], ticks=row["ticks"])
    total = report["total"]
    assert total == {k: sum(jit["suites"][s][k] for s in PANEL) for k in ("nodes", "ticks")}
    assert total["nodes"] == ref["total"]["nodes"]
    assert report["speed_pct"] == round(100*(ref["total"]["ticks"]/total["ticks"]-1), 5)
    assert report["passes"] and gates.beats_full(report, ref)


def replay(folder):
    if folder == SEALED:
        assert digest(folder/"hashes.json") == MANIFEST
    hashes = load(folder/"hashes.json")
    assert hashes == {p.name: digest(p) for p in folder.iterdir() if p.name != "hashes.json"}
    compiler(folder)
    panels = screens(folder)
    checks_data = {k: load(folder/(k+".json")) for k in ("views", "p1-views", "entries", "picks")}
    for key, row in checks_data.items():
        assert row["source"] == digest(HERE/(key.removeprefix("p1-")+".c"))
        if key == "picks":
            assert row["lists"] == 1152 and row["signature"] == checks_data["entries"]["signatures"]["n1_score"]
        else:
            assert row["totals"] == list(map(sum, zip(*row["cases"].values()))) and all(row["totals"])
    assert checks_data["p1-views"]["cases"] == checks_data["views"]["cases"]
    for player, arms in TARGETS.items():
        for arm in arms:
            report = load(folder/(player+"-"+arm+".json"))
            measurements(player, report, panels[player][arm])
            expected = {}
            state = dict(eval_bytes=256*1024)
            if arm.endswith("joined"):
                expected.update(checks_data["entries"]["signatures"])
                state.update(history_offset=33068)
                state.update({k: hashlib.sha256(v).hexdigest() for k, v in checks.expected_tables(True).items()})
            assert report["runtime"] == state
            if player == WIDE:
                prefix = "p1-" if arm.startswith("p1-") else ""
                expected.update(checks_data[prefix+"views"]["signatures"])
                if arm.endswith("joined"):
                    n = load(folder/(player+"-"+prefix+"batch.json"))
                    assert gates.beats_full(report, n)
            assert report["kernels"] == expected
            with tempfile.TemporaryDirectory(dir=OUT) as tmp:
                root = Path(tmp)
                extract(player, arm, root/"patch", folder)
                src, _ = sources(player, arm, root/"generated")
                gates.finalist(player, arm, folder)(src)
                assert inventory(src) == report["sources"]
            print(player, arm, report["total"]["ticks"], report["speed_pct"], "%", flush=True)


def rebuild():
    for player, arms in TARGETS.items():
        for arm in arms:
            key = player+"-"+arm
            report = load(SEALED/(key+".json"))
            jit = report["jit"]
            with tempfile.TemporaryDirectory(dir=OUT) as tmp:
                root = Path(tmp)
                src, mac = extract(player, arm, root/"sources")
                folder = root/key
                disks.compile_disk(src, folder, jit["flags"], mac)
                verify_rebuild(folder, {**jit, **report["installed"]})
                assert kernels(folder, player, arm, SEALED) == report["kernels"]
                path = OUT/"restored"/(key+".dsk")
                path.parent.mkdir(exist_ok=True)
                if not path.exists():
                    (folder/"tournament.dsk").rename(path)
                assert digest(path) == jit["disk"]
                print(key, digest(path), flush=True)


if __name__ == "__main__":
    guarded()
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:] == ["freeze"]:
        init()
        if SEALED.exists():
            raise FileExistsError(SEALED)
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            records = Path(tmp)/"records"
            records.mkdir()
            collect(records)
            replay(records)
            records.rename(SEALED)
    elif sys.argv[1:] == ["rebuild"]:
        init()
        rebuild()
    elif not sys.argv[1:]:
        replay(SEALED)
    else:
        raise SystemExit("usage: seal.py [freeze | rebuild]")
