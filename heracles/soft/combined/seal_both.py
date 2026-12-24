"""Verify both inherited cuts, two orders, actual capacity and all stock comparisons."""
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

from play_both import (ARM, HERE, OUT, PLAYER, WIDE, b, digest, expected, folder, gates, init, install,
                       lab, links, live, load, parent, patches, protocol, references, save, score, sources)
from restore_combined import HASH, RECORDS, extract
from seal19 import hashes, verify_build

LOCK = "1dc889e40fd5a34a4592dd8dae20adf93553217f8f00dfb70e008f67b08e8e20"


def capture(root, p):
    d, mem = folder(p), folder(p, "-mem")
    row = load(d/"checked.json")
    assert row["links"] == links(d, p) and row["live"] == live(p)
    assert row["panel"] == load(d/"screen.json") and row["panel"]["host"] == digest(d/"probe")
    for path, build in ((d, row["panel"]["build"]), (mem, row["diagnostic"])):
        verify_build(path, build)
        man = lab.bench.manifest(path)
        assert man["source"] == sources(p) and man["free"] == build["free"]
    for stem in ("checked", "decision", "time"):
        shutil.copyfile(d/(stem+".json"), root/(p+"-"+stem+".json"))
    shutil.copyfile(d/"changes.patch", root/(p+".patch"))
    if all(row["wins"].values()):
        result = load(d/"full.json")
        assert lab.installed(d) == result["installed"]
        save(root/(p+".json"), result)


def endpoints(p, result):
    refs = dict(W2=lab.control(p), P2a=b.base(p)[0], **{k: f for k, (f, _) in references(p).items()})
    jit = result["jit"]
    gains = {}
    for k, ref in refs.items():
        old = ref["jit"]
        assert all(jit[field] == old[field] for field in ("rom", "maxplus"))
        assert jit["suites"].keys() == old["suites"].keys()
        for name, row in jit["suites"].items():
            assert all(old["suites"][name][f] == row[f] for f in ("trace", "searches"))
        assert result["total"]["nodes"] == ref["total"]["nodes"]
        gains[k] = round(100*(ref["total"]["ticks"]/result["total"]["ticks"]-1), 5)
    return gains


def evaluate(root, collect=False):
    if collect:
        shutil.copyfile(OUT/"protocol.json", root/"protocol.json")
    assert digest(root/"protocol.json") == LOCK and load(root/"protocol.json") == protocol()
    qualified, gains = [], {}
    for p in (PLAYER, WIDE):
        if collect:
            capture(root, p)
        row = load(root/(p+"-checked.json"))
        trial, diag = row["panel"], row["diagnostic"]
        build = trial["build"]
        assert load(root/(p+"-time.json"))["seconds"] > 0
        assert row["links"] == expected(p)
        delta = root/(p+".patch")
        assert delta.read_bytes() == b"".join(f.read_bytes() for f in patches(p))
        assert row["hunk"] == b.hunk(delta) == b.hunk(root/(PLAYER+".patch"))
        for r in (build, diag):
            assert (r["player"], r["arm"], r["patch"]) == (p, ARM, digest(delta))
            assert r["bytes"] <= 157184 and r["free"] >= 0
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            for reverse in (False, True):
                src, flags = parent.extract(p, "search", Path(tmp)/str(reverse))
                install(p, src, reverse)
                assert flags == build["mac_flags"] and flags+["-DMEMDIAG"] == diag["mac_flags"]
        refs = references(p)
        for _, ref in refs.values():
            b.assemble.match(trial, ref)
        assert row["wins"] == {k: gates.wins(trial, r) for k, (_, r) in refs.items()}
        decision = load(root/(p+"-decision.json"))
        if not all(row["wins"].values()):
            assert decision == dict(passed=False, stop="panel")
            break
        result = load(root/(p+".json"))
        assert result["sources"] == sources(p) and result["memory"]["diagnostic"] == diag["disk"]
        assert result["diagnostic"] == dict(resource_bytes=diag["bytes"], free=diag["free"])
        b.assemble.check_full(p, result, trial, representation=row["live"])
        assert score(p, result, trial) == decision
        gains[p] = endpoints(p, result)
        if not decision["passed"]:
            break
        qualified.append(p)
    return dict(protocol=LOCK, qualified=qualified, throughput_pct=gains)


def rebuild(p):
    full = load(RECORDS/(p+".json"))
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, d = Path(tmp)/"src", Path(tmp)/"rebuilt"
        sp.run(["python3", "-SB", HERE/"restore_combined.py", p, src], check=True)
        jit = full["jit"]
        lab.disks.compile_disk(src/"heracles", d, jit["flags"], jit["mac_flags"])
        lab.verify_rebuild(d, {**jit, **full["installed"]})
        assert links(d, p) == load(RECORDS/(p+"-checked.json"))["links"]
        disk = OUT/"restored"/(p+"-combined.dsk")
        disk.parent.mkdir(exist_ok=True)
        if not disk.exists():
            (d/"tournament.dsk").rename(disk)
        assert digest(disk) == jit["disk"]
        print(disk, digest(disk), flush=True)


if __name__ == "__main__":
    b.weave.guarded()
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] == ["freeze"]:
        assert not RECORDS.exists()
        init()
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)/"evidence"
            root.mkdir()
            selection = evaluate(root, True)
            save(root/"selection.json", selection)
            save(root/"hashes.json", hashes(root))
            for p in selection["qualified"]:
                extract(p, Path(tmp)/p, root)
            root.rename(RECORDS)
            print("Manifest", digest(RECORDS/"hashes.json"), selection)
    else:
        assert sys.argv[1:] in ([], ["rebuild"])
        assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
        selection = load(RECORDS/"selection.json")
        if len(sys.argv) == 1:
            assert evaluate(RECORDS) == selection
        else:
            init()
            for p in selection["qualified"]:
                rebuild(p)
