#!/usr/bin/env python3
"""Isolated, matched host and Retro68 builds. Preserve source and binary hashes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

HOME = Path(__file__).resolve().parents[1]
OUT = HOME / "build/push"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(name, flags, mac, header=None, book=None):
    dst = OUT / name
    dst.mkdir(parents=True, exist_ok=False)
    for sub in ("engine", "mac"):
        shutil.copytree(HOME / sub, dst / "heracles" / sub,
                        ignore=shutil.ignore_patterns("*.o", "heracles_uci", "__pycache__"))
    eng = dst / "heracles/engine"
    if "-DNODE_VIEW" in flags:
        shutil.copyfile(HOME/"trials/node_view.h", eng/"node_view.h")
    if "-DAUDIT_PROOF" in flags:
        assert not mac
        shutil.copyfile(HOME/"trials/proofcheck.h", eng/"proofcheck.h")
    if header:
        shutil.copyfile(header, eng / "nnue_data.h")
    if book:
        shutil.copyfile(book, eng / "book_data.h")
    manifest = dict(flags=flags, source={str(p.relative_to(dst)): digest(p)
                                       for p in sorted(dst.rglob("*")) if p.is_file()})
    with (dst / "build.log").open("w") as log:
        def run(cmd, **kw):
            subprocess.run(cmd, cwd=eng, stdout=log, stderr=subprocess.STDOUT, check=True, **kw)

        run(["gcc", "-O3", "-Wall", "-Wextra", "-std=c99", *flags,
             "engine_unity.c", "uci.c", "-o", str(dst / "uci")])
        manifest["uci"] = digest(dst / "uci")
        if mac:
            run(["bash", "../mac/build_mac.sh"], env=dict(os.environ, HERACLES_FLAGS=" ".join(flags)))
            img = dst / "heracles/build/heracles_boot_800k.dsk"
            shutil.copyfile(img, dst / "mac.dsk")
            # HFS Master Directory Block, drAlBlkSiz and drFreeBks.
            mdb = img.read_bytes()[1024:1536]
            assert mdb[:2] == b"BD"
            manifest.update(disk=digest(img), free=int.from_bytes(mdb[20:24], "big") *
                            int.from_bytes(mdb[34:36], "big"))
    (dst / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(name, manifest["uci"][:12], "free:", manifest.get("free"), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("name")
    ap.add_argument("-D", dest="defines", action="append", default=[])
    ap.add_argument("--mac", action="store_true")
    ap.add_argument("--header", type=Path)
    ap.add_argument("--book", type=Path)
    args = ap.parse_args()
    build(args.name, ["-D" + d for d in args.defines], args.mac, args.header, args.book)
