#!/home/corban/chessmaster/.venv/bin/python3
"""Audit a supplied list of <=5-man FENs (e.g. collected from self-play) against Syzygy WDL."""

import argparse
import json
import os
import sys
import time
from collections import defaultdict

import chess
import chess.syzygy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from audit_vs_syzygy import (
    TB_PATH, ENGINE, UciEngine, all_move_outcomes, norm_wdl, pct,
)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="JSON with {'rows':[{'fen':...}]}")
    ap.add_argument("--depth", type=int, default=6)
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    data = json.load(open(args.input))
    fens = []
    seen = set()
    for r in data["rows"]:
        fen = r["fen"]
        if fen in seen:
            continue
        seen.add(fen)
        fens.append(fen)
    if args.limit:
        fens = fens[:args.limit]

    tb = chess.syzygy.open_tablebase(TB_PATH)
    eng = UciEngine(ENGINE)
    rows = []
    skipped = 0
    t0 = time.time()
    for i, fen in enumerate(fens):
        b = chess.Board(fen)
        if b.castling_rights or len(b.piece_map()) > 5 or b.is_game_over(claim_draw=False):
            skipped += 1
            continue
        # Syzygy WDL assumes the position was reached after a zeroing move.
        # Normalise the clock so the probe and engine search see the same rules.
        if b.halfmove_clock != 0:
            b.halfmove_clock = 0
            fen = b.fen()
        try:
            wdl = tb.probe_wdl(b)
            outcomes = all_move_outcomes(tb, b)
        except Exception:
            skipped += 1
            continue
        parent_outcome = norm_wdl(wdl)
        ev, sc, sd, best = eng.eval_and_search(fen, args.depth)
        if best is None or sc is None or best not in outcomes:
            skipped += 1
            continue
        move_outcome = outcomes[best]
        optimal = int(move_outcome >= parent_outcome)
        n_legal = len(outcomes)
        n_opt = sum(1 for v in outcomes.values() if v >= parent_outcome)
        sym = {chess.PAWN: "P", chess.KNIGHT: "N", chess.BISHOP: "B",
               chess.ROOK: "R", chess.QUEEN: "Q"}
        wl = sorted(sym[p.piece_type] for p in b.piece_map().values()
                    if p.color == chess.WHITE and p.piece_type != chess.KING)
        bl = sorted(sym[p.piece_type] for p in b.piece_map().values()
                    if p.color == chess.BLACK and p.piece_type != chess.KING)
        sides = ["".join(x) for x in (wl, bl)]
        sides.sort()
        sig = "K" + sides[1] + "vK" + sides[0]
        rows.append({
            "sig": sig, "npieces": len(b.piece_map()),
            "has_pawn": int("P" in sig), "fen": fen, "wdl": wdl,
            "norm_wdl": parent_outcome, "eval": ev, "score": sc,
            "depth": sd, "best": best, "move_outcome": move_outcome,
            "optimal": optimal, "n_legal": n_legal, "n_opt": n_opt,
        })
        if (i + 1) % 500 == 0:
            print(f"[{i+1}/{len(fens)}] rows={len(rows)} elapsed={time.time()-t0:.1f}s",
                  file=sys.stderr, flush=True)
    eng.close()
    tb.close()
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    json.dump({"args": vars(args), "rows": rows, "skipped": skipped}, open(args.out, "w"))

    n = len(rows)
    dec = [r for r in rows if r["norm_wdl"] != 0]
    draws = [r for r in rows if r["norm_wdl"] == 0]
    eval_ok = sum(1 for r in dec if (r["eval"] > 0) == (r["norm_wdl"] > 0))
    search_ok = sum(1 for r in dec if (r["score"] > 0) == (r["norm_wdl"] > 0))
    opt = sum(r["optimal"] for r in rows)
    print(f"\n=== Position-list audit: {n} positions (depth={args.depth}, skipped={skipped}) ===")
    print(f"WDL: win={sum(1 for r in rows if r['norm_wdl']>0)} draw={len(draws)} "
          f"loss={sum(1 for r in rows if r['norm_wdl']<0)} raw±1={sum(1 for r in rows if abs(r['wdl'])==1)}")
    print(f"Static eval sign on decisive: {eval_ok}/{len(dec)} ({pct(eval_ok,len(dec)):.1f}%)")
    print(f"Search d{args.depth} score sign on decisive: {search_ok}/{len(dec)} ({pct(search_ok,len(dec)):.1f}%)")
    print(f"Search d{args.depth} WDL-optimal move: {opt}/{n} ({pct(opt,n):.1f}%) "
          f"[decisive {sum(r['optimal'] for r in dec)}/{len(dec)} ({pct(sum(r['optimal'] for r in dec),len(dec)):.1f}%), "
          f"draw {sum(r['optimal'] for r in draws)}/{len(draws)} ({pct(sum(r['optimal'] for r in draws),len(draws)):.1f}%)]")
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
        print(f"Draws: mean |eval|={sum(abs_e)/len(abs_e):.0f}, median={abs_e[len(abs_e)//2]}, "
              f"|eval|>150: {sum(1 for x in abs_e if x>150)}/{len(abs_e)}; "
              f"mean |score|={sum(abs_s)/len(abs_s):.0f}, |score|>150: {sum(1 for x in abs_s if x>150)}/{len(abs_s)}")
    bysig = defaultdict(lambda: [0, 0, 0, 0])
    for r in rows:
        g = bysig[r["sig"]]
        g[0] += 1; g[1] += r["optimal"]; g[2] += r["n_opt"] == 1; g[3] += (r["n_opt"] == 1 and not r["optimal"])
    print("\nTop classes by sample count:")
    for sig, g in sorted(bysig.items(), key=lambda kv: -kv[1][0])[:25]:
        print(f"  {sig:10s} n={g[0]:3d} opt={pct(g[1],g[0]):5.1f}% unique={g[2]:3d} unique_err={g[3]:2d}")
    print("\nTop error classes (>=3 errors):")
    errs = sorted(((g[0]-g[1], g[0], sig) for sig, g in bysig.items() if g[0]-g[1] >= 3), reverse=True)
    for e, nn, sig in errs[:20]:
        print(f"  {sig:10s} {e}/{nn} non-optimal")


if __name__ == "__main__":
    main()
