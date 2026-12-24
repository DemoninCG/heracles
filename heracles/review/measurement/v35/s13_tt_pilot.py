#!/usr/bin/env python3
"""Heracles 3.5 §13 TT-Size Falsifier + §18 Data Scaling (BIG10 vs BIG20 at H112).

Part 1 (§13): Plays 1 MiB TT (65,536 buckets) and 512 KiB TT against locked 3.4's
2 MiB TT (131,072 buckets) at 98,304 counts/move (256 reversed pairs) to price the
exact Elo cost of freeing 1 MiB RAM for either the D28 move-difference bank (933 KB)
or K=4 king buckets!
"""
import argparse
from pathlib import Path
import subprocess as sp
import sys
import tempfile

LAB = Path("/home/corban/heracles/heracles")
OUT = LAB / "build/v35/s13_tt"
EVID = LAB / "review/measurement/v35/s13_tt"

sys.path.insert(0, str(LAB / "review/measurement/v34/final"))
import engine34  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v35"))
import s11_s17_pilot as p1  # noqa: E402


def build_tt_uci(tag: str, tt_bytes: int) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    exe = OUT / f"uci_{tag}"
    if exe.exists():
        return exe
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        src = engine34.extract(Path(td))
        eng = src / "engine"
        u = (eng / "uci.c").read_text()
        assert u.count("tt_init(2u * 1024u * 1024u);") == 1
        u = u.replace("tt_init(2u * 1024u * 1024u);", f"tt_init({tt_bytes}u);", 1)
        (eng / "uci.c").write_text(u)
        srcs = [str(eng / "engine_unity.c"), str(eng / "uci.c")]
        sp.run(["gcc", "-O3", "-std=c99", *p1.BASE_FLAGS, "-I", str(eng), *srcs, "-o", str(exe)], check=True)
    return exe


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--pairs", type=int, default=256)
    args = ap.parse_args()
    p1.EVID = EVID
    for tag, b in [("tt_1mb", 1024 * 1024), ("tt_512kb", 512 * 1024)]:
        exe = build_tt_uci(tag, b)
        p1.run_screen(tag, exe, workers=args.workers, lo=4500, hi=4500 + args.pairs)


if __name__ == "__main__":
    main()
