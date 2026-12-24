"""Standalone F3 ports on 3.3's C search, without the F2 switchboard state."""
import shutil

from lab import HERE, edit


def continuation(src):
    s = src/"engine/search.c"
    shutil.copy(HERE/"continuation.h", s.parent)
    with (src/"mac/m68k_hot.S").open("a") as f:
        f.write("\n"+(HERE/"continuation.S").read_text())
    edit(s, "AB_LINK SearchCtx g_ctx;", "AB_LINK SearchCtx g_ctx;\nstatic int16_t continuation[2][32768];")
    edit(s, "    memset(g_ctx.history,", "    memset(continuation, 0, sizeof continuation);\n    memset(g_ctx.history,")
    edit(s, "static inline int16_t score_tactical", '#include "continuation.h"\n\nstatic inline int16_t score_tactical')
    edit(s, "uint32_t part = score_quiets_part(moves + q_spec_end,",
         "uint32_t part = order_quiets(b, ply, moves + q_spec_end,")
    start = "                                update_history(&g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)], bonus);"
    end = "                            } else if (cap_vic >="
    text = s.read_text()
    edit(s, text[text.index(start):text.index(end, text.index(start))],
         "                                learn_quiets(b, ply, m, quiets_tried, n_quiets, bonus);\n")


def singular(src):
    s = src/"engine/search.c"
    # via_gate passes the original arguments to ab_entry. In an excluded
    # search the high word of the last argument holds the TT move. Its low
    # word is zero and whole-node pruning (including null) is disabled.
    edit(s, "    Undo u;\n#ifdef HERACLES_SB\n    HMove excl", """    Undo u;
    HMove excl = (uint32_t)allow_null >> 16;
    int16_t se_ext = 0;
#ifdef HERACLES_SB
    HMove excl""")
    edit(s, "        tt_move = tte->move;\n        if (ply > 0 && !pv_node && tte->depth >= depth)",
         "        tt_move = excl ? MV_NONE : tte->move;\n        if (!excl && ply > 0 && !pv_node && tte->depth >= depth)")
    edit(s, "    if (!pv_node && !in_chk) {\n#endif\n        if (depth <= 6",
         "    if (!pv_node && !in_chk && !excl) {\n#endif\n        if (depth <= 6")
    edit(s, "    if (depth >= 4 && tt_move == MV_NONE) {",
         "    if (depth >= 4 && tt_move == MV_NONE && !excl) {")
    # Reuse the original trigger, multi-cut and extension decisions.
    edit(s, "#ifdef HERACLES_SB\n    /* EXP_SE: singular", "    /* EXP_SE: singular")
    edit(s, "if (SW_IS(SW_SE) && excl == MV_NONE && ply > 0 && depth >= 6 && tt_move != MV_NONE && tte &&",
         "if (depth >= 6 && tt_move != MV_NONE && ply > 0 &&")
    edit(s, """            g_sb.excluded[ply] = tt_move;
            v = ab_entry(b, (Score)(sbeta - 1), sbeta, ply, (int16_t)((depth - 1) / 2), in_chk, 0);
            g_sb.excluded[ply] = MV_NONE;""",
         """            v = ab_entry(b, (Score)(sbeta - 1), sbeta, ply, (int16_t)((depth - 1) / 2),
                         in_chk, (int)((uint32_t)tt_move << 16));""")
    edit(s, "#endif\n\n    k0 = g_ctx.killers", "\n    k0 = g_ctx.killers")
    edit(s, "        if (m == MV_NONE) break;", "        if (m == MV_NONE) break;\n        if (m == excl) continue;")
    edit(s, "ply + 1, depth - 1, child_chk, 1));\n#endif",
         "ply + 1,\n                                               depth - 1 + (m == tt_move ? se_ext : 0), child_chk, 1));\n#endif")
    edit(s, "    if (legal == 0) {\n#ifdef HERACLES_SB",
         "    if (legal == 0) {\n        if (excl) return alpha;\n#ifdef HERACLES_SB")
    edit(s, "#else\n    {\n        uint8_t flag;\n        if (best_score <= orig_alpha)",
         "#else\n    if (!excl) {\n        uint8_t flag;\n        if (best_score <= orig_alpha)")


def install(src, keys):
    assert keys and set(keys) <= {"CONTH", "SE"}
    if "CONTH" in keys:
        continuation(src)
    if "SE" in keys:
        singular(src)
