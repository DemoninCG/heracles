#!/home/corban/chessmaster/.venv/bin/python3
"""Supplementary forcing/tactical position evaluation for Heracles 3.2.

The main `style_oracle.py` sample comes from the targeted quiet-position
training dataset, which contains no side-to-move-in-check positions.  This
script extracts real in-check and tactical-capture positions from played
40/2 anchor games and evaluates them with the same Heracles/oracle protocol.
"""

import argparse
import glob
import json
import multiprocessing as mp
import os
import random
import sys
import time
from collections import Counter

import chess
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import style_oracle as SO  # noqa: E402

PIECE_VAL = {chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}


def is_winning_capture(b, m):
    if not b.is_capture(m):
        return False
    if b.is_en_passant(m):
        # conservative: only count if the capturing pawn is not lost to a
        # recapture by a pawn/knight? skip ep for the simple heuristic.
        return False
    victim = b.piece_at(m.to_square)
    attacker = b.piece_at(m.from_square)
    if victim is None or attacker is None or victim.piece_type == chess.KING:
        return False
    vv = PIECE_VAL.get(victim.piece_type, 1)
    av = PIECE_VAL.get(attacker.piece_type, 1)
    defenders = len(b.attackers(victim.color, m.to_square))
    return vv > av or (vv >= 3 and defenders == 0)


def extract_positions(game_globs, seed=20261216):
    rng = random.Random(seed)
    seen = set()
    check_fens = []
    tactical_fens = []
    files = []
    for pat in game_globs:
        files.extend(sorted(glob.glob(pat)))
    for p in files:
        try:
            d = json.load(open(p))
        except Exception:
            continue
        if not d.get("finished") or d.get("result") is None:
            continue
        moves = d.get("moves") or []
        b = chess.Board()
        for u in moves:
            try:
                m = chess.Move.from_uci(u)
            except Exception:
                break
            if m not in b.legal_moves:
                break
            if len(b.move_stack) >= 8 and not b.is_game_over():
                fen = b.fen()
                if fen not in seen:
                    if b.is_check():
                        # skip trivial if only one legal move? keep; it tests
                        # calculation/evasion quality.
                        if len(list(b.legal_moves)) >= 2:
                            seen.add(fen)
                            check_fens.append(fen)
                    else:
                        # sample only if likely tactical capture; static scan
                        legal = list(b.legal_moves)
                        if any(is_winning_capture(b, mm) for mm in legal):
                            seen.add(fen)
                            tactical_fens.append(fen)
            b.push(m)
    rng.shuffle(check_fens)
    rng.shuffle(tactical_fens)
    return check_fens, tactical_fens, len(files)


def summarize_supp(rows):
    return SO.summarize_group(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default=SO.DEFAULT_ENGINE)
    ap.add_argument("--sf", default=SO.DEFAULT_SF)
    ap.add_argument("--patricia", default=SO.DEFAULT_PAT)
    ap.add_argument("--no-patricia", action="store_true")
    ap.add_argument("--n-check", type=int, default=150)
    ap.add_argument("--n-tactical", type=int, default=150)
    ap.add_argument("--nodes", type=int, default=100000)
    ap.add_argument("--depth", type=int, default=16)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--seed", type=int, default=20261216)
    ap.add_argument("--out-dir", default=os.path.join(HERE, "style_v32_supplement"))
    ap.add_argument("--game-glob", action="append", default=None)
    args = ap.parse_args()
    globs = args.game_glob or [
        os.path.join(HERE, "rr_runs_v31/games/*.json"),
        "/tmp/opencode/heracles-v32/heracles/match/rr_runs_v32/games/*.json",
    ]

    os.makedirs(args.out_dir, exist_ok=True)
    t0 = time.time()
    check_fens, tact_fens, nfiles = extract_positions(globs, args.seed)
    print(f"Extracted from {nfiles} game records: "
          f"{len(check_fens)} in-check, {len(tact_fens)} tactical-capture candidates",
          flush=True)
    positions = []
    for fen in check_fens[:args.n_check]:
        positions.append({"category": "supp:in_check", "fen": fen, "source": "played_games"})
    for fen in tact_fens[:args.n_tactical]:
        positions.append({"category": "supp:winning_capture", "fen": fen, "source": "played_games"})
    print(f"Using {len(positions)} supplementary positions", flush=True)
    with open(os.path.join(args.out_dir, "positions.json"), "w") as f:
        json.dump(positions, f)

    def engine_name(path):
        try:
            e = SO.RawUCI(path)
            name = e.name
            e.close()
            return name
        except Exception:
            return os.path.basename(path)

    metadata = {
        "engine": args.engine, "engine_name": engine_name(args.engine),
        "sf": args.sf, "sf_name": engine_name(args.sf),
        "pat_name": None if args.no_patricia else engine_name(args.patricia),
        "nodes": args.nodes, "depth": args.depth, "workers": args.workers,
        "seed": args.seed, "n_positions": len(positions),
    }
    chunks = [positions[i:i + 15] for i in range(0, len(positions), 15)]
    results = []
    ctx = mp.get_context("fork")
    with ctx.Pool(processes=args.workers, initializer=SO._init_worker,
                  initargs=(args.engine, args.sf, args.patricia, args.depth,
                            args.nodes, not args.no_patricia)) as pool:
        done = 0
        for chunk_res in pool.imap_unordered(SO._process_chunk, chunks):
            results.extend(chunk_res)
            done += len(chunk_res)
            elapsed = time.time() - t0
            print(f"  {done}/{len(positions)} ({elapsed:.0f}s)", flush=True)
    results.sort(key=lambda r: (r.get("category", ""), r.get("fen", "")))
    with open(os.path.join(args.out_dir, "results.json"), "w") as f:
        json.dump(results, f, indent=1)
    valid = [r for r in results if "sf" in r]
    cats = {}
    for c in ["supp:in_check", "supp:winning_capture"]:
        rows = [r for r in valid if r.get("category") == c]
        if rows:
            cats[c] = summarize_supp(rows)
    summary = {"metadata": metadata, "categories": cats,
               "overall": summarize_supp(valid)}
    with open(os.path.join(args.out_dir, "summary.json"), "w") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps(summary, indent=2))
    print(f"Done in {time.time()-t0:.1f}s -> {args.out_dir}", flush=True)


if __name__ == "__main__":
    main()
