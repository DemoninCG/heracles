#!/usr/bin/env python3
"""Quick audit of Heracles host eval/search against exact Syzygy WDL tables.

This is a host-side diagnostic only: it does not touch the Mac Plus binary.
It samples legal <=5-man positions per material class, labels them with exact
Syzygy WDL, and compares:
  1. static eval sign on decisive WDL positions,
  2. fixed-depth search score sign,
  3. whether the chosen best move preserves the exact WDL outcome.

Usage:
  ./audit_vs_syzygy.py --per-class 12 --depth 6 --seed 1 \
      --out results/audit_p12_d6.json
"""

import argparse
import json
import os
import random
import re
import subprocess
import sys
import time
from collections import defaultdict

import chess
import chess.syzygy

TB_PATH = os.environ.get("SYZYGY_PATH", "/home/corban/syzygy/3-4-5-wdl")
ENGINE = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../engine/heracles_uci"))
if os.name == "nt":
    ENGINE += ".exe"
FILES = ["P", "N", "B", "R", "Q", "K"]
PIECE_TYPES = {
    "P": chess.PAWN, "N": chess.KNIGHT, "B": chess.BISHOP,
    "R": chess.ROOK, "Q": chess.QUEEN, "K": chess.KING,
}


def norm_wdl(v):
    """Practical 50-move-rule outcome: +1 win, 0 draw, -1 loss."""
    if v == 2:
        return 1
    if v == -2:
        return -1
    return 0


class UciEngine:
    def __init__(self, path):
        self.p = subprocess.Popen(
            [path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, bufsize=1,
        )
        self.p.stdin.write("uci\nisready\n")
        self.p.stdin.flush()
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError("engine died during init")
            if line.strip() == "readyok":
                break

    def eval_and_search(self, fen, depth):
        p = self.p
        p.stdin.write(f"ucinewgame\nposition fen {fen}\neval\n")
        p.stdin.flush()
        ev = None
        while True:
            line = p.stdout.readline()
            if not line:
                raise RuntimeError("engine died during eval")
            if line.startswith("eval "):
                ev = int(line.split()[1])
                break
        p.stdin.write(f"go depth {depth}\n")
        p.stdin.flush()
        score = None
        score_depth = None
        best = None
        while True:
            line = p.stdout.readline()
            if not line:
                raise RuntimeError("engine died during go")
            if line.startswith("info ") and " score " in line:
                toks = line.split()
                try:
                    di = toks.index("depth")
                    score_depth = int(toks[di + 1])
                except (ValueError, IndexError):
                    score_depth = None
                if "cp" in toks:
                    score = int(toks[toks.index("cp") + 1])
                elif "mate" in toks:
                    m = int(toks[toks.index("mate") + 1])
                    score = (30000 - abs(m) * 100) * (1 if m > 0 else -1)
            elif line.startswith("bestmove"):
                best = line.split()[1]
                break
        return ev, score, score_depth, best

    def close(self):
        try:
            self.p.stdin.write("quit\n")
            self.p.stdin.flush()
            self.p.wait(timeout=5)
        except Exception:
            self.p.kill()


def load_signatures(tb):
    """Return material signatures available in the 3-4-5 WDL directory."""
    sigs = []
    for fn in sorted(os.listdir(TB_PATH)):
        m = re.match(r"^(K[A-Z]*)v(K[A-Z]*)\.rtbw$", fn)
        if not m:
            continue
        sig = f"{m.group(1)}v{m.group(2)}"
        npieces = len(m.group(1)) + len(m.group(2))
        sigs.append((sig, npieces))
    return sigs


def random_legal_position(sig, rng):
    """Draw a legal, non-terminal position for this material signature."""
    left, right = sig.split("v")
    # Randomly swap colours so both orientations are covered.
    if rng.random() < 0.5:
        wp, bp = list(right[1:]), list(left[1:])
    else:
        wp, bp = list(left[1:]), list(right[1:])

    for _ in range(200):
        board = chess.Board.empty()
        board.turn = rng.choice([chess.WHITE, chess.BLACK])

        # Kings first: not adjacent.
        ksq = rng.sample(range(64), 2)
        if max(abs((ksq[0] & 7) - (ksq[1] & 7)),
               abs((ksq[0] >> 3) - (ksq[1] >> 3))) <= 1:
            continue
        occupied = set(ksq)
        board.set_piece_at(ksq[0], chess.Piece(chess.KING, chess.WHITE))
        board.set_piece_at(ksq[1], chess.Piece(chess.KING, chess.BLACK))

        ok = True
        for color, plist in ((chess.WHITE, wp), (chess.BLACK, bp)):
            for ch in plist:
                pt = PIECE_TYPES[ch]
                if pt == chess.PAWN:
                    cands = [s for s in range(64)
                             if s not in occupied and 8 <= s < 56]
                else:
                    cands = [s for s in range(64) if s not in occupied]
                if not cands:
                    ok = False
                    break
                sq = rng.choice(cands)
                occupied.add(sq)
                board.set_piece_at(sq, chess.Piece(pt, color))
            if not ok:
                break
        if not ok:
            continue
        # Castling/en-passant absent, halfmove clock 0.
        board.castling_rights = 0
        board.ep_square = None
        board.halfmove_clock = 0
        board.fullmove_number = 1
        if not board.is_valid():
            continue
        # The side not to move just moved, so it cannot be in check.
        if board.is_attacked_by(board.turn, board.king(not board.turn)):
            continue
        if board.is_game_over(claim_draw=False):
            continue
        return board
    return None


def child_wdl_board(tb, board, mv):
    b = board.copy(stack=False)
    b.push(mv)
    if b.is_checkmate():
        return -2
    if b.is_stalemate() or b.is_insufficient_material():
        return 0
    return tb.probe_wdl(b)


def child_wdl(tb, board, uci):
    return child_wdl_board(tb, board, chess.Move.from_uci(uci))


def all_move_outcomes(tb, board):
    """Map UCI move -> practical outcome for the mover (+1 win, 0 draw, -1 loss)."""
    out = {}
    for mv in board.legal_moves:
        cw = child_wdl_board(tb, board, mv)
        out[mv.uci()] = -norm_wdl(cw)
    return out


def pct(x, n):
    return 100.0 * x / n if n else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-class", type=int, default=12)
    ap.add_argument("--depth", type=int, default=6)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "results/audit.json"))
    ap.add_argument("--max-classes", type=int, default=0)
    ap.add_argument("--engine", default=ENGINE)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    tb = chess.syzygy.open_tablebase(TB_PATH)
    sigs = load_signatures(tb)
    if args.max_classes:
        sigs = sigs[:args.max_classes]
    # Focus on 4-5 man; 3-man is already mostly handled by KPK/pawnless code.
    sigs = [(s, n) for s, n in sigs if n >= 4]

    eng = UciEngine(args.engine)
    rows = []
    t0 = time.time()
    skipped = 0
    for si, (sig, npieces) in enumerate(sigs):
        got = 0
        tries = 0
        while got < args.per_class and tries < args.per_class * 40:
            tries += 1
            b = random_legal_position(sig, rng)
            if b is None:
                continue
            try:
                wdl = tb.probe_wdl(b)
            except (chess.syzygy.MissingTableError, ValueError):
                skipped += 1
                break
            fen = b.fen()
            try:
                ev, sc, sd, best = eng.eval_and_search(fen, args.depth)
            except Exception:
                skipped += 1
                continue
            if best is None or sc is None:
                skipped += 1
                continue
            try:
                outcomes = all_move_outcomes(tb, b)
            except (chess.syzygy.MissingTableError, ValueError, AssertionError):
                skipped += 1
                continue
            if best not in outcomes:
                skipped += 1
                continue
            move_outcome = outcomes[best]
            parent_outcome = norm_wdl(wdl)
            optimal = int(move_outcome >= parent_outcome)
            n_legal = len(outcomes)
            n_opt = sum(1 for v in outcomes.values() if v >= parent_outcome)
            rows.append({
                "sig": sig,
                "npieces": npieces,
                "has_pawn": int("P" in sig),
                "fen": fen,
                "wdl": wdl,
                "norm_wdl": parent_outcome,
                "eval": ev,
                "score": sc,
                "depth": sd,
                "best": best,
                "move_outcome": move_outcome,
                "optimal": optimal,
                "n_legal": n_legal,
                "n_opt": n_opt,
            })
            got += 1
        if (si + 1) % 20 == 0 or si + 1 == len(sigs):
            print(f"[{si+1}/{len(sigs)}] {sig}: rows={len(rows)} elapsed={time.time()-t0:.1f}s",
                  file=sys.stderr, flush=True)
    eng.close()
    tb.close()

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w") as f:
        json.dump({"args": vars(args), "rows": rows, "skipped": skipped}, f)

    # Summary.
    n = len(rows)
    dec = [r for r in rows if r["norm_wdl"] != 0]
    draws = [r for r in rows if r["norm_wdl"] == 0]
    eval_ok = sum(1 for r in dec if (r["eval"] > 0) == (r["norm_wdl"] > 0))
    search_ok = sum(1 for r in dec if (r["score"] > 0) == (r["norm_wdl"] > 0))
    opt = sum(r["optimal"] for r in rows)
    decisive_opt = sum(r["optimal"] for r in dec)
    draw_opt = sum(r["optimal"] for r in draws)

    print(f"\n=== Syzygy audit: {n} positions (seed={args.seed}, depth={args.depth}, classes={len(sigs)}) ===")
    print(f"WDL distribution (practical 50m): win={sum(1 for r in rows if r['norm_wdl']>0)} "
          f"draw={len(draws)} loss={sum(1 for r in rows if r['norm_wdl']<0)} "
          f"(raw cursed/blessed ±1={sum(1 for r in rows if abs(r['wdl'])==1)})")
    print(f"Static eval sign correct on decisive: {eval_ok}/{len(dec)} ({pct(eval_ok, len(dec)):.1f}%)")
    print(f"Search d{args.depth} score sign correct on decisive: {search_ok}/{len(dec)} ({pct(search_ok, len(dec)):.1f}%)")
    print(f"Search d{args.depth} chosen move WDL-optimal: {opt}/{n} ({pct(opt,n):.1f}%) "
          f"[decisive {decisive_opt}/{len(dec)} ({pct(decisive_opt,len(dec)):.1f}%), "
          f"draw {draw_opt}/{len(draws)} ({pct(draw_opt,len(draws)):.1f}%)]")
    # Narrow-choice positions are where tablebase knowledge matters most.
    for label, pred in [
        ("critical (n_opt<=2, n_legal>n_opt)", lambda r: r["n_opt"] <= 2 and r["n_legal"] > r["n_opt"]),
        ("unique-move (n_opt==1, n_legal>=3)", lambda r: r["n_opt"] == 1 and r["n_legal"] >= 3),
        ("draw-only-move (norm=0,n_opt==1,n_legal>=3)",
         lambda r: r["norm_wdl"] == 0 and r["n_opt"] == 1 and r["n_legal"] >= 3),
    ]:
        sub = [r for r in rows if pred(r)]
        if sub:
            sok = sum(r["optimal"] for r in sub)
            print(f"  {label}: n={len(sub)} optimal={sok}/{len(sub)} ({pct(sok,len(sub)):.1f}%)")
    if draws:
        abs_e = sorted(abs(r["eval"]) for r in draws)
        abs_s = sorted(abs(r["score"]) for r in draws)
        print(f"Draw positions: mean |eval|={sum(abs_e)/len(abs_e):.0f}, median |eval|={abs_e[len(abs_e)//2]}, "
              f"|eval|>150: {sum(1 for x in abs_e if x>150)}/{len(abs_e)}; "
              f"mean |search score|={sum(abs_s)/len(abs_s):.0f}, |score|>150: {sum(1 for x in abs_s if x>150)}/{len(abs_s)}")

    # Group by pawn/no-pawn and 4/5-man, plus top error classes.
    groups = defaultdict(lambda: [0, 0, 0, 0, 0])  # n, opt, dec_n, eval_ok, search_ok
    for r in rows:
        key = f"{r['npieces']}man-{'pawn' if r['has_pawn'] else 'pawnless'}"
        g = groups[key]
        g[0] += 1; g[1] += r["optimal"]
        if r["norm_wdl"] != 0:
            g[2] += 1
            g[3] += int((r["eval"] > 0) == (r["norm_wdl"] > 0))
            g[4] += int((r["score"] > 0) == (r["norm_wdl"] > 0))
    print("\nBy group:")
    for k in sorted(groups):
        g = groups[k]
        print(f"  {k:16s} n={g[0]:4d} opt={pct(g[1],g[0]):5.1f}% "
              f"eval_sign={pct(g[3],g[2]):5.1f}% search_sign={pct(g[4],g[2]):5.1f}% (dec={g[2]})")

    bysig = defaultdict(lambda: [0, 0, 0, 0])
    for r in rows:
        g = bysig[(r["sig"], r["npieces"], r["has_pawn"])]
        g[0] += 1; g[1] += r["optimal"]; g[2] += (r["norm_wdl"] == 0)
        g[3] += (r["norm_wdl"] == 0 and r["optimal"] == 0)
    worst = []
    for (sig, npieces, hp), g in bysig.items():
        if g[0] >= 8:
            err = g[0] - g[1]
            if err:
                worst.append((err / g[0], err, g[0], sig, npieces, hp))
    worst.sort(reverse=True)
    print("\nWorst classes (min 8 samples):")
    for rate, err, nn, sig, npieces, hp in worst[:20]:
        print(f"  {sig:10s} ({npieces}man{'pawn' if hp else '-pawnless'}): "
              f"{err}/{nn} non-optimal ({100*rate:.0f}%)")
    print(f"\nSaved {args.out} (skipped={skipped})")


if __name__ == "__main__":
    main()
