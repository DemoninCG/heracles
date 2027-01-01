"""Build Timebox 4B Non-Neural Giant-RAM History Probe (probe_ramhist.exe)."""
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ENGINE = ROOT / "heracles/engine"
SIMPLE = ROOT / "research/simple"
OUT = HERE / "build"


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    s = (SIMPLE / "search.c").read_text(encoding="utf8")
    h = (SIMPLE / "history.c").read_text(encoding="utf8")

    def rep(src, old, new):
        if src.count(old) != 1:
            raise ValueError(f"Hook not unique: {old!r}")
        return src.replace(old, new)

    s = rep(s, "static Ply stack[MAX_PLY + 2];\nPly *const path = stack + 2;",
            "static Ply stack[MAX_PLY + 6];\nPly *const path = stack + 6;\nextern int g_ram_mode;")
    s = rep(s, "Result choose_move(", "static Result body_choose(")
    s = rep(s, "    return eval_position(b);\n}",
            "    int raw_q = eval_position(b);\n    return (g_ram_mode >= 3) ? corrected(b, ply, raw_q) : raw_q;\n}")
    old_tr = "    Undo undo;\n    if (!make_move(b, move, &undo)) return -SCORE_INF;\n    int score = -quiescence(b, -beta, -alpha, ply+1, in_check(b, b->side), false);"
    new_tr = (
        "    Undo undo;\n    if (!make_move(b, move, &undo)) return -SCORE_INF;\n"
        "    if (g_ram_mode >= 3) { path[ply].move = move; path[ply].destination = b->sq[MV_TO88(move)] * 64 + MV_TO64(move); }\n"
        "    int score = -quiescence(b, -beta, -alpha, ply+1, in_check(b, b->side), false);"
    )
    s = rep(s, old_tr, new_tr)
    old_le = (
        "    if (raw != SCORE_NONE && !MV_IS_TACTICAL(n.winner) && abs(n.best) < SCORE_MATE_IN_MAX &&\n"
        "        (flag == TT_EXACT || (flag == TT_LOWER ? n.best > raw : n.best < raw)))\n"
        "        learn_error(b, ply, n.depth, n.best - raw);"
    )
    new_le = (
        "    if (raw != SCORE_NONE && !MV_IS_TACTICAL(n.winner) && abs(n.best) < SCORE_MATE_IN_MAX) {\n"
        "        int ref = (g_ram_mode >= 3) ? eval : raw;\n"
        "        if (flag == TT_EXACT || (flag == TT_LOWER ? n.best > ref : n.best < ref))\n"
        "            learn_error(b, ply, n.depth, n.best - ref);\n"
        "    }"
    )
    s = rep(s, old_le, new_le)

    # Giant-RAM collision-free history tables in history.c
    extra_tables = r"""
extern int g_ram_mode;
static struct {
    int16_t cont[3][131072];      /* back = 1, 2, 4; 131K entries each -> 768 KiB (4x fewer collisions!) */
    int16_t pawn_hist[512][16][64]; /* pawn-key[512] x piece[16] x to[64] -> 1024 KiB */
    int16_t corr_pawn[2][16384];
    int16_t corr_minor[2][16384];
    int16_t corr_nonpawn[2][2][16384];
    int16_t corr_cont[2][16384];
} ram_mem;

static uint32_t ram_hash_key(const Board *b, int kind) {
    uint32_t h = 0;
    if (kind == 0) {
        for (int s = 0; s < 2; ++s)
            for (int i = 0; i < b->pwcount[s]; ++i)
                h ^= PCSQ_TBL[MAKE_PC(s, PT_PAWN)][b->pwlist[s][i]].zob;
    } else if (kind == 1) {
        for (int s = 0; s < 2; ++s)
            for (int i = 0; i < b->npcount[s]; ++i) {
                uint8_t sq = b->nplist[s][i], pc = b->sq[sq], pt = PC_TYPE(pc);
                if (pt == PT_KNIGHT || pt == PT_BISHOP || pt == PT_KING) h ^= PCSQ_TBL[pc][sq].zob;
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

static inline void ram_grav(int16_t *cell, int bonus, int lim, int div_shift) {
    int v = *cell;
    v += bonus - ((v * abs(bonus)) >> div_shift);
    *cell = (int16_t)clamp(v, -lim, lim);
}

static int16_t *ram_cont(const Board *b, int ply, HMove m, int slot) {
    static const int BACKS[3] = {1, 2, 4};
    int prev = path[ply - BACKS[slot]].destination;
    if (!prev) return NULL;
    uint32_t cur = (uint32_t)((b->sq[MV_FROM88(m)] << 6) | MV_TO64(m));
    uint32_t h = ((uint32_t)prev * 2654435761u) ^ (cur * 40503u);
    return &ram_mem.cont[slot][(h ^ (h >> 15)) & 131071u];
}

static int16_t *ram_pawnh(const Board *b, HMove m) {
    uint32_t pk = ram_hash_key(b, 0) & 511u;
    return &ram_mem.pawn_hist[pk][b->sq[MV_FROM88(m)] & 15][MV_TO64(m)];
}
"""
    h = rep(h, "void clear_history(void)\n{\n    memset(&memory, 0, sizeof memory);\n}",
            extra_tables + "\nvoid clear_history(void)\n{\n    memset(&memory, 0, sizeof memory);\n    memset(&ram_mem, 0, sizeof ram_mem);\n}")

    old_corr = """int corrected(const Board *b, int ply, int raw)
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
    new_corr = """int corrected(const Board *b, int ply, int raw)
{
    if (abs(raw) >= SCORE_MATE_IN_MAX) return raw;
    if (g_ram_mode < 3) {
        int *sequence = sequence_error(ply);
        int correction = *pawn_error(b) + (sequence ? *sequence : 0);
        return clamp(raw + ((correction * T_CORRG) >> 8),
                     1 - SCORE_MATE_IN_MAX, SCORE_MATE_IN_MAX - 1);
    }
    int us = b->side;
    int pcv = ram_mem.corr_pawn[us][ram_hash_key(b, 0)];
    int micv = ram_mem.corr_minor[us][ram_hash_key(b, 1)];
    int wnp = ram_mem.corr_nonpawn[us][0][ram_hash_key(b, 2)];
    int bnp = ram_mem.corr_nonpawn[us][1][ram_hash_key(b, 3)];
    int ccv = 0, last = path[ply - 1].destination;
    if (last) {
        int p2 = path[ply - 2].destination, p4 = path[ply - 4].destination;
        if (p2) ccv += ram_mem.corr_cont[0][((p2 << 4) ^ last) & 16383];
        if (p4) ccv += ram_mem.corr_cont[1][((p4 << 4) ^ last) & 16383];
    }
    int cv = 15 * pcv + 11 * micv + 13 * (wnp + bnp) + 9 * ccv;
    return clamp(raw + (cv >> 8), 1 - SCORE_MATE_IN_MAX, SCORE_MATE_IN_MAX - 1);
}

void learn_error(const Board *b, int ply, int depth, int error)
{
    if (g_ram_mode < 3) {
        int bonus = clamp(error * depth / 8, -256, 256);
        int *pawn = pawn_error(b), *sequence = sequence_error(ply);
        *pawn += bonus - ((*pawn * abs(bonus)) >> 10);
        if (sequence) *sequence += bonus - ((*sequence * abs(bonus)) >> 10);
        return;
    }
    int us = b->side;
    int bonus = clamp((error * (depth + 1)) / 8, -256, 256);
    ram_grav(&ram_mem.corr_pawn[us][ram_hash_key(b, 0)], bonus, 1024, 10);
    ram_grav(&ram_mem.corr_minor[us][ram_hash_key(b, 1)], (bonus * 150) / 128, 1024, 10);
    ram_grav(&ram_mem.corr_nonpawn[us][0][ram_hash_key(b, 2)], (bonus * 186) / 128, 1024, 10);
    ram_grav(&ram_mem.corr_nonpawn[us][1][ram_hash_key(b, 3)], (bonus * 186) / 128, 1024, 10);
    int last = path[ply - 1].destination;
    if (last) {
        int p2 = path[ply - 2].destination, p4 = path[ply - 4].destination;
        if (p2) ram_grav(&ram_mem.corr_cont[0][((p2 << 4) ^ last) & 16383], (bonus * 140) / 128, 1024, 10);
        if (p4) ram_grav(&ram_mem.corr_cont[1][((p4 << 4) ^ last) & 16383], (bonus * 140) / 128, 1024, 10);
    }
}"""
    h = rep(h, old_corr, new_corr)

    old_rq = """static void reward_quiet(const Board *b, int ply, HMove move, int bonus)
{
    reward(&memory.quiet[b->side][MV_FROM64(move)][MV_TO64(move)], bonus);
    for (int back = 1; back <= 2; ++back)
        reward(continuation(b, ply, move, back), bonus * T_CONTB / 4);
}"""
    new_rq = """static void reward_quiet(const Board *b, int ply, HMove move, int bonus)
{
    reward(&memory.quiet[b->side][MV_FROM64(move)][MV_TO64(move)], bonus);
    if (g_ram_mode == 0) {
        for (int back = 1; back <= 2; ++back)
            reward(continuation(b, ply, move, back), bonus * T_CONTB / 4);
    } else {
        int cb = bonus * T_CONTB / 4;
        for (int slot = 0; slot < 3; ++slot) {
            int16_t *c = ram_cont(b, ply, move, slot);
            if (c) ram_grav(c, slot == 2 ? (cb * 3) / 4 : cb, 8000, 13);
        }
        if (g_ram_mode == 2 || g_ram_mode == 3) {
            ram_grav(ram_pawnh(b, move), bonus, 8000, 13);
        }
    }
}"""
    h = rep(h, old_rq, new_rq)

    old_oq = """        int score = 2 * history(b->side, m);
        for (int back = 1; back <= 2; ++back) {
            int *h = continuation(b, ply, m, back);
            if (h) score += *h;
        }
        score >>= 2;"""
    new_oq = """        int score = 2 * history(b->side, m);
        if (g_ram_mode == 0) {
            for (int back = 1; back <= 2; ++back) {
                int *h = continuation(b, ply, m, back);
                if (h) score += *h;
            }
            score >>= 2;
        } else {
            for (int slot = 0; slot < 3; ++slot) {
                int16_t *c = ram_cont(b, ply, m, slot);
                if (c) score += (slot == 2 ? (*c * 3) >> 2 : *c);
            }
            if (g_ram_mode == 2 || g_ram_mode == 3) score += *ram_pawnh(b, m);
            score = (g_ram_mode == 2 || g_ram_mode == 3) ? (score / 6) : (score / 5);
        }"""
    h = rep(h, old_oq, new_oq)

    (OUT / "ramhist_search.inc").write_text(s, encoding="utf8")
    (OUT / "ramhist_history.inc").write_text(h, encoding="utf8")
    objs = [str(OUT / f"pb_{name}.o") for name in ("board", "movegen", "nnue")]
    subprocess.run([
        os.getenv("CC", "gcc"), "-std=gnu11", "-O3", "-march=native", "-fwrapv",
        "-ffast-math", "-I", str(OUT), "-I", str(SIMPLE), "-I", str(ENGINE),
        "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
        "-c", str(HERE / "probe_ramhist.c"), "-o", str(OUT / "pr_main.o"),
    ], check=True)
    subprocess.run([
        os.getenv("CXX", "g++"), "-static", "-Wl,--stack,33554432",
        str(OUT / "pr_main.o"), *objs,
        "-o", str(OUT / "probe_ramhist.exe"),
    ], check=True)
    print(f"Built {OUT / 'probe_ramhist.exe'}")


if __name__ == "__main__":
    build()
