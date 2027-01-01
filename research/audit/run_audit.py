"""Diagnostic 2: Exact work accounting and normalized-work matches for Stockfish search + H112 eval."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import statistics
import subprocess
import time
import chess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = HERE / "build"
OPENINGS = [l.strip() for l in (REPO / "heracles/match/openings_6ply.fen").read_text().splitlines() if l.strip()]

from build import HH_EXE, SH_EXE


def run_uci(exe, init_cmds, fens, limit):
    p = subprocess.Popen([str(exe)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True, bufsize=1)
    for c in init_cmds:
        p.stdin.write(c + "\n")
    p.stdin.write("isready\n")
    p.stdin.flush()
    while p.stdout.readline().strip() != "readyok":
        pass

    rows = []
    for fen in fens:
        p.stdin.write("ucinewgame\nisready\n")
        p.stdin.flush()
        while p.stdout.readline().strip() != "readyok":
            pass
        p.stdin.write(f"position fen {fen}\ngo nodes {limit}\n")
        p.stdin.flush()
        depth = 0
        seldepth = 0
        score = None
        audit = {}
        best = None
        while True:
            line = p.stdout.readline()
            if not line:
                raise RuntimeError(f"Engine died on {fen}")
            line = line.strip()
            if line.startswith("info depth "):
                toks = line.split()
                if "depth" in toks:
                    depth = int(toks[toks.index("depth") + 1])
                if "seldepth" in toks:
                    seldepth = int(toks[toks.index("seldepth") + 1])
                if "cp" in toks:
                    score = int(toks[toks.index("cp") + 1])
            elif line.startswith("info string audit "):
                toks = line.split()[3:]
                for i in range(0, len(toks), 2):
                    audit[toks[i]] = int(toks[i + 1])
            elif line.startswith("bestmove "):
                best = line.split()[1]
                break
        rows.append(dict(fen=fen, best=best, depth=depth, seldepth=seldepth, score=score, audit=audit))
    p.stdin.write("quit\n")
    p.stdin.flush()
    p.wait(timeout=5)
    return rows


def verify_parity():
    simple_exe = REPO / "research/simple/build/simple.exe"
    fens = OPENINGS[:10]
    a = run_uci(HH_EXE, [], fens, 16384)
    b = run_uci(simple_exe, [], fens, 16384)
    for x, y in zip(a, b):
        assert x["best"] == y["best"] and x["depth"] == y["depth"] and x["score"] == y["score"], (x, y)
    print(f"HH parity OK vs simple.exe on {len(fens)} positions (exact move/depth/score)")

    sflab_exe = REPO / "heracles/build/ceiling/work/bin/sflab.exe"
    c = run_uci(SH_EXE, ["setoption name Hash value 1", "setoption name HerScale value 1800",
                         "setoption name HerStats value 1"], fens[:5], 16384)
    d = run_uci(sflab_exe, ["setoption name Hash value 1", "setoption name HerScale value 1800"],
                fens[:5], 16384)
    for x, y in zip(c, d):
        assert x["best"] == y["best"] and x["depth"] == y["depth"], (x, y)
    print(f"SH parity OK vs sflab.exe on 5 positions (exact move/depth)")


def probe_work(n=100, limit=160000):
    fens = OPENINGS[:n]
    configs = [
        ("HH-160k", HH_EXE, []),
        ("SH1800-160k", SH_EXE, [
            "setoption name Hash value 1", "setoption name HerScale value 1800",
            "setoption name HerClearEvalTT value 1", "setoption name HerStats value 1"]),
        ("SH2500-160k", SH_EXE, [
            "setoption name Hash value 1", "setoption name HerScale value 2500",
            "setoption name HerClearEvalTT value 1", "setoption name HerStats value 1"]),
        ("SH1800-clean", SH_EXE, [
            "setoption name Hash value 1", "setoption name HerScale value 1800",
            "setoption name HerCleanEval value 1",
            "setoption name HerClearEvalTT value 1", "setoption name HerStats value 1"]),
        ("SH1800-nocorr", SH_EXE, [
            "setoption name Hash value 1", "setoption name HerScale value 1800",
            "setoption name HerCleanEval value 1", "setoption name HerCorrMode value 1",
            "setoption name HerClearEvalTT value 1", "setoption name HerStats value 1"]),
    ]
    summary = {}
    for name, exe, init in configs:
        t0 = time.monotonic()
        rows = run_uci(exe, init, fens, limit)
        dt = time.monotonic() - t0
        keys = ["entries", "ab", "q", "make", "null", "eval", "miss", "hit", "ttp", "tth"]
        means = {k: round(statistics.mean(r["audit"].get(k, 0) for r in rows), 1) for k in keys}
        means["depth"] = round(statistics.mean(r["depth"] for r in rows), 2)
        means["wall_s"] = round(dt, 2)
        summary[name] = means
        print(f"{name:15s} depth={means['depth']:5.2f} entries={means['entries']:8.0f} "
              f"ab={means['ab']:7.0f} q={means['q']:7.0f} make={means['make']:8.0f} "
              f"eval={means['eval']:7.0f} miss={means['miss']:7.0f} hit={means['hit']:7.0f} "
              f"({dt:.1f}s)", flush=True)

    hh = summary["HH-160k"]
    print("\n--- Ratios vs HH-160k ---")
    for name, m in summary.items():
        if name == "HH-160k":
            continue
        print(f"{name:15s} entries={m['entries']/hh['entries']:.3f}x "
              f"make={m['make']/hh['make']:.3f}x eval={m['eval']/hh['eval']:.3f}x "
              f"miss={m['miss']/hh['miss']:.3f}x depth={m['depth']-hh['depth']:+.2f}")
    (HERE / "work_audit.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


def start_eng(spec):
    exe, init = spec
    p = subprocess.Popen([str(exe)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True, bufsize=1)
    for c in init:
        p.stdin.write(c + "\n")
    p.stdin.write("isready\n")
    p.stdin.flush()
    while p.stdout.readline().strip() != "readyok":
        pass
    return p


def play_game(engs, limits, fen):
    b = chess.Board(fen)
    first = b.turn
    moves = []
    stats = [{}, {}]
    turns = [0, 0]
    for p in engs:
        p.stdin.write("ucinewgame\nisready\n")
        p.stdin.flush()
        while p.stdout.readline().strip() != "readyok":
            pass
    while True:
        o = b.outcome(claim_draw=True)
        if o:
            sc = 0.5 if o.winner is None else float(o.winner == first)
            return sc, len(moves), o.termination.name, turns, stats
        if len(moves) >= 400:
            return 0.5, len(moves), "cap", turns, stats
        side = 0 if b.turn == first else 1
        p = engs[side]
        cmd = f"position fen {fen}" + (" moves " + " ".join(moves) if moves else "") + f"\ngo nodes {limits[side]}\n"
        p.stdin.write(cmd)
        p.stdin.flush()
        best = None
        while True:
            line = p.stdout.readline()
            if not line:
                raise RuntimeError(f"Engine {side} died")
            line = line.strip()
            if line.startswith("info string audit "):
                toks = line.split()[3:]
                for i in range(0, len(toks), 2):
                    k = toks[i]
                    stats[side][k] = stats[side].get(k, 0) + int(toks[i + 1])
            elif line.startswith("bestmove "):
                best = line.split()[1]
                break
        m = chess.Move.from_uci(best)
        if m not in b.legal_moves:
            raise RuntimeError(f"Illegal {best} in {b.fen()}")
        b.push(m)
        moves.append(best)
        turns[side] += 1


def elo(p):
    p = min(max(p, 1e-4), 1 - 1e-4)
    return 400 * math.log10(p / (1 - p))


def run_match(tag, spec_a, lim_a, spec_b, lim_b, first=100, pairs=100, workers=3):
    fens = OPENINGS[first:first + pairs]
    t0 = time.monotonic()

    def worker(batch):
        ea, eb = start_eng(spec_a), start_eng(spec_b)
        out = []
        try:
            for idx, fen in batch:
                s1 = play_game((ea, eb), (lim_a, lim_b), fen)
                s2 = play_game((eb, ea), (lim_b, lim_a), fen)
                out.append((idx, s1[0], 1.0 - s2[0], s1[1], s2[1], s1[3], s2[3], s1[4], s2[4]))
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

    pair_scores = [(r[1] + r[2]) / 2 for r in res]
    games = [g for r in res for g in (r[1], r[2])]
    m = statistics.mean(pair_scores)
    se = statistics.stdev(pair_scores) / math.sqrt(len(pair_scores))
    lo, hi = m - 1.96 * se, m + 1.96 * se
    wdl = [games.count(1.0), games.count(0.5), games.count(0.0)]

    # Aggregate mean per-turn stats for A and B
    tot_turns = [0, 0]
    tot_stats = [{}, {}]
    for r in res:
        # s1: A=0, B=1; s2: B=0, A=1
        tot_turns[0] += r[5][0] + r[6][1]
        tot_turns[1] += r[5][1] + r[6][0]
        for k, v in r[7][0].items(): tot_stats[0][k] = tot_stats[0].get(k, 0) + v
        for k, v in r[8][1].items(): tot_stats[0][k] = tot_stats[0].get(k, 0) + v
        for k, v in r[7][1].items(): tot_stats[1][k] = tot_stats[1].get(k, 0) + v
        for k, v in r[8][0].items(): tot_stats[1][k] = tot_stats[1].get(k, 0) + v

    mean_a = {k: round(v / max(1, tot_turns[0]), 1) for k, v in tot_stats[0].items()}
    mean_b = {k: round(v / max(1, tot_turns[1]), 1) for k, v in tot_stats[1].items()}
    dt = round(time.monotonic() - t0, 1)
    rec = dict(tag=tag, first=first, pairs=pairs, lim_a=lim_a, lim_b=lim_b,
               wdl=wdl, score=round(m, 4), elo=round(elo(m), 1),
               lo=round(elo(lo), 1), hi=round(elo(hi), 1),
               mean_a=mean_a, mean_b=mean_b, seconds=dt)
    print(f"{tag:24s} WDL={wdl} score={100*m:5.2f}% Elo={rec['elo']:+6.1f} [{rec['lo']:+6.1f},{rec['hi']:+6.1f}] ({dt}s)", flush=True)
    print(f"   A/turn: entries={mean_a.get('entries')} make={mean_a.get('make')} eval={mean_a.get('eval')} miss={mean_a.get('miss')}", flush=True)
    print(f"   B/turn: entries={mean_b.get('entries')} make={mean_b.get('make')} eval={mean_b.get('eval')} miss={mean_b.get('miss')}", flush=True)
    with (HERE / "matches.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


def run_suite(pairs=100, budget=64000, first=100, workers=3):
    hh = (HH_EXE, [])
    base_sh = ["setoption name Hash value 1", "setoption name HerScale value 1800",
               "setoption name HerClearEvalTT value 1", "setoption name HerStats value 1"]
    # 1. Baseline SH1800 equal lab_entries (fresh eval TT, clean openings [100..200))
    r0 = run_match("SH1800-entries", (SH_EXE, base_sh), budget, hh, budget, first, pairs, workers)
    # 2. Clean eval (no optimism, no rule50 damping)
    run_match("SH1800-clean", (SH_EXE, base_sh + ["setoption name HerCleanEval value 1"]),
              budget, hh, budget, first, pairs, workers)
    # 3. Clean eval + NO correction history
    run_match("SH1800-clean-nocorr", (SH_EXE, base_sh + ["setoption name HerCleanEval value 1",
                                                         "setoption name HerCorrMode value 1"]),
              budget, hh, budget, first, pairs, workers)
    # 4. Clean eval + pawn-only correction history (closer to Heracles' corrhist!)
    run_match("SH1800-clean-pawncorr", (SH_EXE, base_sh + ["setoption name HerCleanEval value 1",
                                                           "setoption name HerCorrMode value 2"]),
              budget, hh, budget, first, pairs, workers)
    # 5. Equal make_moves! Match SH's do_move budget to HH's observed mean make_moves per turn
    target_make = int(round(r0["mean_b"]["make"]))
    run_match("SH1800-clean-eqmake", (SH_EXE, base_sh + ["setoption name HerCleanEval value 1",
                                                         "setoption name HerLimitMode value 1"]),
              target_make, hh, budget, first, pairs, workers)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--verify", action="store_true")
    p.add_argument("--probe", action="store_true")
    p.add_argument("--matches", action="store_true")
    p.add_argument("--pairs", type=int, default=100)
    p.add_argument("--budget", type=int, default=64000)
    p.add_argument("--first", type=int, default=100)
    p.add_argument("-j", type=int, default=3)
    a = p.parse_args()
    if a.verify:
        verify_parity()
    if a.probe:
        probe_work()
    if a.matches:
        run_suite(a.pairs, a.budget, a.first, a.j)
