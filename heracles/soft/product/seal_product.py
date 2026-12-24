"""Recreate the qualified union and verify stock prices and retained contracts."""
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

import bundle as b
from bundle import (ARM, HERE, OUT, PLAYER, WIDE, assemble, callers, digest, folder, hunk,
                    inventory, lab, load, ports, read, save)
from restore_product import HASH, RECORDS, extract, trio
from audit_contracts import hashes
from seal_tiles import verify_build

PROTOCOL = "52b59eed3f03128451afc2e388c216f2db55092b86ce9fe0937f0aef5a1334bb"


def capture(root, p):
    d, t = folder(p), folder(p, "rv-test")
    r = load(d/"checked.json")
    panel, oracle = r["panel"], r["oracle"]
    assert panel == load(d/"screen.json") and panel["host"] == digest(d/"probe")
    verify_build(d, panel["build"])
    verify_build(t, oracle["build"])
    assert oracle == load(t/"oracle.json")
    assert oracle["kernels"] == b.signatures(t, p) == b.signatures(d, p)
    for name in b.test.NAMES:
        ref = b.checks.normalized(t, "original_"+name)
        for row in ref["refs"]:
            row[1] = row[1].removeprefix("original_")
        assert ref == read(callers, p+"-77-built")["links"]["kernels"][name]
    assert b.links(p, d) == {k: r[k] for k in ("links", "certificates")}
    assert r["sources"] == lab.bench.manifest(d)["source"]
    assert r["live"] == b.live(p, d)
    for name in ("checked", "decision", "time"):
        shutil.copyfile(d/(name+".json"), root/(p+"-"+name+".json"))
    shutil.copyfile(OUT/(p+"-predict.json"), root/(p+"-predict.json"))
    shutil.copyfile(d/"changes.patch", root/(p+".patch"))
    if all(r["wins"].values()):
        mem = folder(p, "rv-mem")
        full = load(d/"full.json")
        assert full["installed"] == lab.installed(d)
        assert full["sources"] == lab.bench.manifest(mem)["source"]
        assert full["memory"]["diagnostic"] == digest(mem/"mac.dsk")
        assert full["jit"]["patch"] == digest(mem/"changes.patch")
        assert full["diagnostic"] == dict(resource_bytes=lab.installed(mem)["resource_bytes"],
                                           free=lab.bench.manifest(mem)["free"])
        save(root/(p+".json"), full)


def replay(root, p):
    row = load(root/(p+"-checked.json"))
    panel, oracle = row["panel"], row["oracle"]
    build = panel["build"]
    assert build["player"] == p and build["arm"] == ARM
    assert build["bytes"] <= 157184 and build["free"] >= 0
    assert oracle["build"]["player"] == p and oracle["build"]["arm"] == ARM+"-test"
    assert oracle["cases"] == read(ports, p+"-three-oracle")["cases"]
    assert oracle["alias"] == [0x10000, 0x11111, 0x11111, 0x11111]
    assert row["sources"] == b.source(p)
    delta = root/(p+".patch")
    assert digest(delta) == build["patch"] and hunk(delta) == row["hunk"] == hunk(root/(PLAYER+".patch"))
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        dst = Path(tmp)/"src"
        src, flags = callers.extract(p, "77", dst)
        trio.apply(delta, dst)
        assert flags == build["mac_flags"] and inventory(src) == row["sources"]
    assert oracle["kernels"] == b.expected(p)
    assert row["links"] == dict(read(callers, p+"-77-built")["links"], kernels=oracle["kernels"])
    assert row["certificates"] == read(callers, p+"-77-checked")["certificates"]
    prior = read(callers, p+"-77-panel")["live"]
    assert row["live"] == dict(prior, bank=dict(prior["bank"], disk=build["disk"]))
    assemble.match(panel, b.base(p)[1])
    assert row["wins"] == b.controls(p, panel)
    assert all(panel["host"] == ref["host"] for _, ref in b.parents(p))
    assert load(root/(p+"-time.json"))["seconds"] > 0
    assert load(root/(p+"-predict.json")) == b.predict(p)
    decision = load(root/(p+"-decision.json"))
    if not all(row["wins"].values()):
        assert decision == dict(stop="panel", passed=False)
        return False
    full = load(root/(p+".json"))
    assert full["sources"] == row["sources"]
    assemble.check_full(p, full, panel, representation=row["live"])
    assert decision == b.score(p, full, panel)
    print(p, decision, flush=True)
    return decision["passed"]


def evaluate(root, collect=False):
    if collect:
        shutil.copyfile(OUT/"protocol.json", root/"protocol.json")
    assert digest(root/"protocol.json") == PROTOCOL and load(root/"protocol.json") == b.protocol()
    passed = []
    for p in (PLAYER, WIDE):
        if collect:
            capture(root, p)
        if not replay(root, p):
            break
        passed.append(p)
    return dict(qualified=passed, protocol=PROTOCOL)


def rebuild(p):
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        dest = Path(tmp)/"src"
        sp.run(["python3", "-SB", HERE/"restore_product.py", p, dest], check=True)
        report = load(RECORDS/(p+".json"))
        d = Path(tmp)/"rebuilt"
        jit = report["jit"]
        lab.disks.compile_disk(dest/"heracles", d, jit["flags"], jit["mac_flags"])
        lab.verify_rebuild(d, {**jit, **report["installed"]})
        row = load(RECORDS/(p+"-checked.json"))
        assert b.links(p, d) == {k: row[k] for k in ("links", "certificates")}
        disk = OUT/"restored"/(p+"-rv.dsk")
        disk.parent.mkdir(exist_ok=True)
        if not disk.exists():
            (d/"tournament.dsk").rename(disk)
        assert digest(disk) == jit["disk"]
        print(p, digest(disk), flush=True)


if __name__ == "__main__":
    b.weave.guarded()
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] == ["freeze"]:
        b.init()
        assert not RECORDS.exists()
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)/"evidence"
            root.mkdir()
            selection = evaluate(root, True)
            save(root/"selection.json", selection)
            save(root/"hashes.json", hashes(root))
            for p in selection["qualified"]:
                extract(p, Path(tmp)/p, root)
            root.rename(RECORDS)
            print("Player manifest", digest(RECORDS/"hashes.json"))
    else:
        assert sys.argv[1:] in ([], ["rebuild"])
        assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
        selection = load(RECORDS/"selection.json")
        if len(sys.argv) == 1:
            assert evaluate(RECORDS) == selection
        else:
            b.init()
            for p in selection["qualified"]:
                rebuild(p)
