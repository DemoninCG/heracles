"""Reproduce P19 synthesis, compare the actual machine programs and replay all gates."""
import difflib
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

import play19 as game
from play19 import (HERE, OUT, PLAYER, WIDE, arm, b, digest, folder, gates, inventory, lab,
                    linked, load, lower, parent, read, save)
import check19
from restore_stencil import HASH, RECORDS, extract
from audit_contracts import hashes
from seal_tiles import verify_build
from profile19 import LOCK


def capture(root, p, k, plan):
    name = p+"-"+k
    d, test = folder(p, k), folder(p, k+"-test")
    r = load(d/"measured.json")
    assert r["panel"] == load(d/"screen.json") and r["panel"]["host"] == digest(d/"probe")
    assert r["oracle"] == load(test/"oracle.json")
    verify_build(d, r["panel"]["build"])
    verify_build(test, r["oracle"]["build"])
    assert linked(d, plan, k) == r["oracle"]["kernels"] == linked(test, plan, k)
    assert game.contracts(d, p) == r["parent_contracts"] and game.live(d, p, k) == r["live"]
    assert lab.bench.manifest(d)["source"] == r["sources"]
    shutil.copyfile(d/"changes.patch", root/(name+".patch"))
    shutil.copyfile(d/"measured.json", root/(name+"-panel.json"))


def panel(root, p, k, plan):
    name = p+"-"+k
    row = load(root/(name+"-panel.json"))
    trial, oracle = row["panel"], row["oracle"]
    build = trial["build"]
    assert build["arm"] == arm(k) and build["player"] == p
    assert build["bytes"] <= 157184 and build["free"] >= 0
    assert oracle["build"]["arm"] == arm(k+"-test") and oracle["build"]["player"] == p
    assert oracle["synthetic"] == [1280, 1280] and oracle["cases"] == check19.CONTROL["cases"]
    assert oracle["kernels"] == check19.expected(plan, k, *map(bytes.fromhex, plan["original"]))
    delta = root/(name+".patch")
    assert build["patch"] == digest(delta) and row["hunk"] == b.hunk(delta)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, flags = parent.extract(p, Path(tmp)/"tree")
        filename = "heracles/mac/m68k_hot.S"
        f = src.parent/filename
        orig = f.read_text().splitlines(True)
        lower.generate(src, plan, k)
        change = difflib.unified_diff(orig, f.read_text().splitlines(True), "a/"+filename, "b/"+filename)
        assert "".join(change) == delta.read_text()
        assert build["mac_flags"] == flags and inventory(src) == row["sources"]
    prev = read(parent, p+"-checked")
    assert row["parent_contracts"] == digest(parent.RECORDS/(p+"-checked.json"))
    prior = prev["live"]
    assert row["live"] == dict(prior, bank=dict(prior["bank"], disk=build["disk"]))
    b.assemble.match(trial, prev["panel"])
    assert trial["host"] == prev["panel"]["host"] and build["uci"] == prev["panel"]["build"]["uci"]
    assert row["passed"] == gates.wins(trial, prev["panel"])
    print(name, "ticks", trial["ticks"], "installed", build["bytes"], "pass", row["passed"], flush=True)
    return row


def full(root, p, k, row, collect):
    name = p+"-"+k
    d = folder(p, k)
    if collect:
        shutil.copyfile(d/"decision.json", root/(name+"-decision.json"))
    decision = load(root/(name+"-decision.json"))
    if not row["passed"]:
        assert decision == dict(passed=False, stop="panel")
        return None
    if collect:
        mem = folder(p, k+"-mem")
        full = load(d/"full.json")
        assert full["installed"] == lab.installed(d)
        assert full["sources"] == lab.bench.manifest(mem)["source"]
        assert full["memory"]["diagnostic"] == digest(mem/"mac.dsk")
        assert full["jit"]["patch"] == digest(mem/"changes.patch")
        assert full["diagnostic"] == dict(resource_bytes=lab.installed(mem)["resource_bytes"],
                                          free=lab.bench.manifest(mem)["free"])
        save(root/(name+".json"), full)
    result = load(root/(name+".json"))
    assert result["sources"] == row["sources"]
    b.assemble.check_full(p, result, row["panel"], representation=row["live"])
    assert decision == game.score(p, result, row)
    return result if decision["passed"] else None


def evaluate(root, collect=False, short=False):
    if collect:
        for stem in ("protocol", "choice", "traffic", "plans"):
            shutil.copyfile(OUT/(stem+".json"), root/(stem+".json"))
    assert digest(root/"protocol.json") == LOCK and load(root/"protocol.json") == game.protocol(root)
    plan = load(root/"plans.json")
    assert plan == game.solve(root, plan["original"])
    if collect:
        assert plan["original"] == check19.original(OUT.parent/"product"/(PLAYER+"-"+b.ARM))
    rows, qualified, increments = {}, {}, {}
    times = list(lower.ARMS)
    for p in (PLAYER, WIDE):
        rows[p] = {}
        for k in lower.ARMS if p == PLAYER else qualified[PLAYER]:
            if collect:
                capture(root, p, k, plan)
            rows[p][k] = panel(root, p, k, plan)
        choice = game.decide(rows[PLAYER], LOCK)
        assert choice == load(root/"choice.json")
        if short:
            return
        completed = {}
        for k in choice["advance"] if p == PLAYER else qualified[PLAYER]:
            assert rows[p][k]["hunk"] == choice["hunks"][k]
            r = full(root, p, k, rows[p][k], collect)
            times.append(p+"-"+k)
            if r:
                completed[k] = r
        qualified[p] = list(completed)
        if len(completed) == 2:
            win, control = completed
            assert control == "direct"
            a, c = completed.values()
            increments[p] = dict(panel=gates.wins(rows[p][win]["panel"], rows[p][control]["panel"]),
                                 full=gates.beats_full(a, c), saved=c["total"]["ticks"]-a["total"]["ticks"],
                                 gain=round(100*(c["total"]["ticks"]/a["total"]["ticks"]-1), 5))
    if collect:
        save(root/"times.json", {s: load(OUT/(s+"-time.json"))["seconds"] for s in times})
    wall = load(root/"times.json")
    assert set(times) == set(wall) and min(wall.values()) > 0
    return dict(protocol=LOCK, qualified=qualified, over_direct=increments)


def rebuild(p, k):
    name = p+"-"+k
    full = load(RECORDS/(name+".json"))
    plan = load(RECORDS/"plans.json")
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        root = Path(tmp)/"src"
        sp.run(["python3", "-SB", HERE/"restore_stencil.py", p, k, root], check=True)
        d = Path(tmp)/"rebuilt"
        jit = full["jit"]
        lab.disks.compile_disk(root/"heracles", d, jit["flags"], jit["mac_flags"])
        lab.verify_rebuild(d, {**jit, **full["installed"]})
        row = load(RECORDS/(name+"-panel.json"))
        assert linked(d, plan, k) == row["oracle"]["kernels"]
        assert game.contracts(d, p) == row["parent_contracts"]
        disk = OUT/"restored"/(name+".dsk")
        disk.parent.mkdir(exist_ok=True)
        if not disk.exists():
            (d/"tournament.dsk").rename(disk)
        assert digest(disk) == jit["disk"]
        print(name, digest(disk), flush=True)


if __name__ == "__main__":
    b.weave.guarded()
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] in (["panels"], ["freeze"]):
        game.init()
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)/"evidence"
            root.mkdir()
            selection = evaluate(root, True, sys.argv[1:] == ["panels"])
            if selection is not None:
                assert not RECORDS.exists()
                save(root/"selection.json", selection)
                save(root/"hashes.json", hashes(root))
                for p, keys in selection["qualified"].items():
                    for k in keys:
                        extract(p, k, Path(tmp)/(p+"-"+k), root)
                root.rename(RECORDS)
                print("Manifest", digest(RECORDS/"hashes.json"), selection)
    else:
        assert sys.argv[1:] in ([], ["rebuild"])
        assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
        selection = load(RECORDS/"selection.json")
        if len(sys.argv) == 1:
            assert evaluate(RECORDS) == selection
        else:
            game.init()
            for player, keys in selection["qualified"].items():
                for key in keys:
                    rebuild(player, key)
