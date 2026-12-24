"""Create the final source delta and compare the rebuilt Mac disk to the N1 control."""
import difflib
import gzip
import re
import subprocess as sp
import sys
import tempfile
from pathlib import Path

from engine34 import (DATA, DISK, FLAGS, LAB, NAME, ORIGINAL, REV, base, digest, extract,
                      freeze, inventory, load, restore)

sys.path.insert(0, str(LAB/"soft/next"))
import restore_next
import disks
from v34.package import HFS_DATES

N1 = LAB/"build/soft/next"
OUT = LAB/"build/v34"
REPORT = restore_next.SEALED/(NAME+".json")


def release_delta(root, record):
    original, target = root/"old", root/"new"
    base(original)
    src, flags = restore_next.extract("W112_s2-loop", "p1-joined", target)
    assert flags == FLAGS == record["jit"]["flags"]
    assert inventory(target) == record["sources"]
    version = src/"engine/version.h"
    old = version.read_text()
    header = """/* Heracles 3.4: H112 seed 2, P1 rematching, N1 joined.
 * The build retains -DHERACLES_V33 for K90T8 and ALPHARED1.
 * Use it together with -DC3=3 -DQ_MARGIN=32. */
"""
    version.write_text(old[:old.index("/* Release identity.")] + header +
                       old[old.index("#ifdef HERACLES_V33"):].replace('"3.3"', '"3.4"'))
    sources = inventory(target)
    assert {k for k, v in sources.items() if record["sources"][k] != v} == {"heracles/engine/version.h"}
    before = inventory(original)
    assert before.keys() <= sources.keys()
    diff = []
    for k, sha in sources.items():
        if before.get(k) != sha:
            diff.extend(difflib.unified_diff(
                (original/k).read_text().splitlines(True) if k in before else [],
                (target/k).read_text().splitlines(True), "a/"+k if k in before else "/dev/null", "b/"+k))
    blob = gzip.compress("".join(diff).encode(), mtime=0)
    return restore(root/"restored", blob, sources), blob


def build(rebuild):
    disks.inputs()
    assert digest(REPORT) == "b28156c6dd7d94632f224f6e65e663b1b2c45d761f9aa05a5adc993251091e42"
    record = load(REPORT)
    jit = record["jit"]
    assert record["passes"] and jit["disk"] == ORIGINAL
    folder = OUT/("final-rebuild" if rebuild else "final")
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        root = Path(tmp)
        if rebuild:
            src = extract(root)
        else:
            src, blob = release_delta(root, record)
        if not folder.exists():
            disks.compile_disk(src, folder, FLAGS, FLAGS)
        man = disks.bench.manifest(folder)
        assert man["source"] == inventory(src.parent) and man["flags"] == FLAGS
        assert all(digest(folder/k) == sha for k, sha in man["source"].items())
    assert "verified before compilation: 0::/" in (folder/"build.log").read_text()
    assert man["disk"] == digest(folder/"mac.dsk") and man["free"] == jit["free"] == 512
    assert disks.installed(folder)["resource_bytes"] == jit["bytes"] == 156507
    disk = bytearray((folder/"mac.dsk").read_bytes())
    for i, date in zip(HFS_DATES, record["installed"]["hfs_dates"], strict=True):
        disk[i:i+4] = bytes.fromhex(date)
    assert disk.count(b"HERACLES 3.4") == 1
    path = folder/"Heracles-3.4.dsk"
    freeze(path, bytes(disk))
    assert digest(path) == DISK
    assert man["uci"] == digest(folder/"uci")
    probe = disks.bench.probe(folder, FLAGS)
    assert digest(probe) == jit["host"]
    output = sp.check_output([folder/"uci"], text=True, input="uci\nquit\n").splitlines()
    assert "id name Heracles 3.4" in output and "uciok" in output
    if not rebuild:
        source = N1/"restored"/(NAME+".dsk")
        assert digest(source) == ORIGINAL == digest(N1/NAME/"mac.dsk")
        assert disk.replace(b"HERACLES 3.4", b"HERACLES 3.3") == source.read_bytes()
        # ELF build IDs also change when the UCI name changes.
        def normalized(exe):
            ident = re.search(r"Build ID: ([0-9a-f]+)", sp.check_output(["readelf", "-n", exe], text=True))
            ident = bytes.fromhex(ident[1])
            data = exe.read_bytes()
            assert data.count(ident) == 1
            return data.replace(ident, bytes(len(ident)))
        assert digest(N1/NAME/"uci") == jit["uci"]
        assert normalized(folder/"uci").replace(b"Heracles 3.4", b"Heracles 3.3") == normalized(N1/NAME/"uci")
        freeze(DATA/"engine.patch.gz", blob)
    info = dict(version="3.4", name=NAME, parent=ORIGINAL, qualification=digest(REPORT),
                revision=REV, flags=FLAGS, patch=digest(DATA/"engine.patch.gz"), sources=man["source"],
                disk=DISK, application=disks.bench.application(folder), uci=man["uci"], host=digest(probe),
                changed_byte=disk.index(b"HERACLES 3.4")+11, free=man["free"], **record["installed"])
    freeze(DATA/"engine.json", info)
    print("Heracles 3.4:", path, DISK, "banner byte", info["changed_byte"], flush=True)


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] not in ([], ["rebuild"]):
        raise SystemExit("usage: build34.py [rebuild]")
    build(bool(sys.argv[1:]))
