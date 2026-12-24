"""Replay the old PCs, finite-state checks, source deltas, actual builds and P21 decisions."""
import difflib
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
from unittest.mock import patch

import play21 as game
from play21 import (HERE, KEY, OUT, PLAYER, WIDE, arm, b, control, digest, folder, gates, lab, linked, load,
                    lower, parent, save, solve)
from restore_filters import HASH, RECORDS, extract, inventory
from words21 import expected
from check21 import check19, reference
import seal19
from seal19 import hashes

LOCK = "3b67e3b0e7f06905c5954f1f02765c11adba84d4782df19d5003b6b6b3ffab95"


def panel(root, p, k, plan):
    name = p+"-"+k
    row = load(root/(name+"-panel.json"))
    trial, oracle = row["panel"], row["oracle"]
    build = trial["build"]
    assert (build["player"], build["arm"]) == (p, arm(k))
    assert build["bytes"] <= 157184 and build["free"] >= 0
    assert (oracle["build"]["player"], oracle["build"]["arm"]) == (p, arm(k+"-test"))
    assert oracle["kernels"] == expected(plan, k) and oracle["cases"] == check19.CONTROL["cases"]
    assert oracle["synthetic"] == [1280, 1280] and oracle["pawns"] == [1536, 1536]
    delta = root/(name+".patch")
    assert build["patch"] == digest(delta) and row["hunk"] == b.hunk(delta)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, flags = parent.extract(p, KEY, Path(tmp)/"tree")
        filename = "heracles/mac/m68k_hot.S"
        f = src.parent/filename
        original = f.read_text().splitlines(True)
        lower.generate(src, plan, k)
        change = difflib.unified_diff(original, f.read_text().splitlines(True), "a/"+filename, "b/"+filename)
        assert "".join(change) == delta.read_text()
        assert build["mac_flags"] == flags and inventory(src) == row["sources"]
    before = control(p)
    assert oracle["original"] == before["oracle"]["kernels"]["n1_gen"]["code"]
    assert row["parent_contracts"] == before["parent_contracts"]
    state = before["live"]
    assert row["live"] == dict(state, bank=dict(state["bank"], disk=build["disk"]))
    ref = before["panel"]
    b.assemble.match(trial, ref)
    assert build["uci"] == ref["build"]["uci"] and trial["host"] == ref["host"]
    assert row["passed"] == gates.wins(trial, ref)
    print(name, trial["ticks"], build["bytes"], row["passed"], flush=True)
    return row


def evaluate(root, collect=False):
    if collect:
        for k in ("protocol", "traffic", "plan", "choice"):
            shutil.copyfile(OUT/(k+".json"), root/(k+".json"))
    assert digest(root/"protocol.json") == LOCK and load(root/"protocol.json") == game.protocol(root)
    plan = load(root/"plan.json")
    assert solve(root) == plan
    choice = load(root/"choice.json")
    times, qualified, increments = {}, {}, {}
    with patch.multiple(seal19, game=game, linked=linked, folder=folder):
        for p in (PLAYER, WIDE):
            rows, completed = {}, {}
            for k in lower.ARMS if p == PLAYER else qualified[PLAYER]:
                if collect:
                    seal19.capture(root, p, k, plan)
                    assert reference(folder(p, k+"-test")) == control(p)["oracle"]["kernels"]["n1_gen"]["code"]
                    times[p+"-"+k+"-panel"] = load(folder(p, k)/"panel-time.json")["seconds"]
                rows[k] = panel(root, p, k, plan)
                assert rows[k]["hunk"] == choice["hunks"][k]
            if p == PLAYER:
                assert game.decide(rows, LOCK) == choice
            for k in choice["advance"] if p == PLAYER else qualified[PLAYER]:
                result = seal19.full(root, p, k, rows[k], collect)
                if collect:
                    times[p+"-"+k+"-full"] = load(folder(p, k)/"full-time.json")["seconds"]
                if result:
                    completed[k] = result
            qualified[p] = list(completed)
            if len(completed) == 2:
                winner, other = completed
                a, c = completed.values()
                increments[p] = dict(panel=gates.wins(rows[winner]["panel"], rows[other]["panel"]),
                                     full=gates.beats_full(a, c), saved=c["total"]["ticks"]-a["total"]["ticks"])
    if collect:
        save(root/"times.json", times)
    wall = load(root/"times.json")
    names = {f.stem for f in root.glob("*-panel.json")}
    names.update(f.name.removesuffix("-decision.json")+"-full" for f in root.glob("*-decision.json"))
    assert names == wall.keys() and min(wall.values()) > 0
    return dict(protocol=LOCK, qualified=qualified, incremental=increments)


def rebuild(p, k):
    name = p+"-"+k
    full = load(RECORDS/(name+".json"))
    row = load(RECORDS/(name+"-panel.json"))
    plan = load(RECORDS/"plan.json")
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        root = Path(tmp)/"src"
        sp.run(["python3", "-SB", HERE/"restore_filters.py", p, k, root], check=True)
        d = Path(tmp)/"rebuilt"
        jit = full["jit"]
        lab.disks.compile_disk(root/"heracles", d, jit["flags"], jit["mac_flags"])
        lab.verify_rebuild(d, {**jit, **full["installed"]})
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
    if sys.argv[1:] == ["freeze"]:
        assert not RECORDS.exists()
        game.init()
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)/"evidence"
            root.mkdir()
            selection = evaluate(root, True)
            save(root/"selection.json", selection)
            save(root/"hashes.json", hashes(root))
            for player, keys in selection["qualified"].items():
                for key in keys:
                    extract(player, key, Path(tmp)/(player+"-"+key), root)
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
