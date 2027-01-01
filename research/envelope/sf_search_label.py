"""Sample a phase-balanced subset of env_data.bin and relabel with Stockfish 19 SEARCH (go nodes N).
Preserves the exact 6-ply cluster train/val split and EnvPos binary format so train_env.exe
and check_tempo.exe run directly on the searched dataset."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import time
import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SF = REPO / "heracles/build/ceiling/dl/bin/stockfish/stockfish-windows-x86-64-universal.exe"
IN_BIN = HERE / "data/env_data.bin"
OUT_BIN = HERE / "data/env_searched.bin"

DT = np.dtype([
    ("sq", "u1", 32), ("pc", "u1", 32),
    ("nf", "u1"), ("stm", "u1"), ("wk", "u1"), ("bk", "u1"),
    ("phase", "u1"), ("bkt", "u1"), ("src", "u1"), ("split", "u1"),
    ("mat", "i2"), ("sf", "i2"), ("h", "i2"),
    ("psqt", "i2"), ("pos", "i2"), ("pad", "i2"),
])

PIECE_CH = "PNBRQKpnbrqk"


def rec_to_fen(r):
    board = [None] * 64
    nf = int(r["nf"])
    sq = r["sq"]
    pc = r["pc"]
    for i in range(nf):
        board[int(sq[i])] = PIECE_CH[int(pc[i])]
    rows = []
    for rank in range(7, -1, -1):
        emp = 0
        s = []
        for f in range(8):
            ch = board[rank * 8 + f]
            if ch is None:
                emp += 1
            else:
                if emp:
                    s.append(str(emp))
                    emp = 0
                s.append(ch)
        if emp:
            s.append(str(emp))
        rows.append("".join(s))
    stm = "b" if int(r["stm"]) else "w"
    return f"{'/'.join(rows)} {stm} - - 0 1"


def label_chunk(args):
    wid, chunk, nodes = args
    p = subprocess.Popen(
        [str(SF)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, text=True, bufsize=1,
    )
    p.stdin.write("uci\nsetoption name Hash value 16\nsetoption name Threads value 1\nisready\n")
    p.stdin.flush()
    while p.stdout.readline().strip() != "readyok":
        pass

    out = chunk.copy()
    valid = np.zeros(len(chunk), dtype=bool)
    for i in range(len(chunk)):
        fen = rec_to_fen(chunk[i])
        p.stdin.write(f"position fen {fen}\ngo nodes {nodes}\n")
        p.stdin.flush()
        sc = None
        while True:
            ln = p.stdout.readline()
            if not ln:
                break
            if ln.startswith("info ") and " score " in ln and "bound" not in ln:
                toks = ln.split()
                if "cp" in toks:
                    sc = int(toks[toks.index("cp") + 1])
                elif "mate" in toks:
                    m = int(toks[toks.index("mate") + 1])
                    sc = 10000 if m > 0 else -10000
            elif ln.startswith("bestmove"):
                break
        if sc is None:
            continue
        if int(chunk[i]["stm"]):
            sc = -sc
        sc = max(-20000, min(20000, sc))
        out[i]["sf"] = sc
        valid[i] = True
    p.stdin.write("quit\n")
    p.stdin.flush()
    p.wait()
    return out[valid]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--total", type=int, default=320000)
    ap.add_argument("--nodes", type=int, default=1000)
    ap.add_argument("-j", type=int, default=2)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()

    arr = np.fromfile(IN_BIN, dtype=DT)
    rng = np.random.default_rng(a.seed)
    # Phase-balanced sampling across bkt 0..7 (take all bkt 0, equal target across bkt 1..7)
    per_bkt = a.total // 7
    chosen = []
    for b in range(8):
        idx = np.flatnonzero(arr["bkt"] == b)
        if b == 0:
            take = idx
        else:
            k = min(len(idx), per_bkt)
            take = rng.choice(idx, size=k, replace=False)
        chosen.append(take)
    idx_all = np.concatenate(chosen)
    rng.shuffle(idx_all)
    sub = arr[idx_all]
    print(f"Selected {len(sub):,} phase-balanced positions (val={(sub['split']==1).sum():,}) for SF19 go nodes {a.nodes} ({a.j} workers)", flush=True)

    # Split into smaller batches so progress prints cleanly
    n_batches = max(a.j * 8, 16)
    parts = np.array_split(sub, n_batches)
    t0 = time.monotonic()
    done_parts = []
    with ThreadPoolExecutor(a.j) as pool:
        for bi, res in enumerate(pool.map(label_chunk, [(i, parts[i], a.nodes) for i in range(n_batches)])):
            done_parts.append(res)
            n_done = sum(len(x) for x in done_parts)
            dt = time.monotonic() - t0
            print(f"  batch {bi+1:2d}/{n_batches}: {n_done:,} pos in {dt:.1f}s ({n_done/max(dt,0.1):.1f} pos/s)", flush=True)

    merged = np.concatenate(done_parts)
    merged.tofile(OUT_BIN)
    sf = merged["sf"].astype(float)
    he = merged["h"].astype(float)
    print(f"Wrote {len(merged):,} SF19-searched positions -> {OUT_BIN} ({OUT_BIN.stat().st_size:,} bytes)", flush=True)
    print(f"  corr(sf_search, h36)={np.corrcoef(sf, he)[0,1]:.4f}  std(sf_search)={sf.std():.1f}  std(h36)={he.std():.1f}", flush=True)


if __name__ == "__main__":
    main()
