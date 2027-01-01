"""Compile sf_dataset.exe and generate the leak-free SF19-distilled dataset for research/envelope/."""

import argparse
import gzip
import json
import os
from pathlib import Path
import subprocess
import time
import zipfile
import chess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
WORK = REPO / "heracles/build/ceiling/work"
ENGINE = REPO / "heracles/engine"
SIMPLE = REPO / "research/simple"
TWIC_DIR = REPO / "research/live/build"
OUT = HERE / "build"
DATA = HERE / "data"
EXE = OUT / ("sf_dataset.exe" if os.name == "nt" else "sf_dataset")


def compile_tool():
    OUT.mkdir(parents=True, exist_ok=True)
    cc, cxx = os.getenv("CC", "gcc"), os.getenv("CXX", "g++")
    sf = WORK / "sf"
    cxxf = ["-std=c++17", "-O3", "-funroll-loops", "-fno-exceptions", "-DNDEBUG",
            "-DIS_64BIT", "-DUSE_POPCNT", "-DUSE_SSE2", "-DUSE_SSSE3", "-DUSE_SSE41", "-DUSE_AVX2",
            "-msse", "-msse3", "-mpopcnt", "-mssse3", "-msse4.1", "-mavx2", "-mbmi",
            "-DARCH=x86-64-avx2", "-fconstexpr-ops-limit=500000000",
            "-Wa,-muse-unaligned-vector-move", "-I", str(sf), "-I", str(HERE)]
    cf = ["-O3", "-march=native", "-Wa,-muse-unaligned-vector-move", "-std=gnu11",
          "-I", str(SIMPLE), "-I", str(ENGINE), "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31"]

    o_ds = OUT / "sf_dataset.o"
    o_hc = OUT / "her_cold.o"
    o_ev = OUT / "env_eval.o"
    subprocess.run([cxx, *cxxf, "-c", str(HERE / "sf_dataset.cpp"), "-o", str(o_ds)], check=True)
    subprocess.run([cc, *cf, "-c", str(HERE / "her_cold.c"), "-o", str(o_hc)], check=True)
    subprocess.run([cc, *cf, "-c", str(SIMPLE / "evaluation.c"), "-o", str(o_ev)], check=True)

    obj_dir = WORK / "obj"
    sf_objs = [
        "attacks.o", "bitboard.o", "evaluate.o", "misc.o", "movegen.o",
        "position.o", "memory.o", "network.o", "nnue_accumulator.o",
        "nnue_misc.o", "full_threats.o", "half_ka_v2_hm.o", "pp_3wide.o",
        "score.o", "uci.o", "ucioption.o", "engine.o", "thread.o", "tt.o",
        "timeman.o", "search.o", "movepick.o", "tune.o", "tbprobe.o", "benchmark.o",
        "h_board.o", "h_movegen.o", "h_tt.o",
    ]
    cmd = [cxx, "-static", "-o", str(EXE), str(o_ds), str(o_hc), str(o_ev),
           *[str(obj_dir / o) for o in sf_objs], "-lpthread", "-Wl,--stack,33554432"]
    subprocess.run(cmd, check=True)
    print("Built", EXE, flush=True)


def write_forbidden():
    DATA.mkdir(parents=True, exist_ok=True)
    fens = set()
    # 1. openings_6ply.fen (all 300)
    for line in (REPO / "heracles/match/openings_6ply.fen").read_text().splitlines():
        if line.strip():
            fens.add(line.strip())
    # 2. All match sets (screen, second, confirm, smoke) + dev.jsonl.gz
    for p in [
        REPO / "research/live/matches/smoke.jsonl.gz",
        REPO / "research/live/matches/screen.jsonl.gz",
        REPO / "research/live/matches/second.jsonl.gz",
        REPO / "research/live/matches/confirm.jsonl.gz",
        REPO / "research/live/dev.jsonl.gz",
    ]:
        if not p.exists():
            continue
        with gzip.open(p, "rt", encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                if "fen" in r:
                    fens.add(r["fen"])
                elif "past" in r and len(r["past"]) >= 6:
                    b = chess.Board()
                    for mv in r["past"][:6]:
                        b.push_uci(mv)
                    fens.add(b.fen())
    out = DATA / "forbidden_6ply.fen"
    out.write_text("\n".join(sorted(fens)) + "\n", encoding="utf-8")
    print(f"Wrote {len(fens)} forbidden 6-ply FENs to {out}", flush=True)
    return out


def extract_dataset(max_pos=3000000, issues=(1538, 1585), seed=20261227):
    forbid = write_forbidden()
    pgn_dir = OUT / "pgn"
    pgn_dir.mkdir(parents=True, exist_ok=True)
    pgns = []
    for num in range(issues[0], issues[1] + 1):
        zp = TWIC_DIR / f"twic{num}g.zip"
        if not zp.exists():
            continue
        dst = pgn_dir / f"twic{num}.pgn"
        if not dst.exists():
            with zipfile.ZipFile(zp) as z:
                name = z.namelist()[0]
                dst.write_bytes(z.read(name))
        pgns.append(str(dst))
    print(f"Prepared {len(pgns)} TWIC PGN files ({issues[0]}..{issues[1]})", flush=True)

    out_bin = DATA / "env_data.bin"
    t0 = time.monotonic()
    res = subprocess.run(
        [str(EXE), str(forbid), str(out_bin), str(max_pos), str(seed), *pgns],
        check=True,
    )
    print(f"Dataset extraction finished in {time.monotonic() - t0:.1f}s -> {out_bin} ({out_bin.stat().st_size:,} bytes)", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--build", action="store_true")
    p.add_argument("--extract", action="store_true")
    p.add_argument("--max-pos", type=int, default=3000000)
    a = p.parse_args()
    if a.build or not EXE.exists():
        compile_tool()
    if a.extract:
        extract_dataset(max_pos=a.max_pos)
