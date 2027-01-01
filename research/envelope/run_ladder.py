"""Build, train, calibrate, price (68000 clocks/RAM/disk), and play the conventional ROM-floppy ladder."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import time
import chess
import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ENGINE = REPO / "heracles/engine"
SIMPLE = REPO / "research/simple"
OUT = HERE / "build"
DATA = HERE / "data/env_data.bin"
MODELS = HERE / "models"
OPENINGS = [l.strip() for l in (REPO / "heracles/match/openings_6ply.fen").read_text().splitlines() if l.strip()]

TRAIN_EXE = OUT / ("train_env.exe" if os.name == "nt" else "train_env")
PLAY_EXE = OUT / ("play_env.exe" if os.name == "nt" else "play_env")

# Conventional ROM-floppy architecture ladder (all trained on identical 3M SF19 dataset)
# Each spec: (name, feat, head, H, epochs, sparse_l, modeled_clocks_per_count, disk_kib, ram_kib, desc)
# 68000 cost model grounded in measured Heracles 3.6 numbers:
#   3.6 total = 8,800 clocks/count = 4,300 search + 0.477 * (4,000 update + 5,500 readout)
#   Dropping 751 KiB edge bank (for king-bucketed nets) adds ~1,050 clocks/count (measured 890->795/s).
#   Finny table bucket refresh (~2-3% of evals on kb8): ~400 clocks/count amortized.
#   Sparse SWAR-32 D0-D7 L2(16): ~150 clocks per active L1 neuron * ~40 active = 6,000 clocks/miss -> +2,860 clocks/count.
#   L3(16->16->1): ~2,000 clocks/miss -> +950 clocks/count.
#   Visibility O(1) incremental attack lines (~8 word adds/move + 10 lookups + ~10 threat adds): ~2,500 clocks/miss -> +1,200 clocks/count.
LADDER = [
    ("M0_H112",       "plain",   "linear", 112, 25, 0.50e-6,  8800,  62,  627, "3.6 exact shape (768->112)x2, clean SF19 distillation"),
    ("M1_H224",       "plain",   "linear", 224, 20, 0.40e-6, 12800, 125, 1254, "2x wider single-layer (768->224)x2"),
    ("M2a_KB4P",      "kb4p",    "linear", 112, 20, 0.50e-6,  9300,  95,  711, "4 king regions on pawns only (evaluation/README 84 KiB idea)"),
    ("M2b_KB8",       "kb8",     "linear", 112, 18, 0.50e-6, 10250, 380, 1380, "8 symmetric king buckets at full width H112 (factorized)"),
    ("M3_H112_L2",    "plain",   "l2",     112, 20, 0.25e-6, 11660, 110,  690, "H112 -> 16 L2 (3-bit quantized D0-D7 SWAR-32) + skip"),
    ("M4_KB8_L2",     "kb8",     "l2",     112, 18, 0.25e-6, 13100, 420, 1450, "KB8-H112 -> 16 L2 (Stockfish-small style for 68K)"),
    ("M5a_H112_T",    "plain+t", "linear", 112, 20, 0.50e-6, 10000, 128,  820, "H112 + O(1) visibility/threat inputs jointly in L0"),
    ("M5_KB8_T_L2",   "kb8+t",   "l2",     112, 18, 0.25e-6, 14300, 485, 1640, "Combined KB8-H112 + Visibility Threats -> 16 L2"),
]


def compile_all():
    OUT.mkdir(parents=True, exist_ok=True)
    MODELS.mkdir(parents=True, exist_ok=True)
    cc = os.getenv("CC", "gcc")
    # 1. train_env.exe
    subprocess.run([
        cc, "-O3", "-march=native", "-ffast-math", "-fopenmp", "-std=gnu11",
        "-Wall", "-Wextra", "-Wno-unused-parameter", "-Wno-unused-function",
        "-I", str(HERE), str(HERE / "train_env.c"), "-o", str(TRAIN_EXE), "-lm",
    ], check=True)
    print("Built", TRAIN_EXE, flush=True)

    # 2. play_env.exe (exact research/simple search + play_env.c evaluator)
    subprocess.run([
        cc, "-O3", "-march=native", "-std=gnu11", "-fwrapv",
        "-Wall", "-Wextra", "-Wno-unused-parameter", "-Wno-unused-function",
        "-I", str(HERE), "-I", str(SIMPLE), "-I", str(ENGINE),
        "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
        str(SIMPLE / "uci.c"), str(SIMPLE / "search.c"), str(SIMPLE / "history.c"),
        str(HERE / "play_env.c"),
        str(ENGINE / "board.c"), str(ENGINE / "movegen.c"), str(ENGINE / "tt.c"),
        "-o", str(PLAY_EXE), "-lm",
    ], check=True)
    print("Built", PLAY_EXE, flush=True)

    # Quick parity check: ENV_MODEL=H must match research/simple/build/simple.exe bit-for-bit!
    simple_exe = SIMPLE / "build/simple.exe"
    if simple_exe.exists():
        cmds = "ucinewgame\nposition startpos\ngo nodes 4096\nquit\n"
        env = dict(os.environ, ENV_MODEL="H")
        o1 = subprocess.check_output([str(PLAY_EXE)], input=cmds, text=True, env=env)
        o2 = subprocess.check_output([str(simple_exe)], input=cmds, text=True)
        assert o1 == o2, f"Parity mismatch:\n{o1}\nvs\n{o2}"
        print("play_env.exe parity OK vs simple.exe (bit-identical output on H)", flush=True)


def train_models(names, threads=3, epochs_override=None):
    MODELS.mkdir(parents=True, exist_ok=True)
    spec_map = {s[0]: s for s in LADDER}
    logs = {}
    for name in names:
        _, feat, head, H, ep, sp, clk, dk, rm, desc = spec_map[name]
        if epochs_override:
            ep = epochs_override
        out_net = MODELS / f"{name}.envnet"
        out_log = MODELS / f"{name}.log"
        print(f"\n=== Training {name} ({desc}) ===", flush=True)
        cmd = [
            str(TRAIN_EXE), "--data", str(DATA), "--save", str(out_net),
            "--feat", feat, "--head", head, "--H", str(H),
            "--epochs", str(ep), "--batch", "8192", "--avg", "5",
            "--sparse", str(sp), "--qat-l1", "1", "--threads", str(threads),
            "--seed", "1",
        ]
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        lines = []
        for line in p.stdout:
            print(line, end="", flush=True)
            lines.append(line)
        rc = p.wait()
        if rc != 0:
            raise RuntimeError(f"train_env failed on {name} rc={rc}")
        out_log.write_text("".join(lines), encoding="utf-8")
        # Auto-calibrate per-bucket positional gain and tempo to Heracles 3.6's exact search scale!
        cal_exe = OUT / ("check_tempo.exe" if os.name == "nt" else "check_tempo")
        if cal_exe.exists():
            cal_out = subprocess.check_output([str(cal_exe), str(DATA), str(out_net), str(out_net)], text=True)
            print(cal_out, end="", flush=True)
            out_log.write_text("".join(lines) + "\n" + cal_out, encoding="utf-8")
        logs[name] = lines[-2].strip() if len(lines) >= 2 else ""


def start_eng(model_path):
    env = dict(os.environ)
    env["ENV_MODEL"] = str(model_path) if model_path else "H"
    p = subprocess.Popen([str(PLAY_EXE)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True, bufsize=1, env=env)
    p.stdin.write("isready\n")
    p.stdin.flush()
    while p.stdout.readline().strip() != "readyok":
        pass
    return p


def play_game(engs, budgets, fen):
    b = chess.Board(fen)
    first = b.turn
    moves = []
    for p in engs:
        p.stdin.write("ucinewgame\nisready\n")
        p.stdin.flush()
        while p.stdout.readline().strip() != "readyok":
            pass
    while True:
        o = b.outcome(claim_draw=True)
        if o:
            return (0.5 if o.winner is None else float(o.winner == first)), len(moves), o.termination.name
        if len(moves) >= 400:
            return 0.5, len(moves), "cap"
        side = 0 if b.turn == first else 1
        p = engs[side]
        cmd = f"position fen {fen}" + (" moves " + " ".join(moves) if moves else "") + f"\ngo nodes {budgets[side]}\n"
        p.stdin.write(cmd)
        p.stdin.flush()
        best = None
        while True:
            line = p.stdout.readline()
            if not line:
                raise RuntimeError("Engine died")
            if line.startswith("bestmove "):
                best = line.split()[1]
                break
        m = chess.Move.from_uci(best)
        if m not in b.legal_moves:
            raise RuntimeError(f"Illegal {best} in {b.fen()}")
        b.push(m)
        moves.append(best)


def elo(p):
    p = min(max(p, 1e-4), 1 - 1e-4)
    return 400 * math.log10(p / (1 - p))


def run_match(name, model_a, bud_a, model_b, bud_b, first=100, pairs=128, workers=3, tag_suffix=""):
    fens = OPENINGS[first:first + pairs]
    t0 = time.monotonic()

    def worker(batch):
        ea, eb = start_eng(model_a), start_eng(model_b)
        out = []
        try:
            for idx, fen in batch:
                s1 = play_game((ea, eb), (bud_a, bud_b), fen)
                s2 = play_game((eb, ea), (bud_b, bud_a), fen)
                out.append((idx, s1[0], 1.0 - s2[0], s1[1], s2[1]))
        finally:
            for e in (ea, eb):
                try:
                    e.stdin.write("quit\n")
                    e.stdin.flush()
                    e.wait(timeout=3)
                except Exception:
                    e.kill()
        return out

    batches = [[(first + i, fens[i]) for i in range(w, len(fens), workers)] for w in range(workers)]
    with ThreadPoolExecutor(workers) as pool:
        res = [r for b in pool.map(worker, batches) for r in b]
    res.sort(key=lambda x: x[0])

    ps = [(r[1] + r[2]) / 2 for r in res]
    gs = [g for r in res for g in (r[1], r[2])]
    m = statistics.mean(ps)
    se = statistics.stdev(ps) / math.sqrt(len(ps))
    lo, hi = m - 1.96 * se, m + 1.96 * se
    wdl = [gs.count(1.0), gs.count(0.5), gs.count(0.0)]
    dt = round(time.monotonic() - t0, 1)
    tag = f"{name}{tag_suffix}"
    rec = dict(tag=tag, model=name, bud_a=bud_a, bud_b=bud_b, first=first, pairs=pairs,
               wdl=wdl, score=round(m, 4), elo=round(elo(m), 1),
               lo=round(elo(lo), 1), hi=round(elo(hi), 1), seconds=dt)
    print(f"{tag:26s} ({bud_a:6d} vs {bud_b:6d}) WDL={wdl} score={100*m:5.2f}% Elo={rec['elo']:+6.1f} [{rec['lo']:+6.1f},{rec['hi']:+6.1f}] ({dt}s)", flush=True)
    with (HERE / "matches.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


def play_models(names, base_budget=16384, first=100, pairs=128, workers=3, priced=True, equal=True, opp="H"):
    spec_map = {s[0]: s for s in LADDER}
    opp_path = "H" if opp == "H" else (MODELS / f"{opp}.envnet")
    opp_tag = "" if opp == "H" else f"-vs{opp.split('_')[0]}"
    for name in names:
        _, _, _, _, _, _, clk, _, _, _ = spec_map[name]
        mp = MODELS / f"{name}.envnet"
        if equal:
            run_match(name, mp, base_budget, opp_path, base_budget, first, pairs, workers, f"{opp_tag}-eq{base_budget//1024}k")
        if priced and clk != 8800:
            pbud = max(64, 64 * round((base_budget * 8800.0 / clk) / 64.0))
            run_match(name, mp, pbud, opp_path, base_budget, first, pairs, workers, f"{opp_tag}-pr{base_budget//1024}k")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--build", action="store_true")
    p.add_argument("--train", nargs="*")
    p.add_argument("--play", nargs="*")
    p.add_argument("--all", action="store_true")
    p.add_argument("--epochs", type=int)
    p.add_argument("--budget", type=int, default=16384)
    p.add_argument("--first", type=int, default=100)
    p.add_argument("--pairs", type=int, default=128)
    p.add_argument("--no-priced", action="store_true")
    p.add_argument("--no-equal", action="store_true")
    p.add_argument("--opp", default="H")
    p.add_argument("-j", type=int, default=3)
    a = p.parse_args()
    all_names = [s[0] for s in LADDER]
    if a.build or not TRAIN_EXE.exists() or not PLAY_EXE.exists():
        compile_all()
    if a.all:
        train_models(all_names, threads=a.j, epochs_override=a.epochs)
        play_models(all_names, a.budget, a.first, a.pairs, a.j, not a.no_priced, not a.no_equal, a.opp)
    else:
        if a.train is not None:
            train_models(a.train or all_names, threads=a.j, epochs_override=a.epochs)
        if a.play is not None:
            play_models(a.play or all_names, a.budget, a.first, a.pairs, a.j, not a.no_priced, not a.no_equal, a.opp)
