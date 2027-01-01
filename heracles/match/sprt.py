#!/usr/bin/env python3
"""6-core parallel Max Plus SPRT self-play harness for Heracles 68000 builds."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import math
import os
import queue
import sys
import threading
import time
import chess

sys.path.insert(0, os.path.dirname(__file__))
from mac_driver import HeraclesMacWorker, ROM_DEFAULT, check_inputs

OPENINGS_DEFAULT = os.path.join(os.path.dirname(__file__), "openings_6ply.fen")


def elo_diff(score):
    score = max(1e-6, min(1.0 - 1e-6, score))
    return -400.0 * math.log10(1.0 / score - 1.0)


def elo_error_95(w, d, l):
    n = w + d + l
    if n < 2:
        return 999.0
    mu = (w + 0.5 * d) / n
    var = (w * (1.0 - mu) ** 2 + d * (0.5 - mu) ** 2 + l * (0.0 - mu) ** 2) / n
    se = math.sqrt(max(var, 1e-9) / n)
    lo = elo_diff(mu - 1.96 * se)
    hi = elo_diff(mu + 1.96 * se)
    return 0.5 * (hi - lo)


def sprt_llr_trinomial(w, d, l, elo0, elo1):
    """Exact trinomial BayesElo-approximated / logistic SPRT LLR."""
    n = w + d + l
    if n == 0:
        return 0.0
    # Estimate draw ratio from data (clamped)
    p_w = (w + 0.5) / (n + 1.5)
    p_d = (d + 0.5) / (n + 1.5)
    p_l = (l + 0.5) / (n + 1.5)
    mu = p_w + 0.5 * p_d
    var = p_w * (1.0 - mu) ** 2 + p_d * (0.5 - mu) ** 2 + p_l * (0.0 - mu) ** 2
    var = max(var, 1e-6)
    s0 = 1.0 / (1.0 + 10.0 ** (-elo0 / 400.0))
    s1 = 1.0 / (1.0 + 10.0 ** (-elo1 / 400.0))
    # Normal-approximation LLR (standard Fishtest / OpenBench formula)
    return (n * (s1 - s0) * (2.0 * mu - s0 - s1)) / (2.0 * var)


def play_one_game(w_white, w_black, start_fen, base_ticks, inc_ticks,
                  fixed_movetime_ticks=0, max_depth=0, adjudicate=True):
    board = chess.Board(start_fen)
    w_white.new_game()
    w_black.new_game()
    w_white.set_fen(start_fen)
    w_black.set_fen(start_fen)

    rem_w = float(base_ticks)
    rem_b = float(base_ticks)

    stats = {
        "w_nodes": 0, "w_ticks": 0, "w_depth": 0, "w_moves": 0,
        "b_nodes": 0, "b_ticks": 0, "b_depth": 0, "b_moves": 0,
    }
    resign_streak_w = 0
    resign_streak_b = 0
    draw_streak = 0
    plies = 0

    ply_cap = 220 if adjudicate else 400
    while not board.is_game_over(claim_draw=True) and plies < ply_cap:
        is_white = (board.turn == chess.WHITE)
        eng = w_white if is_white else w_black
        opp = w_black if is_white else w_white

        if max_depth > 0:
            soft_t, hard_t = 0, 0
        elif fixed_movetime_ticks > 0:
            soft_t = fixed_movetime_ticks
            hard_t = fixed_movetime_ticks
        else:
            rem = rem_w if is_white else rem_b
            alloc = rem / 26.0 + inc_ticks * 0.75
            alloc = max(12.0, min(alloc, rem * 0.35))
            soft_t = int(round(alloc))
            hard_t = int(round(min(alloc * 2.0, max(18.0, rem * 0.65))))

        res = eng.search(soft_ticks=soft_t, hard_ticks=hard_t, max_depth=max_depth)
        mv_str = res["move"]
        sc = res["score"]
        spent = max(res["ticks"], 1)

        if max_depth == 0 and fixed_movetime_ticks == 0:
            if is_white:
                rem_w = rem_w - spent + inc_ticks
                if rem_w < -60:  # 1s grace on 68k clock
                    return 0.0, "time_w", plies, stats
                rem_w = max(rem_w, 12.0)
            else:
                rem_b = rem_b - spent + inc_ticks
                if rem_b < -60:
                    return 1.0, "time_b", plies, stats
                rem_b = max(rem_b, 12.0)

        if is_white:
            stats["w_nodes"] += res["nodes"]
            stats["w_ticks"] += max(res["ticks"], 1)
            stats["w_depth"] += res["depth"]
            stats["w_moves"] += 1
        else:
            stats["b_nodes"] += res["nodes"]
            stats["b_ticks"] += max(res["ticks"], 1)
            stats["b_depth"] += res["depth"]
            stats["b_moves"] += 1

        try:
            mv = chess.Move.from_uci(mv_str)
            if mv not in board.legal_moves:
                # Illegal move -> immediate loss for mover
                return (0.0 if is_white else 1.0), "illegal", plies, stats
        except Exception:
            return (0.0 if is_white else 1.0), "parse_err", plies, stats

        board.push(mv)
        eng.play_move(mv_str)
        opp.play_move(mv_str)
        plies += 1

        if not adjudicate:
            continue
        # Score from White's perspective
        w_sc = sc if is_white else -sc
        if plies >= 16:
            if w_sc >= 750:
                resign_streak_w += 1
                resign_streak_b = 0
            elif w_sc <= -750:
                resign_streak_b += 1
                resign_streak_w = 0
            else:
                resign_streak_w = 0
                resign_streak_b = 0

            if resign_streak_w >= 6:
                return 1.0, "adjud_w", plies, stats
            if resign_streak_b >= 6:
                return 0.0, "adjud_b", plies, stats

        if plies >= 70 and abs(w_sc) <= 15:
            draw_streak += 1
            if draw_streak >= 10:
                return 0.5, "adjud_d", plies, stats
        else:
            draw_streak = 0

    outcome = board.outcome(claim_draw=True)
    if outcome is None:
        return 0.5, "draw" if adjudicate else "ply_cap", plies, stats
    if outcome.winner is None:
        return 0.5, "draw", plies, stats
    return (1.0 if outcome.winner == chess.WHITE else 0.0), "mate", plies, stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="Baseline 800KB floppy .dsk")
    ap.add_argument("--test", required=True, help="Candidate 800KB floppy .dsk")
    ap.add_argument("--rom", default=ROM_DEFAULT)
    ap.add_argument("--openings", default=OPENINGS_DEFAULT)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--max-games", type=int, default=200)
    ap.add_argument("--tc", default="30+0.5", help="Fischer clock base+inc in Mac Plus 68k seconds (e.g. 30+0.5)")
    ap.add_argument("--movetime", type=float, default=0.0, help="Fixed movetime (overrides --tc if >0)")
    ap.add_argument("--depth", type=int, default=0, help="Fixed depth (overrides --tc/--movetime if >0)")
    ap.add_argument("--elo0", type=float, default=0.0)
    ap.add_argument("--elo1", type=float, default=20.0)
    ap.add_argument("--clock-scale", type=float, default=0.95)
    ap.add_argument("--no-sprt", action="store_true", help="Run all max-games without early SPRT stop")
    ap.add_argument("--no-adjudication", action="store_true",
                    help="Play out endgames without evaluation-based decisions (400-ply cap)")
    args = ap.parse_args()
    for disk in (args.base, args.test):
        check_inputs(args.rom, disk)

    with open(args.openings) as f:
        openings = [line.strip() for line in f if line.strip()]

    base_s, inc_s = (float(x) for x in args.tc.split("+")) if "+" in args.tc else (float(args.tc), 0.0)
    base_ticks = int(round(base_s * 60.15))
    inc_ticks = int(round(inc_s * 60.15))
    fixed_mt_ticks = int(round(args.movetime * 60.15)) if args.movetime > 0 else 0

    # Build paired game tasks (test_as_white = True/False for each opening)
    tasks = queue.Queue()
    n_pairs = (args.max_games + 1) // 2
    for p in range(n_pairs):
        fen = openings[p % len(openings)]
        tasks.put((p * 2, fen, True))
        if p * 2 + 1 < args.max_games:
            tasks.put((p * 2 + 1, fen, False))

    stop_evt = threading.Event()
    lock = threading.Lock()
    game_scores = {}
    agg = {
        "w": 0, "d": 0, "l": 0, "plies": 0,
        "base_nodes": 0, "base_ticks": 0, "base_depth": 0, "base_moves": 0,
        "test_nodes": 0, "test_ticks": 0, "test_depth": 0, "test_moves": 0,
        "reasons": {},
    }
    t_start = time.monotonic()
    bound_lo = math.log(0.05 / 0.95)   # -2.9444
    bound_hi = math.log(0.95 / 0.05)   # +2.9444
    verdict = "INCONCLUSIVE"

    def worker_fn(wid):
        nonlocal verdict
        wb = wt = None
        try:
            wb = HeraclesMacWorker(args.base, rom_path=args.rom, clock_scale=args.clock_scale)
            wt = HeraclesMacWorker(args.test, rom_path=args.rom, clock_scale=args.clock_scale)
            while not stop_evt.is_set():
                try:
                    gid, fen, test_is_white = tasks.get_nowait()
                except queue.Empty:
                    break
                if test_is_white:
                    res, reason, plies, st = play_one_game(
                        wt, wb, fen, base_ticks, inc_ticks, fixed_mt_ticks, args.depth,
                        adjudicate=not args.no_adjudication)
                    test_score = res
                    tn, tt, td, tm = st["w_nodes"], st["w_ticks"], st["w_depth"], st["w_moves"]
                    bn, bt, bd, bm = st["b_nodes"], st["b_ticks"], st["b_depth"], st["b_moves"]
                else:
                    res, reason, plies, st = play_one_game(
                        wb, wt, fen, base_ticks, inc_ticks, fixed_mt_ticks, args.depth,
                        adjudicate=not args.no_adjudication)
                    test_score = 1.0 - res
                    bn, bt, bd, bm = st["w_nodes"], st["w_ticks"], st["w_depth"], st["w_moves"]
                    tn, tt, td, tm = st["b_nodes"], st["b_ticks"], st["b_depth"], st["b_moves"]

                with lock:
                    game_scores[gid] = test_score
                    if test_score == 1.0: agg["w"] += 1
                    elif test_score == 0.0: agg["l"] += 1
                    else: agg["d"] += 1
                    agg["plies"] += plies
                    agg["base_nodes"] += bn; agg["base_ticks"] += bt
                    agg["base_depth"] += bd; agg["base_moves"] += bm
                    agg["test_nodes"] += tn; agg["test_ticks"] += tt
                    agg["test_depth"] += td; agg["test_moves"] += tm
                    agg["reasons"][reason] = agg["reasons"].get(reason, 0) + 1

                    n = agg["w"] + agg["d"] + agg["l"]
                    llr = sprt_llr_trinomial(agg["w"], agg["d"], agg["l"], args.elo0, args.elo1)
                    if n % 10 == 0 or n == args.max_games or (not args.no_sprt and (llr >= bound_hi or llr <= bound_lo)):
                        sc = (agg["w"] + 0.5 * agg["d"]) / n
                        elo = elo_diff(sc)
                        err = elo_error_95(agg["w"], agg["d"], agg["l"])
                        dt = time.monotonic() - t_start
                        b_nps = agg["base_nodes"] / (agg["base_ticks"] / 60.15) if agg["base_ticks"] else 0
                        t_nps = agg["test_nodes"] / (agg["test_ticks"] / 60.15) if agg["test_ticks"] else 0
                        b_d = agg["base_depth"] / max(agg["base_moves"], 1)
                        t_d = agg["test_depth"] / max(agg["test_moves"], 1)
                        print(f"[{n:3d}/{args.max_games}] +{agg['w']} ={agg['d']} -{agg['l']} | "
                              f"Elo {elo:+6.1f} +/- {err:4.1f} | LLR {llr:+5.2f} | "
                              f"68k NPS: {b_nps:5.0f}->{t_nps:5.0f} (d {b_d:.2f}->{t_d:.2f}) | {dt:.1f}s",
                              flush=True)
                    if not args.no_sprt:
                        if llr >= bound_hi:
                            verdict = "H1 ACCEPTED (PASS)"
                            stop_evt.set()
                        elif llr <= bound_lo:
                            verdict = "H0 REJECTED (FAIL)"
                            stop_evt.set()
        except Exception:
            stop_evt.set()
            raise
        finally:
            if wb: wb.close()
            if wt: wt.close()

    tc_lbl = f"d={args.depth}" if args.depth else (f"{args.movetime}s/mv" if args.movetime > 0 else f"TC {args.tc}s 68k")
    print(f"Starting SPRT [{args.elo0:+.0f}, {args.elo1:+.0f}] | workers={args.workers} | "
          f"{tc_lbl} | max_games={args.max_games}",
          flush=True)

    # Propagate boot/worker failures instead of reporting a partial match as successful.
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(worker_fn, range(args.workers)))

    n = agg["w"] + agg["d"] + agg["l"]
    dt = time.monotonic() - t_start
    sc = (agg["w"] + 0.5 * agg["d"]) / max(n, 1)
    elo = elo_diff(sc)
    err = elo_error_95(agg["w"], agg["d"], agg["l"])
    llr = sprt_llr_trinomial(agg["w"], agg["d"], agg["l"], args.elo0, args.elo1)
    emu_tot = (agg["base_ticks"] + agg["test_ticks"]) / 60.15
    print(f"\nRESULT: {verdict} | {n} games (+{agg['w']} ={agg['d']} -{agg['l']}) | "
          f"Elo {elo:+.1f} +/- {err:.1f} | LLR {llr:+.2f}")
    pair_scores = [(s + game_scores[gid + 1]) / 2
                   for gid, s in game_scores.items() if gid % 2 == 0 and gid + 1 in game_scores]
    if 1 < len(pair_scores) <= len(openings):
        mean = sum(pair_scores) / len(pair_scores)
        se = math.sqrt(sum((value - mean) ** 2 for value in pair_scores)
                       / (len(pair_scores) * (len(pair_scores) - 1)))
        print(f"Paired: {len(pair_scores)} openings | Elo {elo_diff(mean):+.1f} "
              f"[{elo_diff(mean - 1.96 * se):+.1f}, {elo_diff(mean + 1.96 * se):+.1f}] (95%)")
    print(f"Wall: {dt:.2f}s ({n/max(dt,1e-6):.1f} games/s) | Total 68k time: {emu_tot:.0f}s ({emu_tot/max(dt,1e-6):.0f}x aggregate)")
    print(f"Endings: {agg['reasons']}")


if __name__ == "__main__":
    main()
