#!/usr/bin/env python3
"""Measure REAL 68000 Heracles 1.0 (on Max Plus) against calibrated Lichess Rapid anchors."""

import argparse
import json
import math
import os
import queue
import subprocess
import sys
import threading
import time
import chess

sys.path.insert(0, os.path.dirname(__file__))
from mac_driver import HeraclesMacWorker

EVAL_ROOT = os.path.join(os.environ.get("CHESSMASTER_ROOT", "/home/corban/chessmaster"), "eval")
LC0_DIR = f"{EVAL_ROOT}/engines/lc0"
OPENINGS_CM = f"{EVAL_ROOT}/openings.json"
OPENINGS_6PLY = os.path.join(os.path.dirname(__file__), "openings_6ply.fen")
DISK_DEFAULT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../build/heracles_boot_800k.dsk"))

ANCHORS = {
    "maia-1500": {
        "elo": 1591,
        "cmd": [f"{LC0_DIR}/lc0", f"--weights={EVAL_ROOT}/nets/maia-1500.pb.gz", "--backend=eigen", "--threads=1"],
        "cwd": LC0_DIR,
        "opts": {},
        "go": "go nodes 1",
        "max_workers": 6,
    },
    "maia-1900": {
        "elo": 1757,
        "cmd": [f"{LC0_DIR}/lc0", f"--weights={EVAL_ROOT}/nets/maia-1900.pb.gz", "--backend=eigen", "--threads=1"],
        "cwd": LC0_DIR,
        "opts": {},
        "go": "go nodes 1",
        "max_workers": 6,
    },
    "dala-2000": {
        "elo": 2001,
        "cmd": [f"{LC0_DIR}/lc0", f"--weights={EVAL_ROOT}/nets/dala/dala-2000-distill-00500000-fixed.pb.gz",
                "--backend=eigen", "--threads=1"],
        "cwd": LC0_DIR,
        "opts": {},
        "go": "go nodes 1",
        "max_workers": 3,
    },
    "Lynx-d5": {
        "elo": 2054,
        "cmd": [f"{EVAL_ROOT}/engines/Lynx/build/Lynx.Cli"],
        "cwd": f"{EVAL_ROOT}/engines/Lynx/build",
        "opts": {"Threads": 1, "Hash": 16},
        "go": "go depth 5",
        "max_workers": 6,
    },
    "Demolito-L5": {
        "elo": 2069,
        "cmd": [f"{EVAL_ROOT}/engines/demolito/demolito"],
        "cwd": f"{EVAL_ROOT}/engines/demolito",
        "opts": {"Threads": 1, "Hash": 16, "Level": 5},
        "go": "go wtime 120000 btime 120000 winc 0 binc 0",
        "max_workers": 6,
    },
    "Demolito-L6": {
        "elo": 2153,
        "cmd": [f"{EVAL_ROOT}/engines/demolito/demolito"],
        "cwd": f"{EVAL_ROOT}/engines/demolito",
        "opts": {"Threads": 1, "Hash": 16, "Level": 6},
        "go": "go wtime 120000 btime 120000 winc 0 binc 0",
        "max_workers": 6,
    },
}


class UciAnchor:
    def __init__(self, spec):
        self.spec = spec
        self.proc = subprocess.Popen(
            spec["cmd"],
            cwd=spec.get("cwd"),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )
        self.proc.stdin.write("uci\n")
        for k, v in spec["opts"].items():
            self.proc.stdin.write(f"setoption name {k} value {v}\n")
        self.proc.stdin.write("isready\n")
        self.proc.stdin.flush()
        while True:
            ln = self.proc.stdout.readline()
            if not ln or ln.strip() == "readyok":
                break

    def new_game(self):
        self.proc.stdin.write("ucinewgame\nisready\n")
        self.proc.stdin.flush()
        while True:
            ln = self.proc.stdout.readline()
            if not ln or ln.strip() == "readyok":
                break

    def move(self, start_fen, uci_moves):
        if start_fen == chess.STARTING_FEN:
            pos = f"position startpos moves {' '.join(uci_moves)}" if uci_moves else "position startpos"
        else:
            pos = f"position fen {start_fen} moves {' '.join(uci_moves)}" if uci_moves else f"position fen {start_fen}"
        self.proc.stdin.write(f"{pos}\n{self.spec['go']}\n")
        self.proc.stdin.flush()
        while True:
            ln = self.proc.stdout.readline()
            if not ln:
                return None
            if ln.startswith("bestmove"):
                parts = ln.split()
                return parts[1] if len(parts) >= 2 else None

    def close(self):
        try:
            self.proc.stdin.write("quit\n")
            self.proc.stdin.flush()
            self.proc.wait(timeout=2)
        except Exception:
            self.proc.kill()


def load_openings(path):
    if path.endswith(".json"):
        raw = json.load(open(path))
        out = []
        for moves in raw:
            b = chess.Board()
            for u in moves:
                b.push_uci(u)
            out.append((chess.STARTING_FEN, list(moves), b.fen()))
        return out
    with open(path) as f:
        return [(line.strip(), [], line.strip()) for line in f if line.strip()]


def elo_diff(score):
    score = max(1e-4, min(1.0 - 1e-4, score))
    return -400.0 * math.log10(1.0 / score - 1.0)


def fit_mle_elo(results):
    """Joint logistic MLE Lichess Rapid Elo + 95% Wald CI across all anchors."""
    ln10_400 = math.log(10.0) / 400.0
    elo = 1850.0
    for _ in range(50):
        grad = 0.0
        hess = 0.0
        for opp_elo, w, d, l in results:
            n = w + d + l
            pts = w + 0.5 * d
            p = 1.0 / (1.0 + 10.0 ** ((opp_elo - elo) / 400.0))
            grad += (pts - n * p) * ln10_400
            hess += n * p * (1.0 - p) * (ln10_400 ** 2)
        if hess <= 0:
            break
        elo += grad / hess
    se = 1.0 / math.sqrt(hess) if hess > 0 else 999.0
    return elo, 1.96 * se


def run_match(disk, anchor_name, n_games, movetime_s, use_book, workers, openings):
    spec = ANCHORS[anchor_name]
    n_workers = min(workers, spec.get("max_workers", workers), n_games)
    soft_t = int(round(movetime_s * 60.15))
    hard_t = int(round(movetime_s * 60.15 * 1.15))
    max_nodes_arg = 0xFFFFFFFF if use_book else 0

    tasks = queue.Queue()
    for i in range(n_games):
        op = openings[(i // 2) % len(openings)]
        tasks.put((i, op, (i % 2 == 0)))

    lock = threading.Lock()
    agg = {"w": 0, "d": 0, "l": 0, "nodes": 0, "ticks": 0, "depth": 0, "moves": 0, "book_hits": 0}
    t0 = time.monotonic()

    def worker_fn():
        hw = HeraclesMacWorker(disk, clock_scale=0.95)
        anc = UciAnchor(spec)
        try:
            while True:
                try:
                    _gid, (base_fen, init_moves, start_fen), h_white = tasks.get_nowait()
                except queue.Empty:
                    break
                board = chess.Board(start_fen)
                hw.new_game()
                hw.set_fen(start_fen)
                anc.new_game()
                uci_hist = list(init_moves)
                plies = 0
                h_nodes = h_ticks = h_depth = h_moves = b_hits = 0

                while not board.is_game_over(claim_draw=True) and plies < 200:
                    is_h = (board.turn == chess.WHITE) == h_white
                    if is_h:
                        res = hw.search(soft_ticks=soft_t, hard_ticks=hard_t, max_nodes=max_nodes_arg)
                        mv_str = res["move"]
                        if res["nodes"] == 0 and res["depth"] == 0:
                            b_hits += 1
                        else:
                            h_nodes += res["nodes"]
                            h_ticks += max(res["ticks"], 1)
                            h_depth += res["depth"]
                            h_moves += 1
                    else:
                        mv_str = anc.move(base_fen, uci_hist)

                    try:
                        mv = chess.Move.from_uci(mv_str)
                        if mv not in board.legal_moves:
                            score = 0.0 if is_h else 1.0
                            break
                    except Exception:
                        score = 0.0 if is_h else 1.0
                        break

                    board.push(mv)
                    uci_hist.append(mv_str)
                    hw.play_move(mv_str)
                    plies += 1
                else:
                    out = board.outcome(claim_draw=True)
                    if out is None or out.winner is None:
                        score = 0.5
                    else:
                        score = 1.0 if ((out.winner == chess.WHITE) == h_white) else 0.0

                with lock:
                    if score == 1.0: agg["w"] += 1
                    elif score == 0.0: agg["l"] += 1
                    else: agg["d"] += 1
                    agg["nodes"] += h_nodes; agg["ticks"] += h_ticks
                    agg["depth"] += h_depth; agg["moves"] += h_moves
                    agg["book_hits"] += b_hits
        finally:
            hw.close()
            anc.close()

    ths = [threading.Thread(target=worker_fn) for _ in range(n_workers)]
    for t in ths: t.start()
    for t in ths: t.join()

    n = agg["w"] + agg["d"] + agg["l"]
    sc = (agg["w"] + 0.5 * agg["d"]) / max(n, 1)
    de = elo_diff(sc)
    est = spec["elo"] + de
    nps = agg["nodes"] / (agg["ticks"] / 60.15) if agg["ticks"] else 0
    avg_d = agg["depth"] / max(agg["moves"], 1)
    dt = time.monotonic() - t0
    print(f"vs {anchor_name:12s} ({spec['elo']}): +{agg['w']:2d} ={agg['d']:2d} -{agg['l']:2d} "
          f"({100*sc:5.1f}%) | {de:+6.1f} -> ~{est:4.0f} | "
          f"68k {nps:5.0f} NPS d={avg_d:.2f} bk={agg['book_hits']} | {dt:.1f}s", flush=True)
    return (spec["elo"], agg["w"], agg["d"], agg["l"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--disk", default=DISK_DEFAULT)
    ap.add_argument("--movetime", type=float, default=5.0, help="Mac Plus 68k seconds/move")
    ap.add_argument("--games", type=int, default=20)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--book", action="store_true")
    ap.add_argument("--openings", default=OPENINGS_CM if os.path.exists(OPENINGS_CM) else OPENINGS_6PLY)
    ap.add_argument("--anchors", nargs="+", default=["maia-1500", "maia-1900", "dala-2000", "Lynx-d5", "Demolito-L5"])
    args = ap.parse_args()

    openings = load_openings(args.openings)
    print(f"=== REAL 68000 HERACLES 1.0 ANCHOR GAUNTLET ({args.movetime}s/mv Mac Plus, book={'ON' if args.book else 'OFF'}, {len(openings)} openings) ===", flush=True)
    rows = []
    for name in args.anchors:
        rows.append(run_match(args.disk, name, args.games, args.movetime, args.book, args.workers, openings))
    mle, ci = fit_mle_elo(rows)
    tot_w = sum(r[1] for r in rows)
    tot_d = sum(r[2] for r in rows)
    tot_l = sum(r[3] for r in rows)
    print(f"==> JOINT MLE LICHESS RAPID ELO: {mle:.0f} +/- {ci:.0f} (95% CI) over {tot_w+tot_d+tot_l} games (+{tot_w} ={tot_d} -{tot_l})", flush=True)


if __name__ == "__main__":
    main()
