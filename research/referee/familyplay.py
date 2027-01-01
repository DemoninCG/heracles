"""A player that prices families of moves and never evaluates a quiet child.

    python -B research/referee/familyplay.py --fit
    python -B research/referee/familyplay.py fam-own FAM:own --n 256
    python -B research/referee/familyplay.py fam-60 FAM:T60 --n 128

When a node is about to try its quiet moves, one judgment sets the level of the
whole family and a small move table (inherit.py's delta16) sets the differences.
A move's price then orders it, decides its futility, and becomes the child's
static score: the child is not evaluated. Captures, promotions, checks and
losing moves keep 3.6's evaluation.

  FAM:own   the level comes from 3.6's evaluation of the parent. No teacher.
  FAM:T60   the level is Stockfish's (six children) plus 60 cp of fixed noise per node
  FAM:J     the level comes from a small network (level.py --small), given by --judge
  FAM:O...  as above, but children are still evaluated; prices only order and prune

`+RC` adds RAM1C. The fifth field counts families priced, the sixth network
evaluations by 3.6 (including the parents'). Exploratory: added after plan.md.
"""

import argparse
import gzip
import json
import subprocess
import sys
import time

import make
import match
from make import BIG, ENGINE, HERE, OUT as BUILD, ROOT, SIMPLE, patch

OUT = BUILD / "family"
EXE = OUT / "family2.exe"
JUDGE = "none"
TABLE = BUILD / "delta16.pol68k"

PRICE = r"""
static int g_family;            /* 0 off, 1 own level, 2 teacher's level */
static double g_noise;
static bool g_keep_child;       /* still evaluate children */
static unsigned g_net;
static int g_price[MAX_PLY + 8][256];
static bool g_priced[MAX_PLY + 8][256];
static int g_pred_store[MAX_PLY + 9];
#define g_pred (g_pred_store + 1)       /* by the mover's ply, from its side */

static double gauss(const Board *b) {
    uint64_t k = mix64(b->hash ^ ((uint64_t)b->hash_hi << 32) ^ 0x51ed270b);
    double u = ((k >> 32) + 0.5) / 4294967296.0, v = ((uint32_t)k + 0.5) / 4294967296.0;
    return sqrt(-2*log(u)) * cos(6.283185307179586*v);
}

static void table_scores(Board *b, MoveList *list, int out[]);

/* level.py's network: own inputs, move-flag counts, two hidden layers, eight output buckets and a skip */
static struct { int flags, one, two, size; float gain, offset, scale, *w, *b, *w1, *b1, *w2, *b2, *w3, *b3, *ws, *bs; } net;
static void judge_open(const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f || fread(&net.flags, 4, 3, f) != 3 || fread(&net.gain, 4, 3, f) != 3) abort();
    net.size = 224 + 78*net.flags;
    struct { float **p; int n; } part[] = {{&net.w, 769*112}, {&net.b, 112}, {&net.w1, net.one*net.size}, {&net.b1, net.one},
        {&net.w2, net.two*net.one}, {&net.b2, net.two}, {&net.w3, 8*net.two}, {&net.b3, 8}, {&net.ws, 8*net.size}, {&net.bs, 8}};
    for (int i = 0; i < 10; ++i) {
        *part[i].p = malloc(4*part[i].n);
        if (fread(*part[i].p, 4, part[i].n, f) != (size_t)part[i].n) abort();
    }
    fclose(f);
}
extern void node_flags(const uint8_t *, const uint8_t *, int, int, int, int,
                       const uint8_t *, const uint8_t *, const uint8_t *, int, uint16_t *);
static double judge_level(const Board *b, const MoveList *list, const bool legal[]) {
    static const int worth[6] = {100, 320, 330, 500, 900, 0};
    static const int bucket[25] = {0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7};
    uint8_t sq[32], pc[32], pt[256], fr[256], to[256];
    int nf = 0, wk = 0, bk = 0, material = 0, n = 0;
    for (int side = 0; side < 2; ++side) {
        for (int i = 0; i < b->npcount[side]; ++i, ++nf) {
            uint8_t s = b->nplist[side][i];
            sq[nf] = ((s & 0x70) >> 1) | (s & 7);
            pc[nf] = side*6 + (b->sq[s] & 7) - 1;
            if (pc[nf] == 5) wk = sq[nf];
            if (pc[nf] == 11) bk = sq[nf];
        }
        for (int i = 0; i < b->pwcount[side]; ++i, ++nf) {
            uint8_t s = b->pwlist[side][i];
            sq[nf] = ((s & 0x70) >> 1) | (s & 7);
            pc[nf] = side*6;
        }
    }
    int stm = b->side, own = stm ? bk : wk, foe = stm ? wk : bk;
    int fu = (stm ? 56 : 0) ^ ((own & 7) >= 4 ? 7 : 0), ft = (stm ? 0 : 56) ^ ((foe & 7) >= 4 ? 7 : 0);
    float x[302];
    memcpy(x, net.b, 448); memcpy(x+112, net.b, 448); memset(x+224, 0, 312);
    for (int i = 0; i < nf; ++i) {
        int type = pc[i]%6, side = pc[i]/6 ^ stm;
        const float *u = net.w + 112*((side*6+type)*64 + (sq[i]^fu)), *t = net.w + 112*(((side^1)*6+type)*64 + (sq[i]^ft));
        for (int k = 0; k < 112; ++k) { x[k] += u[k]; x[112+k] += t[k]; }
        material += side ? -worth[type] : worth[type];
    }
    for (int k = 0; k < 224; ++k) x[k] = x[k] < 0 ? 0 : x[k] > 1 ? 1 : x[k];
    if (net.flags) {
        uint16_t fl[256];
        for (int i = 0; i < list->count; ++i) {
            HMove m = list->move[i];
            int f = MV_FLAGS(m);
            if (!legal[i] || f == MF_CASTLE_K || f == MF_CASTLE_Q || MV_IS_PROMO(m)) continue;
            pt[n] = (b->sq[MV_FROM88(m)] & 7) - 1; fr[n] = MV_FROM64(m); to[n++] = MV_TO64(m);
        }
        if (n > 48) n = 48;
        node_flags(sq, pc, nf, stm, wk, bk, pt, fr, to, n, fl);
        for (int i = 0; i < n; ++i) for (int j = 0; j < 13; ++j) if (fl[i] >> j & 1) x[224+13*pt[i]+j] += 0.25f;
    }
    float h1[128], h2[64];
    int bkt = bucket[clamp(b->phase, 0, 24)];
    for (int i = 0; i < net.one; ++i) {
        float v = net.b1[i];
        for (int k = 0; k < net.size; ++k) v += net.w1[i*net.size+k]*x[k];
        h1[i] = v > 0 ? v : 0;
    }
    for (int i = 0; i < net.two; ++i) {
        float v = net.b2[i];
        for (int k = 0; k < net.one; ++k) v += net.w2[i*net.one+k]*h1[k];
        h2[i] = v > 0 ? v : 0;
    }
    float v = net.b3[bkt] + net.bs[bkt] + net.scale*material/100;
    for (int k = 0; k < net.two; ++k) v += net.w3[bkt*net.two+k]*h2[k];
    for (int k = 0; k < net.size; ++k) v += net.ws[bkt*net.size+k]*x[k];
    return net.offset + net.gain*v;
}

static void price_family(Board *b, MoveList *list, int ply) {
    ++g_pol_calls;
    int n, hist[256], delta[256], order[256], value[256];
    bool plain[256], legal[256];
    order_quiets(b, list, ply);
    n = list->count;
    table_scores(b, list, delta);
    double sum = 0, level = 0;
    int count = 0, asked = 0;
    for (int i = 0; i < n; ++i) {
        HMove m = list->move[i];
        int flags = MV_FLAGS(m);
        hist[i] = list->score[i];
        value[i] = 0;
        plain[i] = false;
        bool safe = see_ge(b, m, 0);
        legal[i] = false;
        Undo undo;
        if (!make_move(b, m, &undo)) { order[i] = -3; continue; }
        legal[i] = true;
        bool check = in_check(b, b->side);
        order[i] = check ? (safe ? 1 : -1) : safe ? 0 : -1;
        plain[i] = !order[i] && !MV_IS_PROMO(m) && flags != MF_CASTLE_K && flags != MF_CASTLE_Q;
        if (plain[i] && g_family == 2 && asked < 6) { level += -judge(b)-delta[i]; ++asked; }
        unmake_move(b, &undo);
        if (plain[i]) { sum += delta[i]; ++count; }
    }
    if (!count) return;
    if (g_family == 2) level = level/asked + g_noise*gauss(b);
    else if (g_family == 3) level = judge_level(b, list, legal) - sum/count;
    else {
        int seen = cached_eval(b);
        if (seen == NO_EVAL) seen = eval_position(b);
        level = FIT_A + FIT_B*seen - sum/count;
    }
    int best = -30000;
    for (int i = 0; i < n; ++i) if (plain[i]) { value[i] = (int)lrint(level+delta[i]); if (value[i] > best) best = value[i]; }
    for (int i = 0; i < n; ++i) if (!plain[i])
        value[i] = order[i] == 1 ? best+50 : order[i] == 0 ? best-20 : (int)lrint(level)-900;
    int key[256];
    for (int i = 0; i < n; ++i) key[i] = hist[i] >= 10000 ? 1000000 : hist[i] + 40*(value[i]-best);
    for (int i = 1; i < n; ++i) {
        HMove mv = list->move[i];
        int k = key[i], h = hist[i], v = value[i], j = i-1;
        bool p = plain[i];
        for (; j >= 0 && key[j] < k; --j) {
            list->move[j+1] = list->move[j]; key[j+1] = key[j]; hist[j+1] = hist[j];
            value[j+1] = value[j]; plain[j+1] = plain[j];
        }
        list->move[j+1] = mv; key[j+1] = k; hist[j+1] = h; value[j+1] = v; plain[j+1] = p;
    }
    for (int i = 0; i < n; ++i) {
        list->score[i] = hist[i];
        g_price[ply][i] = value[i];
        g_priced[ply][i] = plain[i];
    }
    g_cur_has_pol[ply] = true;
}
"""


def fit():
    """The level of a family from 3.6's score of its parent, on inherit.py's held-out nodes."""
    import numpy as np
    from inherit import FULL
    from pilot import PLAIN
    x = np.concatenate([np.fromfile(p, FULL) for p in sorted(BUILD.glob("full*.bin"))])
    ok = (x["kind"] == PLAIN) & (np.abs(x["value"]) < 2000)
    use = (ok.sum(1) >= 2) & (np.abs(x["parent_own"]) < 1000)
    x, ok = x[use], ok[use]
    own = (x["own"].astype(float)*ok).sum(1)/ok.sum(1)       # 3.6's own idea of the level, so scales stay 3.6's
    teacher = (x["value"].astype(float)*ok).sum(1)/ok.sum(1)
    for name, y in (("3.6's children", own), ("Stockfish's children", teacher)):
        b, a = np.polyfit(x["parent_own"].astype(float), y, 1)
        print(f"{name}: level = {a:.1f} + {b:.3f} * parent, left over {np.std(y-a-b*x['parent_own']):.0f} cp")


def build(a, b):
    OUT.mkdir(exist_ok=True)
    search = patch((BIG / "build/pol68k_search.inc").read_text(encoding="utf8"), [
        ("    if (futile(n->eval, child, n->alpha)) {\n        int bound = child ? n->eval : n->alpha;\n"
         "        if (bound > n->best) n->best = bound;\n",
         "    bool own = g_family && g_cur_has_pol[n->ply] && g_cur_pol_rank[n->ply] >= 0;\n"
         "    int estimate = own ? g_price[n->ply][g_cur_pol_rank[n->ply]] : n->eval;\n"
         "    if (futile(estimate, child, n->alpha)) {\n        int bound = child ? estimate : n->alpha;\n"
         "        if (bound > n->best) n->best = bound;\n        if (own) return true;\n"),
        ("    path[ply].move = move;\n    path[ply].destination = b->sq[MV_TO88(move)] * 64 + MV_TO64(move);\n    bool check",
         "    path[ply].move = move;\n    path[ply].destination = b->sq[MV_TO88(move)] * 64 + MV_TO64(move);\n"
         "    {   int r = g_cur_pol_rank[ply];\n"
         "        g_pred[ply] = g_family && !g_keep_child && g_cur_has_pol[ply] && r >= 0 && g_priced[ply][r] ? g_price[ply][r] : NO_EVAL; }\n"
         "    bool check"),
        ("            path[ply].move = MV_NONE;\n            path[ply].destination = 0;\n",
         "            path[ply].move = MV_NONE;\n            path[ply].destination = 0;\n            g_pred[ply] = NO_EVAL;\n"),
        ("            raw = eval_position(b);",
         "            raw = ply && g_pred[ply-1] != NO_EVAL ? -g_pred[ply-1] : eval_position(b);"),
        ("    if (frontier && b->phase > 6 && ply &&",
         "    if (frontier && ply && g_pred[ply-1] != NO_EVAL)\n"
         "        return g_ram_mode >= 3 ? corrected(b, ply, -g_pred[ply-1]) : -g_pred[ply-1];\n"
         "    if (frontier && b->phase > 6 && ply &&"),
        ("    memset(stack, 0, sizeof stack);", "    memset(stack, 0, sizeof stack);\n    for (int i = 0; i < MAX_PLY+9; ++i) g_pred_store[i] = NO_EVAL;"),
    ])
    (OUT / "family_search.inc").write_text(search, encoding="utf8")
    (OUT / "eval_sized.inc").write_text(patch((BUILD / "eval_sized.inc").read_text(encoding="utf8"), [
        ("        Score sc = nnue_eval_board(b);", "        extern unsigned g_net_all;\n        ++g_net_all;\n        Score sc = nnue_eval_board(b);")]),
        encoding="utf8")
    price = PRICE.replace("FIT_A", f"({a})").replace("FIT_B", f"({b})")
    text = (BUILD / "player.c").read_text(encoding="utf8")
    body = text[text.index("static void order_quiets_pol68k("):text.index("static int policy_lmr_adjust(")]
    scores = body.replace("static void order_quiets_pol68k(Board *b, MoveList *list, int ply, int depth, bool check, bool only_pushes) {",
                          "static void table_scores(Board *b, MoveList *list, int out[]) {")
    i, j = scores.index("    g_cur_has_pol[ply] = false;"), scores.index("    /* Read Heracles 3.6's H112")
    scores = scores[:i]+scores[j:]
    scores = scores.replace("    order_quiets(b, list, ply);\n", "")
    i = scores.index("    /* Zero-reference logits")
    scores = scores[:i]+"    (void)hist_sc;\n    for (int i = 0; i < n; ++i) out[i] = pol_sc[i]/10;   /* 1,000 a pawn -> cp */\n}\n\n"
    text = patch(text, [
        ("static void order_quiets_pol68k(", "unsigned g_net_all;\n"+price+"\n"+scores+"static void order_quiets_pol68k("),
        ("    if (g_judge && !check && depth >= g_pol_depth && list->count > 1) {",
         "    if (g_family && !check && !only_pushes && list->count > 1) {\n        price_family(b, list, ply);\n        return;\n    }\n"
         "    if (!g_family && g_judge && !check && depth >= g_pol_depth && list->count > 1) {"),
        ('    if (strncmp(mbuf, "ORD:", 4) == 0) {',
         '    if (strncmp(mbuf, "FAM:", 4) == 0) {\n        char *s = mbuf+4;\n'
         "        if (*s == 'O') { g_keep_child = true; ++s; }\n"
         "        g_family = *s == 'T' ? 2 : *s == 'J' ? 3 : 1;\n        if (g_family == 3) judge_open(argv[5]);\n"
         "        if (g_family == 2) { g_noise = atof(s+1); g_judge = 'T'; open_teacher(argv[4]); }\n    }\n"
         '    else if (strncmp(mbuf, "ORD:", 4) == 0) {'),
        ('#include "pol68k_search.inc"', '#include "family_search.inc"'),
        ('        if (!strncmp(input, "new", 3)) {',
         '        if (input[0] == \'?\') {      /* the judge alone, for checking against level.py */\n'
         "            MoveList list;\n            bool legal[256];\n            Undo undo;\n            load_line(&b, input+1);\n"
         "            list.count = movegen_quiet(&b, list.move);\n"
         "            for (int i = 0; i < list.count; ++i) if ((legal[i] = make_move(&b, list.move[i], &undo))) unmake_move(&b, &undo);\n"
         '            printf("%.2f\\n", judge_level(&b, &list, legal));\n        } else if (!strncmp(input, "new", 3)) {'),
        ("            g_evals = 0;\n", "            g_evals = 0;\n            g_net_all = 0;\n"),
        ("g_pol_calls, g_evals);", "g_pol_calls, g_net_all);"),
    ])
    (OUT / "family.c").write_text(text, encoding="utf8")
    built = BIG / "build"
    subprocess.run(["gcc", "-std=gnu11", "-O3", "-march=native", "-fwrapv", "-ffast-math", "-I", OUT, "-I", BUILD, "-I", built,
                    "-I", SIMPLE, "-I", ENGINE, "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
                    "-c", OUT / "family.c", "-o", OUT / "family.o"], check=True)
    teacher = sorted((ROOT / "research/continuations/build").glob("sf_*.o"))
    subprocess.run(["g++", "-static", "-Wl,--stack,33554432", OUT / "family.o",
                    BUILD / "node_flags.o", *(built / f"{n}.o" for n in ("p68_eval", "pb_board", "pb_movegen", "pb_nnue")),
                    *teacher, "-o", EXE, "-lpthread"], check=True)


def engine(policy, cap):
    model = TABLE if policy.startswith("FAM") else "none"
    q = subprocess.Popen([EXE, model, str(cap), policy, match.TEACHER, JUDGE], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         text=True, bufsize=1, creationflags=0x4000)
    assert q.stdout.readline().strip() == "ready"
    return q


def main():
    global JUDGE, TABLE
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("name", nargs="?")
    p.add_argument("policy", nargs="?")
    p.add_argument("--cap", type=int, default=16384)
    p.add_argument("--other", type=int)
    p.add_argument("--first", type=int, default=0)
    p.add_argument("--n", type=int, default=256)
    p.add_argument("-j", type=int, default=7)
    p.add_argument("--judge", default="none")
    p.add_argument("--table", default=str(TABLE))
    p.add_argument("--fit", action="store_true")
    p.add_argument("--build", nargs=2, type=float, metavar=("A", "B"))
    a = p.parse_args()
    JUDGE, TABLE = a.judge, a.table
    if a.fit:
        return fit()
    if a.build:
        return build(*a.build)
    out = match.DATA / f"{a.name}.jsonl.gz"
    if out.exists():
        p.error("already played")
    match.engine = engine
    begin = time.monotonic()
    rows = match.run(a.policy, a.cap, a.other or a.cap, match.read(HERE / "starts.jsonl.gz")[a.first:a.first+a.n], a.j)
    header = dict(policy=a.policy, cap=a.cap, other=a.other or a.cap, judge=a.judge, table=a.table, seconds=round(time.monotonic()-begin))
    with gzip.open(out, "wt") as f:
        for r in [header, *rows]:
            f.write(json.dumps(r, separators=(",", ":"))+"\n")
    match.describe(out, match.clusters())
    import numpy as np
    base = np.array([t[2:6] for r in rows for k, g in enumerate(r["games"]) for t in g[2][1-k::2]], float).mean(0)
    print(f"  3.6 in these games: depth {base[0]:.2f}, {base[3]:.0f} evaluations of {base[1]:.0f}")


if __name__ == "__main__":
    main()
