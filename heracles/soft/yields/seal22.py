"""Recover P22 sources, replay the checked panel and full decisions, rebuild qualifiers."""
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
from unittest.mock import patch

import play22 as game
from play22 import (ARMS, HERE, OUT, PLAYER, WIDE, arm, b, comparable, control, digest, folder,
                    gates, lab, links, load, native, read, save, t)
from linked22 import COUNTS, check_picker
from restore_yields import HASH, RECORDS, extract
import seal19
from seal19 import hashes, verify_build

LOCK = "15675a92ba90f1c2072ad7411c78e8f17aaa5e9175bcdf61e9c40f0fb3f1f4bc"


def capture(root, p, k):
    name = p+"-"+k
    for suffix in (".patch", "-panel.json"):
        shutil.copyfile(OUT/(name+suffix), root/(name+suffix))
    d, test = folder(p, k), folder(p, k+"-test")
    row = load(root/(name+"-panel.json"))
    assert row["oracle"] == load(test/"oracle.json")
    verify_build(test, row["oracle"]["build"])
    assert links(test, p) == row["oracle"]["links"]
    if "panel" not in row:
        assert not d.exists()
        return
    assert row == load(d/"measured.json")
    assert row["panel"] == load(d/"screen.json") and digest(d/"probe") == row["panel"]["host"]
    for kind, suffix, record in (("build", "", "links"), ("diagnostic", "-mem", "diagnostic_links")):
        path = folder(p, k+suffix)
        if "refused" in row[kind]:
            assert not path.exists()
            continue
        verify_build(path, row[kind])
        assert links(path, p) == row[record]
        man = lab.bench.manifest(path)
        assert man["source"] == row["sources"] and man["free"] == row[kind]["free"]
    with patch.multiple(t.prev, OUT=OUT, folder=folder):
        assert t.prev.live(d, p, k) == row["live"]


def check_links(p, proof):
    prev = read(t.prev.parent, p+"-checked")["links"]
    assert proof["inherited"] == control(p)["parent_contracts"]
    sites = proof["callers"]["sites"]
    assert {s["edge"] for s in sites} == prev["calls"].keys()
    for key, n in prev["calls"].items():
        assert sum(s["edge"] == key for s in sites) == n
    assert len(proof["picks"]["ab_entry"]) == 3 and len(proof["picks"]["q_entry"]) == 1
    for positions in proof["picks"].values():
        for site in positions:
            assert check_picker.expected("local", *site["regs"]).hex() == site["code"]


def fits(build):
    if "refused" in build:
        assert any("volume full (No space left on device)" in line for line in build["refused"])
        return False
    assert build["bytes"] <= 157184 and build["free"] >= 0
    return True


def panel(root, p, k):
    name = p+"-"+k
    row = load(root/(name+"-panel.json"))
    delta = root/(name+".patch")
    assert delta.exists() and game.source(p, k, delta) == {x: row[x] for x in ("sources", "hunk", "patch")}
    oracle = row["oracle"]
    assert oracle["counts"] == COUNTS and fits(oracle["build"])
    assert (oracle["build"]["player"], oracle["build"]["arm"]) == (p, arm(k+"-test"))
    check_links(p, oracle["links"])
    if not fits(row["build"]):
        assert row["stop"] == "production" and not row["passed"] and "panel" not in row
        return row
    assert comparable(oracle["links"]) == comparable(row["links"])
    ref = control(p)
    expected = ref["live"]
    build, trial = row["build"], row["panel"]
    assert row["live"] == dict(expected, bank=dict(expected["bank"], disk=build["disk"]))
    assert row["seconds"] > 0 and trial["build"] == build
    assert (build["player"], build["arm"], build["patch"]) == (p, arm(k), digest(delta))
    b.assemble.match(trial, ref["panel"])
    assert trial["host"] == ref["panel"]["host"]
    assert all(build[f] == ref["panel"]["build"][f] for f in ("flags", "mac_flags", "uci"))
    assert row["wins"] == gates.wins(trial, ref["panel"])
    diag = row["diagnostic"]
    ok = fits(diag)
    if ok:
        assert diag["patch"] == build["patch"] and diag["mac_flags"] == build["mac_flags"]+["-DMEMDIAG"]
        check_links(p, row["diagnostic_links"])
    assert row["passed"] == (row["wins"] and ok)
    print(name, trial["ticks"], [trial["suites"][s]["ticks"] for s in lab.PANEL],
          build["bytes"], diag.get("bytes"), row["passed"], flush=True)
    return row


def evaluate(root, collect=False):
    if collect:
        for f in ("protocol.json", "choice.json"):
            shutil.copyfile(OUT/f, root/f)
    assert digest(root/"protocol.json") == LOCK and load(root/"protocol.json") == game.protocol()
    choice = load(root/"choice.json")
    qualified, increments = {}, {}
    for p in (PLAYER, WIDE):
        keys = ARMS if p == PLAYER else qualified[PLAYER]
        qualified[p] = []
        if not keys:
            continue
        trace = root/(p+"-native.json")
        prior = root/(p+"-parent-links.json")
        baseline = control(p)
        if collect:
            assert load(OUT/(p+"-preflight.json")) == game.protocol()
            shutil.copyfile(OUT/trace.name, trace)
            d = OUT.parent/"stencil"/(p+"-"+baseline["panel"]["build"]["arm"])
            verify_build(d, baseline["panel"]["build"])
            save(prior, links(d, p))
        else:
            assert native(p, keys) == load(trace)
        old = load(prior)
        check_links(p, old)
        assert old["ab"] == read(t.prev.parent, p+"-checked")["links"]["body"]["ab_entry"]
        rows, full = {}, {}
        for k in keys:
            if collect:
                capture(root, p, k)
            rows[k] = panel(root, p, k)
            assert rows[k]["hunk"] == choice["hunks"][k]
        if p == PLAYER:
            assert choice == game.decide(rows, LOCK)
        for k in choice["advance"] if p == PLAYER else keys:
            if not rows[k]["passed"]:
                continue
            with patch.multiple(seal19, game=game, folder=folder):
                r = seal19.full(root, p, k, rows[k], collect)
            name = p+"-"+k
            result, diag = load(root/(name+".json")), rows[k]["diagnostic"]
            assert result["memory"]["diagnostic"] == diag["disk"]
            assert result["diagnostic"] == dict(resource_bytes=diag["bytes"], free=diag["free"])
            timing = root/(name+"-full-time.json")
            if collect:
                shutil.copyfile(folder(p, k)/"full-time.json", timing)
            assert load(timing)["seconds"] > 0
            if r:
                qualified[p].append(k)
                full[k] = r
        if len(full) == 2:
            winner, single = full
            assert winner == "joint"
            increments[p] = dict(control=single, panel=gates.wins(rows[winner]["panel"], rows[single]["panel"]),
                                 full=gates.beats_full(full[winner], full[single]),
                                 saved=full[single]["total"]["ticks"]-full[winner]["total"]["ticks"])
    return dict(protocol=LOCK, qualified=qualified, incremental=increments)


def rebuild(p, k):
    name = p+"-"+k
    full = load(RECORDS/(name+".json"))
    row = load(RECORDS/(name+"-panel.json"))
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, d = Path(tmp)/"src", Path(tmp)/"rebuilt"
        sp.run(["python3", "-SB", HERE/"restore_yields.py", p, k, src], check=True)
        jit = full["jit"]
        lab.disks.compile_disk(src/"heracles", d, jit["flags"], jit["mac_flags"])
        lab.verify_rebuild(d, {**jit, **full["installed"]})
        assert links(d, p) == row["links"]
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
            for p, keys in selection["qualified"].items():
                for k in keys:
                    rebuild(p, k)
