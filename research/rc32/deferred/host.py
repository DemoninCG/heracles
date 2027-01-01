"""Historical host representation checks. Separate from the decision study."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
from frozen import OUT, SRC, FLAGS, R, ROOT, archive, block, sha, snapshot, sub


def history(compact):
    h = (SRC / "pr_history.inc").read_text()
    if not compact:
        return sub(h, "    *cell = (int16_t)clamp(v, -lim, lim);",
                   "    *cell = (int16_t)clamp(v, -lim, lim); record_update(*cell);")
    h = block(h, "    int continuation[2]", "} memory;")
    h = block(h, "extern int g_ram_mode;", "static uint32_t ram_hash_key")
    h = block(h, "static uint32_t rc_xor_prev", "void clear_history", '#include "compact.h"\n')
    h = h.replace("    rc_init_xor();", "    clear_compact();").replace(
        "    memset(&ram_mem, 0, sizeof ram_mem);", "")
    h = block(h, "/* Main search learns", "int history(")
    h = block(h, "/* Keep 3.6's indexing", "static void reward(")
    h = block(h, "    if (g_ram_mode == 0) {\n        for", "        int cb =", "    {\n")
    h = block(h, "        if (g_ram_mode == 2", "    }\n}\n\nstatic int depth_bonus")
    h = block(h, "        if (g_ram_mode == 0)", "        if (score > 0)",
              "        score = quiet_score(b, m, ply, score);\n")
    for a, b in (("int quiet[", "int16_t quiet["), ("int capture[", "int16_t capture["),
                 ("int *capture_history", "int16_t *capture_history"), ("int *h =", "int16_t *h ="),
                 ("reward(int *cell", "reward(int16_t *cell")):
        h = sub(h, a, b)
    return sub(h, "    *cell = (int16_t)clamp(v, -lim, lim);",
               "    *cell = (int16_t)clamp(v, -lim, lim); record_update(*cell);")


def source(mode):
    compact = mode != "original"
    c = (SRC / "pol_ram.c").read_text()
    c = block(c, "extern int pol_any_load", "static uint32_t g_rc_mask0", """
#include <assert.h>
static const int g_pol_mode = 0;
static unsigned long long digest, writes;
static inline void record_update(int v) {
    digest = (digest ^ (uint16_t)v)*1099511628211ULL;
    ++writes;
}
""")
    c = block(c, "static void order_quiets_pol", "/* --- Search directly")
    c = sub(c, "order_quiets_pol(b, &list, n->ply, n->depth, n->check, only_pushes);",
            "order_quiets(b, &list, n->ply);")
    c = block(c, '    if (strstr(mode, "+NOATT"))', "    Board b; board_set_startpos",
              '    assert(strcmp(mode, "H+RC32+E") == 0);\n')
    c = block(c, '        else if (!strncmp(input, "evalpol ', "            load_line(&b, input);",
              "        else {\n")
    c = sub(c, '#include "pr_history.inc"', history(compact))
    ev = (SRC / "cr_eval.inc").read_text()
    if compact:
        ev = sub(ev, "#define EVAL_TT_SIZE 131072u", "#define EVAL_TT_SIZE 65536u")
        c = c.replace("if (!make_move(b, move, &undo))", "if (!rc_make(b, move, &undo))")
        c = c.replace("unmake_move(b, &undo);", "rc_unmake(b, &undo);")
        assert c.count("!rc_make(") == c.count("rc_unmake(") == 2
        c = sub(c, "    turn = (Turn){.limit = nodes};", "    root_keys(b);\n    turn = (Turn){.limit = nodes};")
        c = sub(c, "    result.nodes = turn.nodes;", "    assert(keys == key_stack);\n    result.nodes = turn.nodes;")
    c = sub(c, '#include "cr_eval.inc"', ev)
    c = sub(c, "        if (turn.stopped && d > 1) {", r"""
#ifdef TRACK
        fprintf(stderr,"%d %u %d %u %u %llu %llu\n", d,turn.nodes,score,turn.best,turn.raised,writes,digest);
#endif
        if (turn.stopped && d > 1) {""")
    return c


def build(mode):
    snapshot()
    code = OUT / (mode + ".c")
    code.write_text(source(mode))
    exe = OUT / (mode + ".exe")
    flags = ["-DTRACK"]
    if mode == "check":
        flags += ["-DCHECK_KEYS", "-DTEST_INTERVAL", "-Dmain=player_main"]
        code.write_text(code.read_text() + '\n#undef main\n#include "check.h"\n')
    subprocess.run(["gcc", "-std=gnu11", *FLAGS, *flags, "-I", HERE, "-I", SRC/"simple",
                    "-I", SRC/"engine", code, *(SRC/"engine"/(p+".c") for p in ("board","movegen","nnue")),
                    "-static", "-Wl,--stack,33554432", "-o", exe], check=True)
    return exe


def replay(mode, size, first, n):
    exe = build(mode)
    cap, cmd, exp = archive(size, first, n)
    out = OUT / f"{mode}-{size}-{first}-{n}"
    result = subprocess.run([exe, str(cap), "H+RC32+E"], text=True, capture_output=True,
                            input="\n".join([*cmd,"quit",""]), check=True)
    actual = result.stdout.splitlines()
    assert actual[0] == "ready" and len(actual)==len(exp)+1
    for i, t in enumerate(exp):
        if t is not None and json.loads(actual[i+1])!=t:
            raise RuntimeError(f"{mode} {size}k: {i=} {cmd[i]} {actual[i+1]} vs {t}")
    out.with_suffix(".txt").write_text(result.stderr)
    print(mode,size,first,n, len(exp)-2*n, "exact turns",sum(t[3] for t in exp if t),"counts",
          sha(exe)[:16],flush=True)
    return result.stderr


def main():
    a = argparse.ArgumentParser()
    a.add_argument("mode", choices=("check", "replay"))
    a.add_argument("--first",type=int,default=0)
    a.add_argument("--n",type=int,default=4)
    opt=a.parse_args()
    if opt.mode=="check":
        subprocess.run([build("check")], check=True)
    elif opt.mode=="replay":
        for size in (65,164):
            traces = [replay(t,size,opt.first,opt.n) for t in ("original","compact")]
            assert traces[0] == traces[1]
            print("Matched iteration and update digests:",len(traces[0].splitlines()),traces[0].splitlines()[-1],flush=True)


if __name__ == "__main__":
    main()
