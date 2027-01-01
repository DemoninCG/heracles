"""Build unified stacking players (play_stack_hybrid.exe, play_stack_big.exe, play_stack_pairlut.exe)
supporting optional +C (replicated HH-5tbl-main+q 5-table RAM corrhist) AND optional <base.plut>
fast qsearch base evaluator underneath MAING/MAIN!
"""
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ENGINE = ROOT / "heracles/engine"
SIMPLE = ROOT / "research/simple"
ENV = ROOT / "research/envelope"
OUT = HERE / "build"


def make_stack_incs():
    s = (SIMPLE / "search.c").read_text(encoding="utf8")
    h = (SIMPLE / "history.c").read_text(encoding="utf8")

    def rep(src, old, new):
        if src.count(old) != 1:
            raise ValueError(f"Hook not unique: {old!r}")
        return src.replace(old, new)

    # Search hooks: padding for path[ply-4], choose_move rename, inherit_eval, +C qsearch & residual update
    s = rep(s, "static Ply stack[MAX_PLY + 2];\nPly *const path = stack + 2;",
            "static Ply stack[MAX_PLY + 4];\nPly *const path = stack + 4;\nextern int g_corr_mode;")
    s = rep(s, "Result choose_move(", "static Result body_choose(")
    s = rep(s, "raw = eval_position(b);",
            "int plain = eval_position(b);\n            raw = inherit_eval(b, ply, depth, plain, alpha, beta);")
    s = rep(s, "if (cached != NO_EVAL) return cached;",
            "if (cached != NO_EVAL) { int vq = inherit_eval(b, ply, 0, cached, alpha, beta); return (g_corr_mode >= 3) ? corrected(b, ply, vq) : vq; }")
    s = rep(s, "    return eval_position(b);\n}",
            "    int vq = inherit_eval(b, ply, 0, eval_position(b), 0, 0);\n    return (g_corr_mode >= 3) ? corrected(b, ply, vq) : vq;\n}")
    s = rep(s, "    path[ply].move = move;\n", "    path[ply].move = move;\n    pass_on(ply);\n")
    s = rep(s, "            make_null_move(b, &undo);",
            "            pass_on(ply);\n            make_null_move(b, &undo);")
    s = rep(s, "    int score = -quiescence(b, -beta, -alpha, ply+1,",
            "    if (g_corr_mode >= 3) { path[ply].move = move; path[ply].destination = b->sq[MV_TO88(move)] * 64 + MV_TO64(move); }\n"
            "    pass_on(ply);\n    int score = -quiescence(b, -beta, -alpha, ply+1,")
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
    s = rep(s, old_le, new_le)

    # History hooks: exact replicated 5-table RAM corrhist from research/audit/corr_probe.py
    corr_block = r"""
extern int g_corr_mode;

static struct {
    int16_t pawn[2][16384];
    int16_t minor[2][16384];
    int16_t nonpawn[2][2][16384];
    int16_t cont[2][16384];
} sf_corr;

static uint32_t sf_hash_key(const Board *b, int kind) {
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
    h = rep(h, "void clear_history(void)\n{\n    memset(&memory, 0, sizeof memory);\n}",
            corr_block + "\nvoid clear_history(void)\n{\n    memset(&memory, 0, sizeof memory);\n    memset(&sf_corr, 0, sizeof sf_corr);\n}")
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
    int cv = 15 * pcv + 11 * micv + 13 * (wnp + bnp) + 9 * ccv;
    return clamp(raw + (cv >> 8), 1 - SCORE_MATE_IN_MAX, SCORE_MATE_IN_MAX - 1);
}

void learn_error(const Board *b, int ply, int depth, int error)
{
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
    h = rep(h, old_corr_fn, new_corr_fn)
    (OUT / "stack_search.inc").write_text(s, encoding="utf8")
    (OUT / "stack_history.inc").write_text(h, encoding="utf8")


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    make_stack_incs()
    objs = [str(OUT / f"pb_{name}.o") for name in ("board", "movegen", "nnue")]

    subprocess.run([
        os.getenv("CC", "gcc"), "-std=gnu11", "-O3", "-march=native", "-fwrapv",
        "-ffast-math", "-I", str(OUT), "-I", str(SIMPLE), "-I", str(ENGINE),
        "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
        "-c", str(HERE / "play_stack.c"), "-o", str(OUT / "ps_main.o"),
    ], check=True)
    # Compile fast AVX2 pairlut_eval.cpp for both standalone and base_plut roles
    subprocess.run([
        os.getenv("CXX", "g++"), "-std=c++20", "-O3", "-march=native", "-ffast-math", "-funroll-loops", "-fwrapv",
        "-I", str(HERE), "-I", str(ENV),
        "-c", str(HERE / "pairlut_eval.cpp"), "-o", str(OUT / "pb_pairlut.o"),
    ], check=True)
    subprocess.run([
        os.getenv("CXX", "g++"), "-std=c++20", "-O3", "-march=native", "-ffast-math", "-funroll-loops", "-fwrapv",
        "-I", str(HERE), "-I", str(ENV), "-DPLUT_AS_BASE",
        "-c", str(HERE / "pairlut_eval.cpp"), "-o", str(OUT / "ps_base_plut.o"),
    ], check=True)

    # Link stack_hybrid (main = .hgnn, optional base = .plut) and stack_big (main = .bignet, optional base = .plut)
    # and stack_pairlut (main = .plut, optional base = .plut)
    targets = [
        ("play_stack_hybrid.exe", str(OUT / "pb_hybrid.o")),
        ("play_stack_big.exe", str(OUT / "pb_eval.o")),
        ("play_stack_pairlut.exe", str(OUT / "pb_pairlut.o")),
    ]
    for exe_name, eval_obj in targets:
        if not Path(eval_obj).exists():
            print(f"Skipping {exe_name} (missing {eval_obj})")
            continue
        subprocess.run([
            os.getenv("CXX", "g++"), "-static", "-Wl,--stack,33554432",
            str(OUT / "ps_main.o"), eval_obj, str(OUT / "ps_base_plut.o"), *objs,
            "-o", str(OUT / exe_name),
        ], check=True)
        print(f"Built {OUT / exe_name}")


if __name__ == "__main__":
    build()
