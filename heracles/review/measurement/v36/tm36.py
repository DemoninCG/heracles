#!/usr/bin/env python3
"""S2: 3.6 time-management switches and their cyclic-clock factorial.

Switch bits (TM36):
  1 DECIDE  after an iteration with a non-mate |score| >= 500, halve the soft
            limit and skip the fail-low/score-drop, dominance, stability,
            contested and score-trend adjustments
  2 ASPFIX  dominance/contested tests use the nodes of the last aspiration
            attempt (the attempt that set root_best_nodes), not the iteration
  4 FHSTOP  a root fail-high at or past the predictive-stop point keeps the
            fail-high move and ends the search instead of re-searching
  8 PHASE   soft limit x 1.25 (capped at hard) when the root phase is >= 17

apply(src, mask) compiles a fixed mask (`#define TM36 mask`); mask None makes
TM36 a runtime global `g_tm36` for the host runner.

Runner: one process plays one reversed pair (both colours) between masks A
and B with separate TT, search, correction, continuation, evaluation cache and TT age per side.
Clock: CYCLE counts per 40 own moves, play starts at move 9 with eight moves
counted, budget = the 3.5 release harness's limits(rem, done) with a 1,000
count reserve; counts are ticks. Rules: mate, stalemate, insufficient
material, threefold repetition, fifty moves; tune/match.py's resign (both agree
|score| >= 1000 for 3 moves each) and draw (|score| <= 8 for 12 plies after
ply 80) adjudication; 400-ply cap; flag = loss.

  python -B tm36.py build NAME EDIT...         runner from x36 + EDITs + runtime TM
  python -B tm36.py run DESIGN.json OUT.jsonl  (under mguard, P12)
  python -B tm36.py analyze DESIGN.json OUT.jsonl RESULT.json
"""
import json
import multiprocessing as mp
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import time

LAB = Path("/home/corban/heracles/heracles")
HERE = Path(__file__).resolve().parent
BUILD = LAB / "build/v36"
BITS = {"DECIDE": 1, "ASPFIX": 2, "FHSTOP": 4, "PHASE": 8}
CYCLE = 3_600_000


def edit(path, old, new, count=1):
    s = path.read_text()
    assert s.count(old) == count, f"{path.name}: {s.count(old)} x {old[:120]!r}"
    path.write_text(s.replace(old, new))


def apply(src: Path, mask):
    sc = src / "engine/search.c"
    head = ("#ifndef TM36\nunsigned g_tm36 = 0;\n#define TM36 g_tm36\n#endif\n" if mask is None
            else f"#ifndef TM36\n#define TM36 {int(mask)}u\n#endif\n")
    edit(sc, '#include "quiet.h"\n', '#include "quiet.h"\n/* 3.6 time-management switches (review/measurement/v36/tm36.py). */\n' + head, 1)
    # PHASE: per-iteration soft limit for rich positions.
    edit(sc, """        uint32_t soft_lim = lim->soft_ticks;
        int failed_low = 0;""", """        uint32_t soft_lim = lim->soft_ticks;
        int failed_low = 0;
        if ((TM36 & 8u) && soft_lim && b->phase >= 17) {
            soft_lim += soft_lim >> 2;
            if (lim->hard_ticks && soft_lim > lim->hard_ticks) soft_lim = lim->hard_ticks;
        }""")
    # ASPFIX + FHSTOP: the aspiration loop.
    edit(sc, """        uint32_t iter_nodes_start = node_count();
""", """        uint32_t iter_nodes_start = node_count();
        uint32_t attempt_start = iter_nodes_start;
        int fh_stop = 0;
""")
    edit(sc, """            for (;;) {
                sc = via_gate(b, alpha, beta, 0, d, root_chk, 1);
                if (g_ctx.stopped) break;
""", """            for (;;) {
                attempt_start = node_count();
                sc = via_gate(b, alpha, beta, 0, d, root_chk, 1);
                if (g_ctx.stopped) break;
""")
    edit(sc, """                } else if (sc >= beta) {
                    beta = (Score)(beta + delta);""", """                } else if (sc >= beta) {
                    if ((TM36 & 4u) && d > 1 && soft_lim && lim->ticks_fn &&
                        lim->ticks_fn() - g_ctx.start_ticks >= ((soft_lim * 92u) >> 7)) {
                        fh_stop = 1;
                        break;
                    }
                    beta = (Score)(beta + delta);""")
    # DECIDE + ASPFIX: the dynamic soft limit.
    edit(sc, """            if (soft_lim > 0 && d >= 4) {
                uint32_t iter_nodes = node_count() - iter_nodes_start;
                if (failed_low || score_drop) {""", """            if (soft_lim > 0 && d >= 4 && (TM36 & 1u) &&
                (sc >= 500 || sc <= -500) && sc < SCORE_MATE_IN_MAX && sc > -SCORE_MATE_IN_MAX) {
                soft_lim >>= 1;
            } else if (soft_lim > 0 && d >= 4) {
                uint32_t iter_nodes = node_count() - ((TM36 & 2u) ? attempt_start : iter_nodes_start);
                if (failed_low || score_drop) {""")
    # FHSTOP: end the search after recording the fail-high move.
    edit(sc, """        if (g_ctx.stopped) break;
        if (sc > SCORE_MATE_IN_MAX || sc < -SCORE_MATE_IN_MAX) break;""", """        if (g_ctx.stopped) break;
        if (fh_stop) break;
        if (sc > SCORE_MATE_IN_MAX || sc < -SCORE_MATE_IN_MAX) break;""")


RUNNER_C = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "engine_unity.c"

#define CYCLE %(cycle)du
#define TTB (1024u * 1024u)
static uint32_t ticks(void) { return node_count(); }

typedef struct {
    TTBucket *tt;
    SearchCtx ctx;
    __typeof__(correction) corr;
    int16_t cont[2][32768];
    EvalEntry ec[EVAL_TT_SIZE];
    uint8_t age;
} Side;

/* Game rule, not the search rule: is_repetition_or_fifty() is true at the
 * first repeat. Count earlier occurrences and require two (threefold). */
static int game_drawn(const Board *b)
{
    int i, seen = 0, hm = (int)b->halfmove, lim = (int)b->ply - hm;
    if (hm >= 100) return 1;
    if (lim < 0) lim = 0;
    for (i = (int)b->ply - 4; i >= lim; i -= 2)
        if (i < MAX_GAME_HIST && b->hist_hash[i] == b->hash && b->hist_hash_hi[i] == b->hash_hi) seen++;
    return seen >= 2;
}

static int insufficient(const Board *b)
{
    int n;
    if (b->pwcount[WHITE] || b->pwcount[BLACK]) return 0;
    n = b->npcount[WHITE] + b->npcount[BLACK];
    if (n == 2) return 1;
    if (n == 3) {
        int c = b->npcount[WHITE] == 2 ? WHITE : BLACK;
        uint8_t pt = PC_TYPE(b->sq[b->nplist[c][1]]);
        return pt == PT_KNIGHT || pt == PT_BISHOP;
    }
    return 0;
}

static void save(Side *s) { memcpy(s->tt, g_tt, TTB); s->ctx = g_ctx; s->corr = correction; memcpy(s->cont, continuation, sizeof s->cont); memcpy(s->ec, g_eval_tt, sizeof s->ec); s->age = g_age; }
static void load(const Side *s) { memcpy(g_tt, s->tt, TTB); g_ctx = s->ctx; correction = s->corr; memcpy(continuation, s->cont, sizeof continuation); memcpy(g_eval_tt, s->ec, sizeof g_eval_tt); g_age = s->age; }

static void limits(uint32_t rem, int done, uint32_t *soft, uint32_t *hard)
{
    uint32_t res = rem >> 4; if (res > 1000u) res = 1000u;
    uint32_t usable = rem - res;
    uint32_t s = usable / (uint32_t)(40 - done %% 40 + 2);
    uint32_t h = s * 2u; if (h > 3u * usable / 5u) h = 3u * usable / 5u;
    uint32_t lo = h; if (lo < s) lo = s; if (lo < 100u) lo = 100u;
    uint32_t cap = rem > 1000u ? rem - 1000u : 1u;
    h = lo < cap ? lo : cap;
    if (s < 100u) s = 100u;
    if (s > h) s = h;
    *soft = s; *hard = h;
}

/* One game; returns White's score. masks[c] for colour c. */
static double play(const char *fen, const unsigned masks[2], int *plies_out, int *flag_out, const char **why)
{
    static Side st[2];
    static int init = 0;
    if (!init) { st[0].tt = malloc(TTB); st[1].tt = malloc(TTB); init = 1; }
    for (int c = 0; c < 2; c++) {
        memset(g_tt, 0, TTB);
        memset(&g_ctx, 0, sizeof g_ctx);
        memset(g_eval_tt, 0, sizeof g_eval_tt);
        g_age = 0;
        search_clear_state();
        save(&st[c]);
    }
    Board b;
    board_set_fen(&b, fen);
    uint32_t bank[2] = { CYCLE, CYCLE };
    int done[2] = { 8, 8 };
    int won[2] = { 0, 0 }, lost[2] = { 0, 0 }, drawn = 0;
    int ply;
    double res = 0.5;
    *flag_out = 0; *why = "cap";
    for (ply = 0; ply < 400; ply++) {
        int sd = (int)b.side;
        HMove leg[MAX_MOVES];
        if (movegen_legal(&b, leg) == 0) { res = in_check(&b, b.side) ? (sd == WHITE ? 0.0 : 1.0) : 0.5; *why = "mate/stalemate"; break; }
        if (game_drawn(&b) || insufficient(&b)) { res = 0.5; *why = "draw-rule"; break; }
        uint32_t soft, hard;
        limits(bank[sd], done[sd], &soft, &hard);
        load(&st[sd]);
        g_tm36 = masks[sd];
        SearchLimits lim; memset(&lim, 0, sizeof lim);
        lim.ticks_fn = ticks; lim.soft_ticks = soft; lim.hard_ticks = hard;
        SearchResult sr; memset(&sr, 0, sizeof sr);
        search_go(&b, &lim, &sr);
        save(&st[sd]);
#ifdef TM_DEBUG
        fprintf(stderr, "ply %%d side %%d done %%d bank %%u soft %%u hard %%u nodes %%u depth %%d score %%d stop %%d phase %%d\n",
                ply, sd, done[sd], bank[sd], soft, hard, sr.nodes, sr.depth, sr.score, sr.stopped, (int)b.phase);
        { char mbuf[8]; move_to_str(sr.best_move, mbuf); fprintf(stderr, "move %%s\n", mbuf); }
#endif
        if (sr.nodes >= bank[sd]) { *flag_out = sd + 1; res = sd == WHITE ? 0.0 : 1.0; *why = "flag"; break; }
        bank[sd] -= sr.nodes;
        if ((done[sd] + 1) %% 40 == 0) bank[sd] += CYCLE;
        done[sd]++;
        if (sr.best_move == MV_NONE) { res = sd == WHITE ? 0.0 : 1.0; *why = "nomove"; break; }
        int sc = sr.score;
        lost[sd] = sc <= -1000 ? lost[sd] + 1 : 0;
        won[sd] = sc >= 1000 ? won[sd] + 1 : 0;
        drawn = (sc <= 8 && sc >= -8) ? drawn + 1 : 0;
        Undo u;
        make_move(&b, sr.best_move, &u);
        if (lost[sd] >= 3 && won[!sd] >= 3) { res = sd == WHITE ? 0.0 : 1.0; *why = "resign"; ply++; break; }
        if (won[sd] >= 3 && lost[!sd] >= 3) { res = sd == WHITE ? 1.0 : 0.0; *why = "resign"; ply++; break; }
        if (ply + 1 >= 80 && drawn >= 12) { res = 0.5; *why = "adj-draw"; ply++; break; }
    }
    *plies_out = ply;
    return res;
}

int main(int argc, char **argv)
{
    if (argc != 4) return 2;
    unsigned a = (unsigned)strtoul(argv[1], NULL, 0), bm = (unsigned)strtoul(argv[2], NULL, 0);
    board_init_tables();
    nnue_init();
    if (!tt_init(TTB)) return 3;
    for (int g = 0; g < 2; g++) {
        unsigned masks[2];
        masks[WHITE] = g == 0 ? a : bm;
        masks[BLACK] = g == 0 ? bm : a;
        int plies, flag; const char *why;
        double w = play(argv[3], masks, &plies, &flag, &why);
        printf("%%d %%.1f %%d %%s %%d\n", g, g == 0 ? w : 1.0 - w, plies, why, flag);
    }
    return 0;
}
"""


def build(name, edits):
    sys.path.insert(0, str(HERE))
    import build36
    dest = BUILD / name
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        src = build36.make_source(Path(td), ["speed", "mulsi3", *edits])
        apply(src, None)
        eng = src / "engine"
        edit(eng / "tt.c", "static TTBucket *g_tt = NULL;", "TTBucket *g_tt = NULL;")
        rc = eng / "tm_runner.c"
        rc.write_text(RUNNER_C % dict(cycle=CYCLE))
        sp.run(["gcc", "-O3", "-std=c99", "-D_GNU_SOURCE", *build36.FLAGS, "-I", str(eng), str(rc),
                "-o", str(dest / "tm_runner")], check=True)
        if (dest / "heracles").exists():
            shutil.rmtree(dest / "heracles")
        shutil.copytree(src, dest / "heracles")
    print("built", dest / "tm_runner", build36.digest(dest / "tm_runner")[:12], flush=True)


def mask(design, x):
    return sum(BITS[f] for f, v in zip(design["factors"], x) if v > 0)


def pair_job(args):
    design, line, fen, x = args
    exe = str(BUILD / design["runner"] / "tm_runner")
    a, b = mask(design, x), mask(design, [-v for v in x])
    t0 = time.monotonic()
    out = sp.check_output([exe, str(a), str(b), fen], text=True).split("\n")
    secs = round(time.monotonic() - t0, 3)
    recs = []
    for s in out:
        if not s.strip():
            continue
        g, score, plies, why, flag = s.split()
        recs.append([line, x, int(g), float(score), int(plies), why, a, b, secs / 2, int(flag)])
    assert len(recs) == 2
    return recs


def run(design_path, dest):
    sys.path.insert(0, str(LAB / "review/measurement/method"))
    import factorial as F
    from common import book, digest, guarded
    design = json.loads(design_path.read_text())
    assert digest(BUILD / design["runner"] / "tm_runner") == design["runner_sha256"]
    guarded()
    monitor = os.getppid()
    done = set()
    if dest.exists():
        by = {}
        for r in (json.loads(s) for s in dest.read_text().splitlines() if s.strip()):
            by.setdefault(r[0], []).append(r)
        done = {k for k, v in by.items() if len(v) == 2}
        dest.write_text("".join(json.dumps(r) + "\n" for k in sorted(done) for r in by[k]))
    lo, hi = design["lines"]
    fens = dict(zip(range(lo, hi), book(lo, hi)))
    todo = [(design, line, fens[line], x) for line, x in sorted(F.rows(design).items()) if line not in done]
    if todo:
        with mp.Pool(2) as pool:
            a, b = pool.map(pair_job, [todo[0], todo[0]])
        assert [r[:8] for r in a] == [r[:8] for r in b], (a, b)
    print(f"{design['name']}: {len(todo)} pairs to play ({len(done)} done); determinism check passed", flush=True)
    tic, n = time.monotonic(), 0
    with mp.Pool(design["workers"]) as pool, dest.open("a", buffering=1) as out:
        for recs in pool.imap_unordered(pair_job, todo, chunksize=1):
            for r in recs:
                out.write(json.dumps(r) + "\n")
            n += 1
            if n % 250 == 0:
                print(f"{design['name']}: {n}/{len(todo)} pairs, {time.monotonic() - tic:.0f} s", flush=True)
            if os.getppid() != monitor:
                pool.terminate()
                raise SystemExit("guard monitor exited; stopping")
    print(f"{design['name']}: finished {n} pairs in {time.monotonic() - tic:.0f} s", flush=True)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "build":
        build(sys.argv[2], sys.argv[3:])
    elif cmd == "run":
        run(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
    elif cmd == "analyze":
        sys.path.insert(0, str(LAB / "review/measurement/method"))
        import factorial as F
        F.analyze(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else None)
