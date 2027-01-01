"""Observe the archived reference's original search, without any timing inputs."""
import json
import subprocess
from frozen import FLAGS, HERE, OUT, SRC, archive, block, sha, snapshot, sub


def base_source():
    c = (SRC / "pol_ram.c").read_text()
    # Remove the unrelated optional neural-policy DLL and protocol.
    c = block(c, "extern int pol_any_load", "static uint32_t g_rc_mask0",
              "#include <assert.h>\nstatic const int g_pol_mode = 0;\n")
    c = block(c, "static void order_quiets_pol", "/* --- Search directly")
    c = sub(c, "order_quiets_pol(b, &list, n->ply, n->depth, n->check, only_pushes);",
            "order_quiets(b, &list, n->ply);")
    c = block(c, '    if (strstr(mode, "+NOATT"))', "    Board b; board_set_startpos",
              '    assert(strcmp(mode, "H+RC32+E") == 0);\n')
    c = block(c, '        else if (!strncmp(input, "evalpol ', "            load_line(&b, input);",
              "        else {\n")
    return c


def source(mode):
    c = base_source()
    h = (SRC / "pr_history.inc").read_text()
    prefix = ""
    if mode=="whole":
        from judge import grade
        masks=grade(0,4,fit=True)
        assert masks==[31,59,58,63,0,0,0,0]
        prefix='static const int actions[8]={'+",".join(map(str,masks))+'};\n'
    h=sub(h,"void learn_error(const Board *b, int ply, int depth, int error)",
          prefix+'#include "observe.h"\nvoid learn_error(const Board *b, int ply, int depth, int error)')
    h=sub(h,"    ram_grav(&ram_mem.corr_pawn",
          "    observe_write(b,ply,depth,error,bonus);\n    ram_grav(&ram_mem.corr_pawn")
    c = sub(c, '#include "pr_history.inc"', h)
    c = sub(c, '#include "cr_eval.inc"', (SRC / "cr_eval.inc").read_text())
    c = sub(c,"    Board b; board_set_startpos", "    route_begin(argv[3]);\n    Board b; board_set_startpos")
    c = sub(c, "    return g_ram_mode ? corrected(b, ply, vq) : vq;",
            "    route_read(b,ply,vq,alpha,beta,0,0,0); return corrected(b,ply,vq);")
    c = sub(c, "        if (depth <= 6 && abs(beta)", """
        if (raw != SCORE_NONE && depth <= 6 && abs(beta) < SCORE_MATE_IN_MAX &&
            !(entry && proves_bound(entry, stored, eval-1, eval+1)))
            route_read(b,ply,raw,alpha,beta,depth,entry ? TT_FLAG(entry) : 0,stored);
        if (depth <= 6 && abs(beta)""")
    c = sub(c, "            learn_error(b, ply, n.depth, n.best - ref);",
            "            { route_flag = flag; learn_error(b, ply, n.depth, n.best - ref); }")
    c = sub(c, 'if (!strncmp(input, "quit", 4)) break;',
            'if (!strncmp(input, "quit", 4)) { route_report(); break; }')
    return sub(c, 'if (!strncmp(input, "new", 3)) { forget();',
               'if (!strncmp(input, "new", 3)) { route_reset(); forget();')


def build(mode):
    snapshot()
    code = OUT / (mode + ".c")
    code.write_text(source(mode))
    exe = OUT / (mode + ".exe")
    checks=["-DTEST_INTERVAL"] if mode=="route" else []
    subprocess.run(["gcc", "-std=gnu11", *FLAGS, "-D"+mode.upper(), *checks, "-I", HERE, "-I", SRC/"simple",
                    "-I", SRC/"engine", code, *(SRC/"engine"/(p+".c") for p in ("board","movegen","nnue")),
                    "-static", "-Wl,--stack,33554432", "-o", exe], check=True)
    return exe


def replay(mode, size, first, n):
    assert (mode,size,first,n) in (("route",65,0,4),("whole",65,4,28))
    exe = build(mode)
    cap, cmd, exp = archive(size, first, n)
    assert cap==64000
    out = OUT / f"{mode}-{size}-{first}-{n}"
    temp=out.with_suffix(".pending")
    result = subprocess.run([exe, str(cap), "H+RC32+E", temp], text=True, capture_output=True,
                            input="\n".join([*cmd,"quit",""]))
    if result.returncode:
        raise RuntimeError((result.returncode,result.stderr))
    actual = result.stdout.splitlines()
    assert actual[0] == "ready" and len(actual)==len(exp)+1
    for i, t in enumerate(exp):
        if t is not None and json.loads(actual[i+1])!=t:
            raise RuntimeError(f"{mode} {i=} {cmd[i]} {actual[i+1]} vs {t}")
    if mode=="route":
        assert sha(temp).startswith("0dfec1cc745305a7"),"pilot trace differs"
    temp.replace(out.with_suffix(".tsv"))
    out.with_suffix(".txt").write_text(result.stderr)
    print(mode,first,n,len(exp)-2*n,"exact turns",sum(t[3] for t in exp if t),"counts",flush=True)
    print(result.stderr,flush=True)


if __name__=="__main__":
    replay("route",65,0,4)
