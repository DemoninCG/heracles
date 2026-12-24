#!/usr/bin/env python3
"""Heracles 3.5 Priority 1 Pilot:
  - §11: Separate positional evaluation P=(Ew-Eb)/2 from mover tempo T=(Ew+Eb)/2 on locked 3.4 H112
  - §17: Vary parent correction (raw vs half vs full) + margin in Q2 shortcut on locked 3.4 H112
  - §23b: Zero-extra-key Pawn+King CORR key vs plain Pawn CORR on locked 3.4 H112

Protocol:
  - Common control: locked 3.4 (W112_s2-loop-p1-joined, heracles/build/v34/final/uci)
  - 98,304 counts/move, 256 color-reversed opening pairs (512 games) per arm on
    opening lines 3000..3256 (keeping 32700..34700 strictly untouched for final confirm!)
  - Thermal guard: monitors Tctl <= 80 C, runs under power-saver profile.
"""
import argparse
from collections import Counter
from contextlib import closing
import gzip
import json
import multiprocessing as mp
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile
import time

import chess
import numpy as np

LAB = Path("/home/corban/heracles/heracles")
V34_UCI = LAB / "build/v34/final/uci"
V34_ENG = LAB / "build/v34/final/heracles/engine"
R3_GAMES = LAB / "review/measurement/v34/evidence/R3.jsonl.gz"
OUT = LAB / "build/v35/p1_screen"
EVID = LAB / "review/measurement/v35/p1_screen"

sys.path.insert(0, str(LAB / "review/measurement/v34"))
import lab as v34_lab  # noqa: E402
sys.path.insert(0, str(v34_lab.TUNE_DIR))
import match  # noqa: E402
from sprt import elo_ci  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v34/final"))
import engine34  # noqa: E402

BASE_FLAGS = ["-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=32"]
NODES = 98304
LO, HI = 3000, 3256  # 256 reversed pairs = 512 games per arm


def read_tctl() -> float:
    for hw in Path("/sys/class/hwmon").glob("hwmon*"):
        nm = (hw / "name").read_text().strip() if (hw / "name").exists() else ""
        if nm in ("k10temp", "coretemp", "zenpower"):
            t = hw / "temp1_input"
            if t.exists():
                return int(t.read_text().strip()) / 1000.0
    return 0.0


def cool_if_hot(limit_c: float = 78.0):
    t = read_tctl()
    if t >= limit_c:
        print(f"  [thermal] Tctl={t:.1f}C >= {limit_c}C, cooling 15s...", flush=True)
        while read_tctl() > limit_c - 6.0:
            time.sleep(5)


def measure_warm_tempo():
    """Sample non-check, non-EP warm boards from R3.jsonl.gz across all 8 phase buckets,
    evaluate both White-to-move (Ew) and Black-to-move (Eb) with locked 3.4 raw NNUE,
    and return exact per-bucket mean(T_raw), std(T_raw), mean(T_wtmp_16), mean(P), std(P)."""
    OUT.mkdir(parents=True, exist_ok=True)
    cache = OUT / "warm_tempo_h112.json"
    if cache.exists():
        return json.loads(cache.read_text())

    # Build a tiny raw-NNUE evaluator helper on locked 3.4 engine
    helper_c = OUT / "eval_pair_raw.c"
    helper_c.write_text(r"""
#include <stdio.h>
#include <string.h>
#include "engine_unity.c"
int main(void) {
    char line[256];
    Board b;
    board_init_tables();
    while (fgets(line, sizeof(line), stdin)) {
        size_t n = strlen(line);
        while (n && (line[n-1] == '\n' || line[n-1] == '\r')) line[--n] = 0;
        if (!n) continue;
        board_set_fen(&b, line);
        b.acc = NULL;
        int phase = b.phase < 0 ? 0 : (b.phase > 24 ? 24 : b.phase);
        int bkt = NNUE_PHASE_BKT[phase];
        b.side = WHITE;
        int ew = (int)nnue_eval_board(&b) + (int)b.mat;
        b.side = BLACK;
        int eb = (int)nnue_eval_board(&b) - (int)b.mat;
        printf("%d %d %d\n", bkt, ew, eb);
    }
    return 0;
}
""")
    helper_exe = OUT / "eval_pair_raw"
    sp.run(["gcc", "-O3", "-std=c99", *BASE_FLAGS, "-I", str(V34_ENG),
            str(helper_c), "-o", str(helper_exe)], check=True)

    # Sample up to 3,000 non-check, non-EP boards per bucket from R3.jsonl.gz
    by_bkt = {b: [] for b in range(8)}
    seen = set()
    PHASE_WT = {chess.PAWN: 0, chess.KNIGHT: 1, chess.BISHOP: 1, chess.ROOK: 2, chess.QUEEN: 4, chess.KING: 0}
    PHASE_BKT = [0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7]
    with gzip.open(R3_GAMES, "rt") as f:
        _ = f.readline()
        for line in f:
            row = json.loads(line)
            for g in row["games"]:
                b = chess.Board(row["fen"])
                for idx, t in enumerate(g["turns"][:g["plies"]]):
                    if idx >= 4 and (idx % 2 == 0):
                        if not b.is_check() and b.ep_square is None:
                            ph = sum(PHASE_WT[p.piece_type] for p in b.piece_map().values())
                            bkt = PHASE_BKT[min(24, ph)]
                            if len(by_bkt[bkt]) < 2500:
                                key = b.board_fen()
                                if key not in seen:
                                    seen.add(key)
                                    by_bkt[bkt].append(b.fen())
                    b.push_uci(t[3])
            if all(len(v) >= 2500 for v in by_bkt.values()):
                break

    all_fens = [fen for b in range(8) for fen in by_bkt[b]]
    out = sp.check_output([str(helper_exe)], input=("\n".join(all_fens) + "\n").encode()).decode()

    # Also read stock NNUE_B1
    hdr_txt = (V34_ENG / "nnue_data_v33.h").read_text()
    m_b1 = re.search(r"NNUE_B1\[[^\]]+\]\s*=\s*\{([^}]+)\}", hdr_txt, re.S)
    b1_stock = [int(x) for x in re.findall(r"-?\d+", m_b1.group(1))]

    T_by = {b: [] for b in range(8)}
    P_by = {b: [] for b in range(8)}
    for ln in out.splitlines():
        bkt, ew, eb = map(int, ln.split())
        T_by[bkt].append(0.5 * (ew + eb))
        P_by[bkt].append(0.5 * (ew - eb))

    stats = {"buckets": {}}
    print("\n=== Locked 3.4 H112 Warm-Board Positional vs Tempo Census (R3.jsonl.gz) ===")
    for b in range(8):
        T = np.array(T_by[b], dtype=float)
        P = np.array(P_by[b], dtype=float)
        mean_T = float(T.mean())
        std_T = float(T.std())
        mean_T_wtmp = mean_T - b1_stock[b] / 16.0
        stats["buckets"][str(b)] = {
            "n": len(T),
            "b1_stock": b1_stock[b],
            "mean_T_cp": round(mean_T, 3),
            "std_T_cp": round(std_T, 3),
            "mean_T_wtmp_cp": round(mean_T_wtmp, 3),
            "std_P_cp": round(float(P.std()), 2),
        }
        print(f"  b{b} (n={len(T):4d}): B1={b1_stock[b]/16:5.1f} cp | mean(T)={mean_T:6.2f} cp (from W_tmp={mean_T_wtmp:+6.2f}) | std(T)={std_T:5.2f} cp | std(P)={P.std():6.1f} cp")
    cache.write_text(json.dumps(stats, indent=2) + "\n")
    return stats


def rewrite_head(hdr_path: Path, alpha_fn, gpos_fn, target_T_fn, stats):
    """Rewrite NNUE_W1 and NNUE_B1 in nnue_data_v33.h using exact P/T decomposition:
      W_pos = (W_us - W_th)/2,  W_tmp = (W_us + W_th)/2
      W_us' = g_pos * W_pos + alpha * W_tmp
      W_th' = -g_pos * W_pos + alpha * W_tmp
      B1'   = B1_stock + (1 - alpha) * mean(T_wtmp)*16 + (target_T - mean_T_stock)*16
    """
    txt = hdr_path.read_text()
    m_w1 = re.search(r"(static const int16_t NNUE_W1\[\d+\] = \{)([^}]+)(\};)", txt, re.S)
    m_b1 = re.search(r"(static const int16_t NNUE_B1\[\d+\] = \{)([^}]+)(\};)", txt, re.S)
    w1 = np.array([int(x) for x in re.findall(r"-?\d+", m_w1.group(2))], dtype=float).reshape(8, 224)
    b1 = np.array([int(x) for x in re.findall(r"-?\d+", m_b1.group(2))], dtype=float)

    new_w1 = np.zeros_like(w1, dtype=int)
    new_b1 = np.zeros_like(b1, dtype=int)
    for b in range(8):
        bs = stats["buckets"][str(b)]
        alpha = alpha_fn(b)
        gpos = gpos_fn(b)
        mean_T = bs["mean_T_cp"]
        mean_Tw = bs["mean_T_wtmp_cp"]
        tgt_T = target_T_fn(b, mean_T)

        wu = w1[b, :112]
        wt = w1[b, 112:]
        w_pos = 0.5 * (wu - wt)
        w_tmp = 0.5 * (wu + wt)
        wu_n = np.clip(np.rint(gpos * w_pos + alpha * w_tmp), -32000, 32000).astype(int)
        wt_n = np.clip(np.rint(-gpos * w_pos + alpha * w_tmp), -32000, 32000).astype(int)
        new_w1[b, :112] = wu_n
        new_w1[b, 112:] = wt_n

        # Keep mean(T) exact: new B1 = stock B1 + (1-alpha)*mean_Tw*16 + (tgt_T - mean_T)*16
        b1_n = int(round(b1[b] + (1.0 - alpha) * mean_Tw * 16.0 + (tgt_T - mean_T) * 16.0))
        new_b1[b] = b1_n

    def fmt_arr(arr, per_line=12):
        flat = arr.ravel().tolist()
        lines = []
        for i in range(0, len(flat), per_line):
            lines.append("    " + ", ".join(f"{v:6d}" for v in flat[i : i + per_line]) + ",")
        return "\n" + "\n".join(lines) + "\n"

    txt = txt[:m_w1.start(2)] + fmt_arr(new_w1, 12) + txt[m_w1.end(2):]
    m_b1 = re.search(r"(static const int16_t NNUE_B1\[\d+\] = \{)([^}]+)(\};)", txt, re.S)
    txt = txt[:m_b1.start(2)] + fmt_arr(new_b1, 8) + txt[m_b1.end(2):]
    hdr_path.write_text(txt)
    return new_b1.tolist()


def build_arm(name: str, stats):
    arm_dir = OUT / name
    uci_bin = arm_dir / "uci"
    if uci_bin.exists():
        return uci_bin
    arm_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        src = engine34.extract(Path(td))
        eng = src / "engine"
        flags = list(BASE_FLAGS)
        hdr = eng / "nnue_data_v33.h"

        if name == "s11_var50_same":
            rewrite_head(hdr, lambda b: 0.5, lambda b: 1.0, lambda b, m: m, stats)
        elif name == "s11_var0_same":
            rewrite_head(hdr, lambda b: 0.0, lambda b: 1.0, lambda b, m: m, stats)
        elif name == "s11_var0_flat20":
            rewrite_head(hdr, lambda b: 0.0, lambda b: 1.0, lambda b, m: 20.0, stats)
        elif name == "s11_var0_flat12":
            rewrite_head(hdr, lambda b: 0.0, lambda b: 1.0, lambda b, m: 12.0, stats)
        elif name == "s11_var50_cap22":
            rewrite_head(hdr, lambda b: 0.5, lambda b: 1.0, lambda b, m: min(m, 22.0), stats)
        elif name == "s11_bias_m12":
            # Control: simple bias shift -12 cp on b>=3 without damping W_tmp
            rewrite_head(hdr, lambda b: 1.0, lambda b: 1.0, lambda b, m: m - (12.0 if b >= 3 else 0.0), stats)
        elif name == "s11_pos95_var50_cap22":
            rewrite_head(hdr, lambda b: 0.5, lambda b: 0.95, lambda b, m: min(m, 22.0), stats)
        elif name in ("s17_q2_raw", "s17_q2_half", "s17_q2_raw_m16"):
            # Separate qparent_stack for Q2 shortcut (main-search eval_stack stays corrected!)
            sc = (eng / "search.c").read_text()
            sc = sc.replace("    Score        eval_stack[MAX_PLY];",
                            "    Score        eval_stack[MAX_PLY];\n    Score        qparent_stack[MAX_PLY];", 1)
            sc = sc.replace("        g_ctx.eval_stack[ply] = SCORE_NONE;",
                            "        g_ctx.eval_stack[ply] = SCORE_NONE;\n        g_ctx.qparent_stack[ply] = SCORE_NONE;", 1)
            sc = sc.replace("            g_ctx.eval_stack[ply] = SCORE_NONE;",
                            "            g_ctx.eval_stack[ply] = SCORE_NONE;\n            g_ctx.qparent_stack[ply] = SCORE_NONE;", 1)
            if name == "s17_q2_half":
                qval = "(Score)(((int)raw_eval + (int)static_eval) >> 1)"
            else:
                qval = "raw_eval"
            sc = sc.replace("            g_ctx.eval_stack[ply] = static_eval;",
                            f"            g_ctx.eval_stack[ply] = static_eval;\n            g_ctx.qparent_stack[ply] = {qval};", 1)
            (eng / "search.c").write_text(sc)
            qh = (eng / "quiet.h").read_text()
            qh = qh.replace("Score parent = g_ctx.eval_stack[ply-1];",
                            "Score parent = g_ctx.qparent_stack[ply-1];", 1)
            (eng / "quiet.h").write_text(qh)
            if name == "s17_q2_raw_m16":
                flags = ["-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=16"]
        elif name == "s23_pkcorr":
            # Zero-extra-key Pawn+King CORR using already-maintained nplist[0][0] & nplist[1][0]!
            ch = (eng / "correction.h").read_text()
            old_r = "    uint16_t key = b->acc->pawn_key;"
            new_r = "    uint16_t key = (uint16_t)(b->acc->pawn_key ^ ((uint16_t)SQ64_TBL[b->nplist[0][0]] * 257u) ^ ((uint16_t)SQ64_TBL[b->nplist[1][0]] * 1031u)) & 16383u;"
            assert ch.count(old_r) == 1
            ch = ch.replace(old_r, new_r, 1)
            old_w = "    gravity(&correction.pawn[b->side][b->acc->pawn_key], bonus, magnitude);"
            new_w = "    uint16_t pkk = (uint16_t)(b->acc->pawn_key ^ ((uint16_t)SQ64_TBL[b->nplist[0][0]] * 257u) ^ ((uint16_t)SQ64_TBL[b->nplist[1][0]] * 1031u)) & 16383u;\n    gravity(&correction.pawn[b->side][pkk], bonus, magnitude);"
            assert ch.count(old_w) == 1
            ch = ch.replace(old_w, new_w, 1)
            (eng / "correction.h").write_text(ch)
        else:
            raise ValueError(f"Unknown arm {name}")

        srcs = [str(eng / "engine_unity.c"), str(eng / "uci.c")]
        sp.run(["gcc", "-O3", "-std=c99", *flags, "-I", str(eng), *srcs, "-o", str(uci_bin)], check=True)
    # Smoke test perft(3) & 1000-node go
    out = sp.check_output([str(uci_bin)], input=b"uci\nisready\nposition startpos\ngo nodes 2048\nquit\n").decode()
    assert "bestmove " in out, f"UCI smoke test failed for {name}"
    return uci_bin


def _play_pair(args):
    line, fen, test_exe, base_exe, nodes = args
    legs = []
    for reverse in (False, True):
        with closing(match.Engine(test_exe)) as a, closing(match.Engine(base_exe)) as b:
            score, plies, why = match.play(b, a, fen, nodes) if reverse else match.play(a, b, fen, nodes)
            legs.append([1.0 - score if reverse else score, plies, why])
    return [line, *legs]


def run_screen(name: str, test_exe: Path, workers: int = 12, lo: int = LO, hi: int = HI):
    dest = EVID / name
    dest.mkdir(parents=True, exist_ok=True)
    ledger = dest / "pairs.jsonl"
    res_path = dest / "result.json"
    if res_path.exists():
        r = json.loads(res_path.read_text())
        if r["pairs"] == (hi - lo):
            print(f"  [cached] {name:24s}: WDL={r['wdl']} Elo={r['elo']:+6.2f} CI={r['ci95']}", flush=True)
            return r

    done = [json.loads(s)[0] for s in ledger.read_text().splitlines()] if ledger.exists() else []
    assert done == list(range(lo, lo + len(done)))
    start = lo + len(done)
    fens = v34_lab.book(start, hi)
    todo = [(i, fen, str(test_exe), str(V34_UCI), NODES) for i, fen in enumerate(fens, start)]

    t0 = time.time()
    cool_if_hot()
    with mp.Pool(workers) as pool, ledger.open("a", buffering=1) as fh:
        # Process in thermally-monitored chunks of 64 pairs
        for off in range(0, len(todo), 64):
            cool_if_hot()
            chunk = todo[off : off + 64]
            for row in pool.imap(_play_pair, chunk):
                assert all(g[2] not in ("flag", "illegal") for g in row[1:]), f"Bad game {row}"
                print(json.dumps(row), file=fh)
            done_n = len(done) + off + len(chunk)
            print(f"  {name:24s} {done_n:3d}/{hi-lo} pairs ({time.time()-t0:.0f}s, Tctl={read_tctl():.1f}C)", flush=True)

    rows = [json.loads(s) for s in ledger.read_text().splitlines()]
    games = [g for _, *legs in rows for g in legs]
    penta = [0] * 5
    for _, a, b in rows:
        penta[int(2 * (a[0] + b[0]))] += 1
    elo, low, high, score = elo_ci(penta)
    r = {
        "arm": name,
        "nodes": NODES,
        "lines": [lo, hi],
        "pairs": len(rows),
        "wdl": [sum(g[0] == s for g in games) for s in (1, 0.5, 0)],
        "penta": penta,
        "score": round(score, 5),
        "elo": round(elo, 2),
        "ci95": [round(low, 2), round(high, 2)],
        "wall_s": round(time.time() - t0, 1),
    }
    res_path.write_text(json.dumps(r, indent=2) + "\n")
    print(f"==> RESULT {name:22s}: WDL={r['wdl']} penta={penta} Elo={r['elo']:+6.2f} [{low:+6.2f}, {high:+6.2f}] ({r['wall_s']}s)", flush=True)
    return r


ALL_ARMS = [
    "s11_var50_same",
    "s11_var0_same",
    "s11_var0_flat20",
    "s11_var0_flat12",
    "s11_var50_cap22",
    "s11_bias_m12",
    "s11_pos95_var50_cap22",
    "s17_q2_raw",
    "s17_q2_half",
    "s17_q2_raw_m16",
    "s23_pkcorr",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--census-only", action="store_true")
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--lo", type=int, default=LO)
    ap.add_argument("--hi", type=int, default=HI)
    ap.add_argument("arms", nargs="*", default=ALL_ARMS)
    args = ap.parse_args()

    stats = measure_warm_tempo()
    if args.census_only:
        for a in args.arms:
            exe = build_arm(a, stats)
            print(f"  Built & smoke-tested {a}: {exe}")
        return

    summary = []
    for a in args.arms:
        exe = build_arm(a, stats)
        r = run_screen(a, exe, workers=args.workers, lo=args.lo, hi=args.hi)
        summary.append(r)

    print("\n" + "=" * 84)
    print(f"HERACLES 3.5 PRIORITY 1 SCREEN SUMMARY ({args.hi - args.lo} pairs @ {NODES} nodes vs locked 3.4)")
    print("=" * 84)
    for r in sorted(summary, key=lambda x: -x["elo"]):
        print(f"  {r['arm']:24s}: Elo {r['elo']:+6.2f} [{r['ci95'][0]:+6.2f}, {r['ci95'][1]:+6.2f}]  WDL={r['wdl']}  penta={r['penta']}")
    (EVID / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    main()
