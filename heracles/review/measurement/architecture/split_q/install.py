"""Retarget only the Q evaluator in an isolated restore of the 3.4 sources."""
import hashlib
from pathlib import Path
import re
import tempfile

import engine34 as player
from player import edit

HERE = Path(__file__).resolve().parent


def section(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


def once(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


def entry(engine, hot):
    """Make all Q callers, including Q2's early hit, use the same width key."""
    path = engine/"search.c"
    q = section(path.read_text(), "Score q_entry(Board *b,", "/* Staged MovePicker helper")
    assert q.count("return eval_position(b);") == 2
    edit(path, q, q.replace("eval_position(b)", "q_eval_position(b)"))
    path = engine/"quiet.h"
    text = path.read_text().replace("eval_position(b)", "q_eval_position(b)")
    text = once(text, "b->hash & EVAL_TT_MASK", "(b->hash ^ 32768u) & EVAL_TT_MASK")
    path.write_text(once(text, "e->key16 == (b->hash_hi | 1u)",
                        "e->key16 && e->key16 == (b->hash_hi & ~1u)"))
    path = engine/"eval.c"
    score = section(path.read_text(), "#ifdef __m68k__\nScore eval_position_eg_c", "Score eval_position_lazy")
    q = score.replace("eval_position", "q_eval_position").replace("nnue_eval_board", "q_nnue_eval_board")
    q = once(q, "b->hash_hi | 1u", "b->hash_hi & ~1u")
    q = once(q, "b->hash & EVAL_TT_MASK", "(b->hash ^ 32768u) & EVAL_TT_MASK")
    q = once(q, "if (ee->key16 == k16)", "if (k16 && ee->key16 == k16)")
    q = once(q, "ee->key16 = k16;", "if (!k16) return sc;\n        ee->key16 = k16;")
    edit(path, score, score+"Score q_eval_position(const Board *b);\n"+q)

    # Port the same key and empty-tag rule to the warm 68000 entry.
    body = section(hot, "\t.globl\teval_position\n", "\t.globl\tn1_sync\n")
    body = body.replace("eval_position", "q_eval_position").replace(".ev_", ".qev_").replace(".Lj_", ".Lqj_")
    body = once(body, "\tlsl.l\t#2, %d0", "\teori.w #0x8000,%d0\n\tlsl.l\t#2, %d0")
    body = once(body, "\tor.w\t#1, %d1\t\t\t| k16 = hash_hi | 1",
                "\tandi.w #0xfffe,%d1\n\tbeq.s .qev_miss")
    body = once(body, ".qev_store:\n", ".qev_store:\n\ttst.w %d3\n\tbeq.s .qev_nostore\n")
    body = once(body, "\text.l\t%d0\n\tmovem.l", ".qev_nostore:\n\text.l\t%d0\n\tmovem.l")
    return body


def reader(hot):
    """Use the existing QA128 pair program four times per trip, eight trips."""
    code = section(hot, "\t| Zero-cycle QA=128", "#else\n\tmovem.l")
    code = once(code, "moveq #13,%d1", "moveq #7,%d1")
    code = once(code, "\texg %a0,%a2", "\tlea 12288(%a1),%a1\n\texg %a0,%a2")
    label = "q_nnue_eval_m68k"
    return (f"\t.globl {label}\n\t.type {label}, @function\n{label}:\n"
            + code.replace(".L", ".Lqr_") + f"\t.size {label}, .-{label}\n")


def joined(hot, split):
    """Preserve N1 in both arms. Only 'read' pays for the unused last 24 pairs."""
    code = section(hot, "\t.globl\tn1_sync\n", "\t.size n1_sync,.-n1_sync")
    code = code.replace("n1_sync", "q_n1_sync").replace(".Lj", ".Lqj")
    code = once(code, "moveq #(NNUE_H2/8-1),%d6", "moveq #3,%d6")
    if split:
        code = once(code, "clr.w ACC_DW_OFF(%a4)", "move.w #0x0404,ACC_DW_OFF(%a4)")
        finish = "\tlea 96(%a0),%a0\n\tlea 96(%a4),%a4\n"
    else:
        # Use the same unrolled MOVEM rows as the full-width quiet delta.
        # D4/D5 carry the LUT constants; D7 holds side to move.
        store = "\tmovem.l %d0-%d7,0(%a3)\n"
        rows = section(hot, "\tmovem.l (%a0)+,%d0-%d7\n\tsub.l (%a1)+,%d0", store)+store
        assert rows.count("(%a0)+") == 1
        rows = rows.replace("(%a1)+", "(%a2)+").replace("add.l (%a2)+", "add.l (%a6)+")
        finish = "\tmovem.l %d4-%d5/%d7,-(%sp)\n"
        finish += "".join(rows.replace("0(%a3)", f"{i}(%a4)") for i in (0, 32, 64))
        finish += "\tmovem.l (%sp)+,%d4-%d5/%d7\n\tlea 96(%a4),%a4\n"
    code = once(code, "\tdbra %d6,.Lqj_batch\n", "\tdbra %d6,.Lqj_batch\n"+finish+
                "\tlea 12288(%a1),%a1\n")
    return code+"\t.size q_n1_sync,.-q_n1_sync\n"


def fast_updates(hot):
    """Shorten both views of both paths; preserve the H112 stride between views."""
    body = section(hot, "\t.globl\tnnue_apply_both_m68k\n", "\t.size\tnnue_apply_both_m68k,")
    body = body.replace("nnue_apply_both_m68k", "q_nnue_apply_both_m68k")
    body = body.replace(".edge_direct", ".qedge_direct").replace(".direct_capture", ".qdirect_capture")
    body = once(body, "clr.w ACC_DW_OFF(%a3)", "move.w #0x0404,ACC_DW_OFF(%a3)")
    stores = []

    def truncate(m):
        offset = int(m[1])
        stores.append(offset)
        if offset % 224 < 128:
            return m[0]
        return "\tlea 96(%a0),%a0\n" if offset == 192 else ""

    body = re.sub(r"\tmovem\.l \(%a0\)\+,%d0-%d7\n(?:\t(?:add|sub)\.l [^\n]+\n)+"
                  r"\tmovem\.l %d0-%d7,(\d+)\(%a3\)\n", truncate, body)
    assert stores == list(range(0, 448, 32))*2 and body.count("(%a0)+") == 16
    return body+"\t.size q_nnue_apply_both_m68k,.-q_nnue_apply_both_m68k\n"


def shorter_refresh(hot):
    # Share the end of the 7-chunk kernel. A3 is offset only for addressing;
    # all 4 or 3 stores land within the requested bank.
    setup = section(hot, "\t.globl\tnnue_refresh_m68k\n", "\t.macro\tNR_CHUNK")
    short = setup.replace("nnue_refresh_m68k", "refresh_part")
    short += """\tcmp.w #32,62(%sp)
\tbne.s .Lpart_slow
\tlea -96(%a3),%a3
\tbra.w .Lpart_four
.Lpart_slow:
\tlea -128(%a3),%a3
\tbra.w .Lpart_three
\t.size refresh_part,.-refresh_part
"""
    hot = once(hot, setup, short+setup)
    return once(hot, "\tNR_CHUNK\t96\n\tNR_CHUNK\t128",
                ".Lpart_four:\n\tNR_CHUNK\t96\n.Lpart_three:\n\tNR_CHUNK\t128")


def shorter_steps(hot):
    """Use the existing 8-long updates for a single view on mixed paths."""
    original = section(hot, "\t.globl\tnnue_upd_quiet_m68k\n", "\t.size\tnnue_upd_cap_m68k,")
    original += hot[hot.index("\t.size\tnnue_upd_cap_m68k,"):].splitlines(True)[0]
    body = """\t.globl step_part
\t.type step_part, @function
step_part:
\tmovem.l %d2-%d7/%a2-%a4,-(%sp)
\tmove.l 40(%sp),%a3
\tmove.l 44(%sp),%a0
\tmove.l 48(%sp),%a1
\tmove.l 52(%sp),%a2
\tmove.l 56(%sp),%a4
\tcmpa.l #0,%a4
\tbne.w .Lpart_cap
"""
    for kind in ("quiet", "cap"):
        row = section(original[original.index(f"nnue_upd_{kind}_m68k:\n"):],
                      "\tmovem.l\t(%a0)+, %d0-%d7", "\tmovem.l\t%d0-%d7, (%a3)")
        assert row.count("(%a0)+") == 1
        if kind == "cap":
            body += ".Lpart_cap:\n"
        body += f"""\tcmp.w #32,62(%sp)
\tbeq.s .Lpart_{kind}_four
\tlea -32(%a3),%a3
\tbra.s .Lpart_{kind}_three
.Lpart_{kind}_four:
"""
        for off in range(0, 128, 32):
            if off == 32:
                body += f".Lpart_{kind}_three:\n"
            body += row+f"\tmovem.l %d0-%d7,{off}(%a3)\n"
        body += "\tmovem.l (%sp)+,%d2-%d7/%a2-%a4\n\trts\n"
    return once(hot, original, body+"\t.size step_part,.-step_part\n")


def banks(engine):
    path = engine/"nnue.h"
    text = path.read_text()
    arrays = section(text, "typedef struct NnueAcc {", "    uint8_t w_xor;")
    edit(path, arrays, """typedef struct {
    int32_t Acc_Fast[32];
    int32_t Acc_Slow[24];
} SplitView;

typedef struct NnueAcc {
    union { int32_t w[NNUE_H2]; SplitView white; };
    union { int32_t b[NNUE_H2]; SplitView black; };
""")
    path = engine/"nnue.c"
    text = path.read_text()
    original = section(text, "static inline void apply_step_w(", "#if defined(__GNUC__)\n#define NNUE_NOINLINE")
    edit(path, original, (HERE/"sync.h").read_text()+"\n")
    slow = section(text, "    if (cur->dirty_w) {", "    return cur;\n}\n\nstatic inline const NnueAcc *nnue_sync")
    edit(path, slow, "    sync_parts(b, cur, 1);\n")


def readout(engine, split, tagged):
    path = engine/"nnue.c"
    if tagged:
        edit(path, "Score nnue_eval_board(const Board *b)\n",
             "#define q_nnue_eval_board nnue_eval_board\nScore nnue_eval_board(const Board *b)\n")
        return
    # Reuse the deployed QA128 C sums and output shift, changing only loop ends.
    raw = path.read_text()
    code = section(raw, "Score nnue_eval_board(const Board *b)\n", "#ifdef __m68k__\n#pragma GCC push_options")
    head = section(code, "    const NnueAcc *acc = nnue_sync(b);", "#endif")
    if split:
        head = head.replace("nnue_sync(b)", "q_sync(b)")
        head = head.replace("acc->w", "acc->white.Acc_Fast").replace("acc->b", "acc->black.Acc_Fast")
    qa = section(code, "#elif NNUE_QA128\n", "#else")[len("#elif NNUE_QA128\n"):]
    assert qa.count("j < NNUE_H2;") == 2
    qa = qa.replace("j < NNUE_H2;", "j < 32;")
    q = """static Score q_nnue_eval_board(const Board *b)
{
"""+head+"""    int bkt = NNUE_PHASE_BKT[b->phase < 0 ? 0 : b->phase > 24 ? 24 : b->phase];
    int32_t sum;
#ifdef __m68k__
    extern int32_t q_nnue_eval_m68k(const int32_t *, const int32_t *, const int16_t *, int32_t);
    sum = q_nnue_eval_m68k(acc_us, acc_th, g_nnue_lut_bkt[bkt], NNUE_B1[bkt]);
#else
"""+qa+"#endif\n"+code[code.index("    {\n        int16_t mat_stm = "):]
    edit(path, code, code+q)


def install(src, arm):
    engine, path = src/"engine", src/"mac/m68k_hot.S"
    split, tagged = arm in ("split", "witness"), arm == "tagged"
    hot = path.read_text()
    q = entry(engine, hot)
    if not tagged:
        q = q.replace("nnue_eval_m68k", "q_nnue_eval_m68k").replace("n1_sync", "q_n1_sync")
        q += reader(hot) + joined(hot, split)
    if split:
        banks(engine)
        q = q.replace("nnue_sync_slow", "q_sync").replace("nnue_apply_both_m68k", "q_nnue_apply_both_m68k")
        # A predecessor may have a valid prefix with a deferred tail.
        q = once(q, "\ttst.w\t-14(%a3)", "\tmove.w -14(%a3),%d0\n\tandi.w #0x0303,%d0")
        q += fast_updates(hot)
        hot = shorter_steps(shorter_refresh(hot))
    readout(engine, split, tagged)
    path.write_text(once(hot, "\t.globl\tn1_sync\n", q+"\n\t.globl\tn1_sync\n"))


def reference(folder, suites, bench):
    """For live weights require all traces to match ordinary full maintenance."""
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as d:
        root = Path(d)
        src = player.extract(root)
        install(src, "read")
        exe = bench.probe(root, player.FLAGS)
        assert player.digest(exe) != player.digest(folder/"probe")
        for name, n, lines, _ in bench.guest.check.suites():
            rows = bench.trace(exe, n, lines)
            assert hashlib.sha256("\n".join(rows).encode()).hexdigest() == suites[name]["trace"]
    print("Live H112 tail: full-update host and split traces matched", flush=True)
