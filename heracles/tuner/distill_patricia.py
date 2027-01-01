#!/usr/bin/env python3
"""12-thread Patricia 5.1 (3400-Elo NNUE) dataset distiller for Heracles HCE."""

import concurrent.futures
import os
import random
import subprocess
import sys
import time

PATRICIA = os.environ.get("PATRICIA", "/home/corban/chessmaster/eval/engines/patricia/patricia")
IN_EPD   = "heracles/tuner/data/quiet-labeled.v7.epd"
OUT_EPD  = "heracles/tuner/data/patricia_500k.epd"
N_POS    = int(sys.argv[1]) if len(sys.argv) > 1 else 500000
N_WORKERS = 12


def spawn_patricia():
    proc = subprocess.Popen(
        [PATRICIA],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        bufsize=1,
    )
    proc.stdin.write("uci\nsetoption name Hash value 16\nisready\n")
    proc.stdin.flush()
    while True:
        ln = proc.stdout.readline()
        if not ln or ln.strip() == "readyok":
            break
    return proc


def score_chunk(items):
    proc = spawn_patricia()
    out = []
    for fen, wdl in items:
        try:
            proc.stdin.write(f"position fen {fen}\ngo depth 1\n")
            proc.stdin.flush()
        except BrokenPipeError:
            proc = spawn_patricia()
            continue

        sc = None
        eof = False
        while True:
            ln = proc.stdout.readline()
            if not ln:
                eof = True
                break
            if " score cp " in ln:
                sc = int(ln.split(" score cp ")[1].split()[0])
            elif " score mate " in ln:
                m = int(ln.split(" score mate ")[1].split()[0])
                sc = 10000 if m > 0 else -10000
            elif ln.startswith("bestmove"):
                break
        if eof:
            proc = spawn_patricia()
            continue
        if sc is None or abs(sc) > 2500:
            continue
        side = fen.split()[1]
        w_cp = sc if side == "w" else -sc
        out.append(f"{fen} | {w_cp} | {wdl}\n")

    try:
        proc.stdin.write("quit\n")
        proc.stdin.flush()
        proc.wait(timeout=2)
    except Exception:
        proc.kill()
    return out


def main():
    t0 = time.monotonic()
    print(f"Sampling {N_POS:,} positions from {IN_EPD}...", flush=True)
    items = []
    with open(IN_EPD, "r") as f:
        for line in f:
            if " c9 " not in line:
                continue
            fen, rest = line.split(" c9 ", 1)
            if "1-0" in rest:
                wdl = 2
            elif "0-1" in rest:
                wdl = 0
            elif "1/2-1/2" in rest:
                wdl = 1
            else:
                continue
            items.append((fen.strip(), wdl))

    rng = random.Random(1987)
    rng.shuffle(items)
    items = items[:N_POS]

    chunk_sz = (len(items) + N_WORKERS - 1) // N_WORKERS
    chunks = [items[i:i + chunk_sz] for i in range(0, len(items), chunk_sz)]

    print(f"Distilling {len(items):,} positions across {N_WORKERS} Patricia 5.1 NNUE workers...", flush=True)
    kept = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=N_WORKERS) as ex:
        with open(OUT_EPD, "w") as out_f:
            for res in ex.map(score_chunk, chunks):
                out_f.writelines(res)
                kept += len(res)

    dt = time.monotonic() - t0
    print(f"Done: wrote {kept:,} Patricia-5.1-distilled positions to {OUT_EPD} in {dt:.2f}s ({kept/dt:,.0f} pos/s)")


if __name__ == "__main__":
    main()
