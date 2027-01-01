"""Diagnostic 2 follow-up: isolate Stockfish-19-style 5-table correction history + Q-search correction
directly inside Heracles 3.6's OWN search (research/simple copy in build/, leaving simple/ untouched).

Modes via HH_CORR env var:
  0 = exact Heracles 3.6 baseline (verified bit-identical to simple.exe)
  1 = 3.6's existing 2-table corrhist + applied in qsearch stand_pat
  2 = SF19-style 5-table corrhist (pawn, minor, nonPawnW, nonPawnB, cont2+cont4) + residual update, main search ONLY
  3 = SF19-style 5-table corrhist + residual update, BOTH main search AND qsearch stand_pat
  4 = SF19-style 5-table corrhist (stronger gain 1.5x) + residual update, BOTH main search AND qsearch stand_pat
"""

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

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ENGINE = REPO / "heracles/engine"
SIMPLE = REPO / "research/simple"
BUILD = HERE / "build"
EXE = BUILD / ("hh_corr.exe" if os.name == "nt" else "hh_corr")
OPENINGS = [l.strip() for l in (REPO / "heracles/match/openings_6ply.fen").read_text().splitlines() if l.strip()]


def build():
    BUILD.mkdir(parents=True, exist_ok=True)
    # Patch a private copy of search.c and history.c in research/audit/build/
    s_src = (SIMPLE / "search.c").read_text(encoding="utf-8")
    h_src = (SIMPLE / "history.c").read_text(encoding="utf-8")

    # 1. Pad path stack by 4 instead of 2 so path[ply-4] is safe
    assert "static Ply stack[MAX_PLY + 2];\nPly *const path = stack + 2;" in s_src
    s_src = s_src.replace(
        "static Ply stack[MAX_PLY + 2];\nPly *const path = stack + 2;",
        "static Ply stack[MAX_PLY + 4];\nPly *const path = stack + 4;\nextern int g_corr_mode;",
        1,
    )

    # 2. In stand_pat: optionally apply corrected() in qsearch when g_corr_mode in {1, 3, 4}
    old_sp = "    return eval_position(b);\n}"
    new_sp = (
        "    int raw_q = eval_position(b);\n"
        "    if (g_corr_mode == 1 || g_corr_mode >= 3) return corrected(b, ply, raw_q);\n"
        "    return raw_q;\n}"
    )
    assert s_src.count(old_sp) == 1
    s_src = s_src.replace(old_sp, new_sp, 1)

    # 3. Also in tactical_reply: record path[ply] move & destination for continuation corrhist in qsearch when mode >= 3
    old_tr = "    Undo undo;\n    if (!make_move(b, move, &undo)) return -SCORE_INF;\n    int score = -quiescence(b, -beta, -alpha, ply+1, in_check(b, b->side), false);"
    new_tr = (
        "    Undo undo;\n    if (!make_move(b, move, &undo)) return -SCORE_INF;\n"
        "    if (g_corr_mode >= 3) { path[ply].move = move; path[ply].destination = b->sq[MV_TO88(move)] * 64 + MV_TO64(move); }\n"
        "    int score = -quiescence(b, -beta, -alpha, ply+1, in_check(b, b->side), false);"
    )
    assert old_tr in s_src
    s_src = s_src.replace(old_tr, new_tr, 1)

    # 4. In search() learn_error site: for mode >= 2 use residual error (n.best - eval) like SF19!
    old_le = (
        "    if (raw != SCORE_NONE && !MV_IS_TACTICAL(n.winner) && abs(n.best) < SCORE_MATE_IN_MAX &&\n"
        "        (flag == TT_EXACT || (flag == TT_LOWER ? n.best > raw : n.best < raw)))\n"
        "        learn_error(b, ply, n.depth, n.best - raw);"
    )
    new_le = (
        "    if (raw != SCORE_NONE && !MV_IS_TACTICAL(n.winner) && abs(n.best) < SCORE_MATE_IN_MAX) {\n"
        "        int ref = (g_corr_mode >= 2) ? eval : raw;\n"
        "        if (flag == TT_EXACT || (flag == TT_LOWER ? n.best > ref : n.best < ref))\n"
        "            learn_error(b, ply, n.depth, n.best - ref);\n"
        "    }"
    )
    assert old_le in s_src
    s_src = s_src.replace(old_le, new_le, 1)

    # 5. Upgrade history.c with SF19-style 5-table correction history (~320 KiB total RAM on 68K!)
    corr_block = r"""
#include <stdlib.h>
int g_corr_mode = 0;

static struct {
    int16_t pawn[2][16384];
    int16_t minor[2][16384];
    int16_t nonpawn[2][2][16384];
    int16_t cont[2][16384];
} sf_corr;

static void sf_corr_init_mode(void) {
    static int inited = 0;
    if (!inited) {
        const char *e = getenv("HH_CORR");
        g_corr_mode = e ? atoi(e) : 0;
        inited = 1;
    }
}

static uint32_t sf_hash_key(const Board *b, int kind) {
    /* kind: 0=pawn, 1=minor(N,B,K), 2=white non-pawn, 3=black non-pawn */
    uint32_t h = 0;
    if (kind == 0) {
        for (int s = 0; s < 2; ++s)
            for (int i = 0; i < b->pwcount[s]; ++i) {
                uint8_t sq = b->pwlist[s][i];
                h ^= PCSQ_TBL[MAKE_PC(s, PT_PAWN)][sq].zob;
            }
    } else if (kind == 1) {
        for (int s = 0; s < 2; ++s)
            for (int i = 0; i < b->npcount[s]; ++i) {
                uint8_t sq = b->nplist[s][i];
                uint8_t pc = b->sq[sq];
                uint8_t pt = PC_TYPE(pc);
                if (pt == PT_KNIGHT || pt == PT_BISHOP || pt == PT_KING)
                    h ^= PCSQ_TBL[pc][sq].zob;
            }
    } else {
        int s = (kind == 2) ? WHITE : BLACK;
        for (int i = 0; i < b->npcount[s]; ++i) {
            uint8_t sq = b->nplist[s][i];
            h ^= PCSQ_TBL[b->sq[sq]][sq].zob;
        }
    }
    return (h ^ (h >> 14)) & 16383u;
}

static inline void sf_grav_update(int16_t *cell, int bonus) {
    int v = *cell;
    int b = clamp(bonus, -256, 256);
    v += b - (v * abs(b)) / 1024;
    *cell = (int16_t)clamp(v, -1024, 1024);
}
"""
    assert "void clear_history(void)\n{\n    memset(&memory, 0, sizeof memory);\n}" in h_src
    h_src = h_src.replace(
        "void clear_history(void)\n{\n    memset(&memory, 0, sizeof memory);\n}",
        corr_block + "\nvoid clear_history(void)\n{\n    sf_corr_init_mode();\n    memset(&memory, 0, sizeof memory);\n    memset(&sf_corr, 0, sizeof sf_corr);\n}",
        1,
    )

    old_corr_fn = """int corrected(const Board *b, int ply, int raw)
{
    if (abs(raw) >= SCORE_MATE_IN_MAX) return raw;
    int *sequence = sequence_error(ply);
    int correction = *pawn_error(b) + (sequence ? *sequence : 0);
    return clamp(raw + ((correction * T_CORRG) >> 8),
                 1 - SCORE_MATE_IN_MAX, SCORE_MATE_IN_MAX - 1);
}

void learn_error(const Board *b, int ply, int depth, int error)
{
    int bonus = clamp(error * depth / 8, -256, 256);
    int *pawn = pawn_error(b), *sequence = sequence_error(ply);
    *pawn += bonus - ((*pawn * abs(bonus)) >> 10);
    if (sequence) *sequence += bonus - ((*sequence * abs(bonus)) >> 10);
}"""

    new_corr_fn = """int corrected(const Board *b, int ply, int raw)
{
    sf_corr_init_mode();
    if (abs(raw) >= SCORE_MATE_IN_MAX) return raw;
    if (g_corr_mode <= 1) {
        int *sequence = sequence_error(ply);
        int correction = *pawn_error(b) + (sequence ? *sequence : 0);
        return clamp(raw + ((correction * T_CORRG) >> 8),
                     1 - SCORE_MATE_IN_MAX, SCORE_MATE_IN_MAX - 1);
    }
    int us = b->side;
    int pcv = sf_corr.pawn[us][sf_hash_key(b, 0)];
    int micv = sf_corr.minor[us][sf_hash_key(b, 1)];
    int wnp = sf_corr.nonpawn[us][0][sf_hash_key(b, 2)];
    int bnp = sf_corr.nonpawn[us][1][sf_hash_key(b, 3)];
    int ccv = 0;
    int last = path[ply - 1].destination;
    if (last) {
        int p2 = path[ply - 2].destination;
        int p4 = path[ply - 4].destination;
        if (p2) ccv += sf_corr.cont[0][((p2 << 4) ^ last) & 16383];
        if (p4) ccv += sf_corr.cont[1][((p4 << 4) ^ last) & 16383];
    }
    /* Match Stockfish 19 relative weights (scaled from SF internal -> Heracles cp via /1.8!) */
    int cv = 15 * pcv + 11 * micv + 13 * (wnp + bnp) + 9 * ccv;
    int shift = (g_corr_mode == 4) ? 7 : 8; /* mode 2/3: /256 (~SF19/1.8); mode 4: /128 (~1.5x stronger) */
    int delta = cv >> shift;
    if (g_corr_mode == 4) delta = (cv * 3) >> 9; /* 1.5x of /256 */
    return clamp(raw + delta, 1 - SCORE_MATE_IN_MAX, SCORE_MATE_IN_MAX - 1);
}

void learn_error(const Board *b, int ply, int depth, int error)
{
    sf_corr_init_mode();
    if (g_corr_mode <= 1) {
        int bonus = clamp(error * depth / 8, -256, 256);
        int *pawn = pawn_error(b), *sequence = sequence_error(ply);
        *pawn += bonus - ((*pawn * abs(bonus)) >> 10);
        if (sequence) *sequence += bonus - ((*sequence * abs(bonus)) >> 10);
        return;
    }
    int us = b->side;
    int bonus = clamp((error * (depth + 1)) / 8, -256, 256);
    sf_grav_update(&sf_corr.pawn[us][sf_hash_key(b, 0)], bonus);
    sf_grav_update(&sf_corr.minor[us][sf_hash_key(b, 1)], (bonus * 150) / 128);
    sf_grav_update(&sf_corr.nonpawn[us][0][sf_hash_key(b, 2)], (bonus * 186) / 128);
    sf_grav_update(&sf_corr.nonpawn[us][1][sf_hash_key(b, 3)], (bonus * 186) / 128);
    int last = path[ply - 1].destination;
    if (last) {
        int p2 = path[ply - 2].destination;
        int p4 = path[ply - 4].destination;
        if (p2) sf_grav_update(&sf_corr.cont[0][((p2 << 4) ^ last) & 16383], (bonus * 140) / 128);
        if (p4) sf_grav_update(&sf_corr.cont[1][((p4 << 4) ^ last) & 16383], (bonus * 140) / 128);
    }
}"""
    assert old_corr_fn in h_src
    h_src = h_src.replace(old_corr_fn, new_corr_fn, 1)

    (BUILD / "hh_corr_search.c").write_text(s_src, encoding="utf-8")
    (BUILD / "hh_corr_history.c").write_text(h_src, encoding="utf-8")

    cc = os.getenv("CC", "gcc")
    subprocess.run([
        cc, "-O3", "-march=native", "-std=gnu11", "-fwrapv",
        "-Wall", "-Wextra", "-Wno-unused-parameter", "-Wno-unused-function",
        "-I", str(SIMPLE), "-I", str(ENGINE),
        "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
        str(SIMPLE / "uci.c"), str(BUILD / "hh_corr_search.c"), str(BUILD / "hh_corr_history.c"),
        str(SIMPLE / "evaluation.c"),
        str(ENGINE / "board.c"), str(ENGINE / "movegen.c"), str(ENGINE / "tt.c"),
        "-o", str(EXE), "-lm",
    ], check=True)
    print("Built", EXE, flush=True)

    # Verify bit-exact parity when HH_CORR=0
    simple_exe = SIMPLE / "build/simple.exe"
    if simple_exe.exists():
        cmds = "ucinewgame\nposition startpos\ngo nodes 8192\nquit\n"
        o1 = subprocess.check_output([str(EXE)], input=cmds, text=True, env=dict(os.environ, HH_CORR="0"))
        o2 = subprocess.check_output([str(simple_exe)], input=cmds, text=True)
        assert o1 == o2, "HH_CORR=0 parity mismatch!"
        print("HH_CORR=0 bit-exact parity OK vs simple.exe", flush=True)


def start(mode):
    p = subprocess.Popen([str(EXE)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True, bufsize=1,
                         env=dict(os.environ, HH_CORR=str(mode)))
    p.stdin.write("isready\n"); p.stdin.flush()
    while p.stdout.readline().strip() != "readyok": pass
    return p


def play_game(engs, bud, fen):
    b = chess.Board(fen); first = b.turn; moves = []
    for p in engs:
        p.stdin.write("ucinewgame\nisready\n"); p.stdin.flush()
        while p.stdout.readline().strip() != "readyok": pass
    while True:
        o = b.outcome(claim_draw=True)
        if o: return (0.5 if o.winner is None else float(o.winner == first))
        if len(moves) >= 400: return 0.5
        p = engs[0 if b.turn == first else 1]
        p.stdin.write(f"position fen {fen}" + (" moves " + " ".join(moves) if moves else "") + f"\ngo nodes {bud}\n")
        p.stdin.flush()
        best = None
        while True:
            l = p.stdout.readline()
            if l.startswith("bestmove "): best = l.split()[1]; break
        b.push(chess.Move.from_uci(best)); moves.append(best)


def elo(p):
    p = min(max(p, 1e-4), 1 - 1e-4)
    return 400 * math.log10(p / (1 - p))


def run_arm(mode, tag, bud=32768, first=100, pairs=100, workers=2):
    fens = OPENINGS[first:first + pairs]
    t0 = time.monotonic()
    def worker(batch):
        ea, eb = start(mode), start(0)
        out = []
        try:
            for idx, fen in batch:
                s1 = play_game((ea, eb), bud, fen)
                s2 = play_game((eb, ea), bud, fen)
                out.append((idx, s1, 1.0 - s2))
        finally:
            for e in (ea, eb):
                try: e.stdin.write("quit\n"); e.stdin.flush(); e.wait(timeout=3)
                except Exception: e.kill()
        return out
    batches = [[(first + i, fens[i]) for i in range(w, len(fens), workers)] for w in range(workers)]
    with ThreadPoolExecutor(workers) as pool:
        res = [r for b in pool.map(worker, batches) for r in b]
    ps = [(r[1] + r[2]) / 2 for r in res]
    gs = [g for r in res for g in (r[1], r[2])]
    m = statistics.mean(ps); se = statistics.stdev(ps) / math.sqrt(len(ps))
    lo, hi = m - 1.96 * se, m + 1.96 * se
    wdl = [gs.count(1.0), gs.count(0.5), gs.count(0.0)]
    dt = round(time.monotonic() - t0, 1)
    rec = dict(tag=tag, mode=mode, budget=bud, first=first, pairs=pairs, wdl=wdl,
               score=round(m, 4), elo=round(elo(m), 1), lo=round(elo(lo), 1), hi=round(elo(hi), 1), seconds=dt)
    print(f"{tag:24s} (bud={bud:6d}) WDL={wdl} score={100*m:5.2f}% Elo={rec['elo']:+6.1f} [{rec['lo']:+6.1f},{rec['hi']:+6.1f}] ({dt}s)", flush=True)
    with (HERE / "corr_matches.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--build", action="store_true")
    p.add_argument("--run", action="store_true")
    p.add_argument("--modes", nargs="*", type=int, default=[1, 2, 3, 4])
    p.add_argument("--budget", type=int, default=32768)
    p.add_argument("--first", type=int, default=100)
    p.add_argument("--pairs", type=int, default=100)
    p.add_argument("-j", type=int, default=2)
    a = p.parse_args()
    if a.build or not EXE.exists():
        build()
    if a.run:
        names = {1: "HH-qcorr-2tbl", 2: "HH-5tbl-main", 3: "HH-5tbl-main+q", 4: "HH-5tbl-1.5x-main+q"}
        for m in a.modes:
            run_arm(m, names[m], a.budget, a.first, a.pairs, a.j)
