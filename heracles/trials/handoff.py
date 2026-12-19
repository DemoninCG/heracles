#!/usr/bin/env python3
"""Pack the small, portable part of the architecture experiment or rebuild it.

The machine-local workspace contains training data, operating-system images
and full match logs. The portable reference needs none of those for a host
check. Keep the input layer once and export only the new readout.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from build import HOME, OUT, build, digest
from reference import GOLDEN, START, HeraclesMacWorker, compare, positions

ARMS = ("Bsafe", "Sprint", "SprintAD")


def application(src):
    # The MacBinary header carries two wall-clock timestamps and a CRC.
    # Heracles has an empty data fork. Compare its complete resource fork,
    # including all code, resources and tables, without the block padding.
    raw = (src/"heracles/build/Heracles.bin").read_bytes()
    size = int.from_bytes(raw[87:91], "big")
    assert raw[83:87] == bytes(4) and size and len(raw) == 128 + ((size+127)//128)*128
    return hashlib.sha256(raw[128:128+size]).hexdigest()


def late_traces():
    data = {}
    for name in ARMS:
        record = json.loads((OUT/name/"late-102400.json").read_text())
        rows = [" ".join(ms) for ms in record["rows"]]
        assert data.setdefault("moves", rows) == rows
        assert len(record["host"]) == len(record["ticks"]) == 3*len(rows) == 96
        data[name] = dict(host=record["host"], ticks=record["ticks"])
    path = GOLDEN/"late.json"
    path.write_text(json.dumps(data, indent=2)+"\n")
    return digest(path)


def freeze():
    from integer import arrays
    GOLDEN.mkdir(exist_ok=False)
    (GOLDEN/"positions.fen").write_text("\n".join(positions())+"\n")
    manifest = {}
    late = late_traces()
    for name in ARMS:
        src = OUT/name
        data = json.loads((src/"manifest.json").read_text())
        ref = json.loads((src/"reference.json").read_text())
        assert ref["manifest"] == digest(src/"manifest.json")
        for key, file in (("disk","mac.dsk"), ("uci","uci")):
            assert ref[key] == data[key] == digest(src/file)
        for file, sha in data["source"].items():
            assert digest(src/file) == sha, file
        assert sum(len(s["host"]) for s in ref["suites"]) == 107
        shutil.copyfile(src/"reference.json", GOLDEN/f"{name}.json")
        engine = src/"heracles/engine"
        manifest[name] = dict(flags=data["flags"], disk=data["disk"], free=data["free"],
                              uci=data["uci"], reference=digest(src/"reference.json"),
                              application=application(src), late=late,
                              network=digest(engine/"nnue_data.h"), book=digest(engine/"book_data.h"),
                              resources=json.loads((src/"resources.json").read_text()))
    shutil.copyfile(OUT/"Sprint/heracles/engine/book_data.h", GOLDEN/"forest.h")
    a = arrays((OUT/"SprintAD/heracles/engine/nnue_data.h").read_text())
    head = {k: a[k].tolist() for k in ("NNUE_W1","NNUE_B1","NNUE_BENDS")}
    (GOLDEN/"AD.json").write_text(json.dumps(head)+"\n")
    (GOLDEN/"builds.json").write_text(json.dumps(manifest, indent=2)+"\n")


def manifest(src):
    """Keep the freshly compiled probes and the binaries on the same sources."""
    data = json.loads((src/"manifest.json").read_text())
    for file, sha in data["source"].items():
        assert digest(src/file) == sha, file
    assert digest(src/"uci") == data["uci"]
    return data


def verify(name, arm):
    """Exact binary rebuild check. Use check instead for rewritten kernels."""
    expected = json.loads((GOLDEN/"builds.json").read_text())[arm]
    src = OUT/name
    data = manifest(src)
    assert data["flags"] == expected["flags"]
    for key, filename in (("network", "nnue_data.h"), ("book", "book_data.h")):
        assert digest(src/"heracles/engine"/filename) == expected[key]
    assert data["uci"] == expected["uci"]
    if "disk" in data:
        assert data["free"] == expected["free"] and digest(src/"mac.dsk") == data["disk"]
        assert application(src) == expected["application"]
    print(name, "PASS", "host and Mac resource fork" if "disk" in data else "host", arm)


def check(name, arm, mac):
    """Behavioural gate for new implementations, independent of binary identity."""
    from forest import test as book_test
    from integer import validate
    from resources import audit
    src = OUT/name
    data = manifest(src)
    flags = data["flags"].copy()
    if arm == "SprintAD":
        flags.append("-DREGRESSION_AD")
    subprocess.run(["gcc", "-O3", "-std=c99", *flags, "-I", src/"heracles/engine",
                    HOME/"trials/regression.c", "-o", src/"regression"], check=True)
    subprocess.run([src/"regression"], check=True)
    subprocess.run([src/"uci", "perft"], check=True)

    # Digests of the two streams from S: sorted tuples, then the replies
    # to each of the archived 300 starts in file order (Best + 8 Varied).
    fens = (HOME/"match/openings_6ply.fen").read_text().splitlines()
    tuples, replies = book_test(name, fens)
    def checksum(lines):
        return hashlib.sha256(("\n".join(lines)+"\n").encode()).hexdigest()
    assert checksum(tuples) == "4eca26cae9303d26ccdb54f06198aad5f97531a2468057650f5b90afa47d6af7"
    assert checksum(replies) == "3ce58dc455d598290cedb76236cf308389547297d95f1100388ad258d88612cf"
    print("PASS book:", len(tuples), "tuples,", len(replies), "Best/Varied probes")
    if mac:
        assert digest(src/"mac.dsk") == data["disk"] and (src/"mac.dsk").stat().st_size == 819200
        w = HeraclesMacWorker(str(src/"mac.dsk"))
        try:
            kiwi = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"
            for fen, depth, expected in ((START, 3, 8902), (START, 4, 197281), (kiwi, 3, 97862)):
                w.set_fen(fen)
                assert w.perft(depth)[0] == expected
            print("PASS Mac perft, installed bytes free:", data["free"])
        finally:
            w.close()
        audit(name)
    validate(name, mac)
    compare(name, arm, host=not mac, late=True)


def rebuild(name, arm, mac, extra):
    options = json.loads((GOLDEN/"builds.json").read_text())[arm]
    assert digest(GOLDEN/f"{arm}.json") == options["reference"]
    book = GOLDEN/"forest.h" if arm != "Bsafe" else None
    assert digest(book or HOME/"engine/book_data.h") == options["book"]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        header = None
        base = HOME/"engine/nnue_data.h"
        if arm == "SprintAD":
            import numpy as np
            from integer import export
            head = json.loads((GOLDEN/"AD.json").read_text())
            data = [np.array(head[k]) for k in ("NNUE_W1","NNUE_B1","NNUE_BENDS")]
            header = Path(tmp)/"head.h"
            header.write_text(export(base.read_text(), *data))
        assert digest(header or base) == options["network"]
        build(name, options["flags"] + ["-D"+x for x in extra], mac, header, book)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    actions = ap.add_subparsers(dest="action", required=True)
    actions.add_parser("freeze", help="One-time export from the archived experiment")
    b = actions.add_parser("build", help="Create a new isolated build from a portable recipe")
    b.add_argument("arm", choices=ARMS)
    b.add_argument("name")
    b.add_argument("--mac", action="store_true")
    b.add_argument("-D", action="append", default=[])
    v = actions.add_parser("verify", help="Check an exact binary rebuild")
    v.add_argument("arm", choices=ARMS)
    v.add_argument("name")
    c = actions.add_parser("check", help="Check correctness and all golden traces, including rewrites")
    c.add_argument("arm", choices=ARMS)
    c.add_argument("name")
    c.add_argument("--mac", action="store_true")
    args = ap.parse_args()
    if args.action == "freeze":
        freeze()
    elif args.action == "verify":
        verify(args.name, args.arm)
    elif args.action == "check":
        check(args.name, args.arm, args.mac)
    else:
        OUT.mkdir(parents=True, exist_ok=True)
        rebuild(args.name, args.arm, args.mac, args.D)
