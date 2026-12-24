"""First node where the 68000 core and the C reference part ways.
  trace.py NAME SUITE GROUP SEARCH [CAP]     e.g. trace.py core1 special-16384 0 0
Host: engine copy with a log line at each entry of ab_entry/q_entry, kept only for
nodes the core owns. Guest: watched entry points of the core on the instrumented interpreter.
"""
import shutil, struct, subprocess as sp, sys, os
from pathlib import Path
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed")
import build, lab, prof
HERE = Path(__file__).resolve().parent
KIND = {1: "ab", 2: "ab nonull", 3: "ab excl", 4: "ab chk", 5: "ab chk excl", 6: "q0", 7: "q1", 8: "q chk", 9: "ret", 10: "pv", 11: "pv chk"}
ENTRY = dict(zab=1, zab_q=1, zab_x=1, zab_null=2, zab_se=3, zab_chk=4, zab_chk_se=5, zq0=6, zq0_q=6, zq0_x=6, zq1=7, zqc=8, zpv=10, zpv_chk=11)
RETS = ("gate_ret", "gate_pv_ret", "pv_ret", "null_ret", "child_ret", "q_ret", "se_ret", "tq_ret_q", "tq_ret_red", "tq_ret_redchk", "tq_ret_full", "tq_ret_chk", "tx_ret", "tx_ret_q", "tx_ret_chk", "zq_ret", "zq_ret_chk", "qo_ret")
REC = struct.Struct("<BBhhI")
EXTRA = {n: 20 + i for i, n in enumerate(os.environ.get("WATCH", "").split())}

def host_probe():
    eng = HERE / "engine"
    shutil.rmtree(eng, ignore_errors=True)
    shutil.copytree(build.TREE / "heracles/engine", eng)
    s = (eng / "search.c").read_text()
    log = '''
#include <stdio.h>
static char tr_core[130];
static int tr_skip(int ply, Score a, Score z)
{
    if (ply < 1 || (tr_q && z != a + 1 && !tr_core[ply-1])) return 1;
    return z == a + 1 ? z < -28870 || z > 28871 : a < -28871 || z > 28871;
}
static void tr_score(Score r, int ply, Score a, Score z)
{
    if (tr_skip(ply, a, z)) return;
    fseek(tr_f, -10, SEEK_CUR);
    struct __attribute__((packed)) { uint8_t k, p; int16_t d, a; uint32_t h; } r9 = { 9, ply, r, a, 0 };
    fwrite(&r9, sizeof r9, 1, tr_f);
}
static void tr_log(int kind, int ply, int depth, Score a, Score z, const Board *b)
{
    if (!tr_f) { tr_f = fopen(getenv("TRACE_OUT"), "wb"); }
    if (kind < 6 || kind > 9) tr_core[ply] = !tr_skip(ply, a, z);
    if (tr_skip(ply, a, z) || (kind >= 6 && kind <= 8 && z != a + 1)) return;
    struct __attribute__((packed)) { uint8_t k, p; int16_t d, a; uint32_t h; } r = { kind, ply, depth, a, b->hash };
    fwrite(&r, sizeof r, 1, tr_f);
    static long tr_n; const char *at = getenv("TRACE_AT");
    if (at && tr_n++ == atol(at)) {
        for (int r = 7; r >= 0; r--) { for (int f = 0; f < 8; f++) fputc(".PNBRQK..pnbrqk."[b->sq[16*r+f] & 15], stderr); fputc('\\n', stderr); }
        fprintf(stderr, "side %d ep %02x castle %x hm %d ply %d; path", b->side, b->ep_sq, b->castle, b->halfmove, ply);
        for (int i = 0; i <= ply; i++) fprintf(stderr, " %04x", PLY(i).move);
        fprintf(stderr, " killers %04x %04x\\n", PLY(ply).killer[0], PLY(ply).killer[1]);
    }
}
'''
    x = "/* Modes 1 and 2 are make_move_search's legal / gives-check results. */\n"
    assert s.count(x) == 1
    s = s.replace(x, log + x)
    x = """    if (!d && !check) return q_entry(b, a, z, ply, 0);
    return ab_entry(b, a, z, ply, d, check, allow);
"""
    assert s.count(x) == 1
    s = s.replace(x, """    Score r = !d && !check ? q_entry(b, a, z, ply, 0) : ab_entry(b, a, z, ply, d, check, allow);
    tr_q = !d && !check;
    tr_log(9, ply, 0, a, z, b); tr_score(r, ply, a, z);
    tr_q = 0;
    return r;
""")
    x = "#define q_gate q_entry\n"
    assert s.count(x) == 1
    s = s.replace(x, """static FILE *tr_f; static int tr_q;
static void tr_score(Score r, int ply, Score a, Score z);
static void tr_log(int kind, int ply, int depth, Score a, Score z, const Board *b);
static inline Score q_gate(Board *b, Score a, Score z, int ply, int mode)
{
    Score r = q_entry(b, a, z, ply, mode);
    if (z != a + 1) return r;
    tr_log(9, ply, 0, a, z, b); tr_score(r, ply, a, z);
    return r;
}
""")
    s = s.replace("#endif\n\n#include \"quiet.h\"", "#endif\n\n#include \"quiet.h\"")
    x = "    if (!mode) {\n        /* Preserve AB's first poll"
    assert s.count(x) == 1
    s = s.replace(x, "    tr_log(6 + mode, ply, 0, alpha, beta, b);\n" + x)
    x = "    if (charge_node()) return 0;\n\n    if (ply > 0) {\n"
    assert s.count(x) == 1
    s = s.replace(x, "    tr_log(beta - alpha > 1 ? 10 + !!in_chk : in_chk ? (excl ? 5 : 4) : excl ? 3 : allow_null ? 1 : 2, ply, depth, alpha, beta, b);\n" + x)
    (eng / "search.c").write_text("#include <stdlib.h>\n" + s)
    p = HERE / "probe_1mb.c"
    p.write_text((lab.LAB / "trials/probe.c").read_text().replace("tt_init(2097152)", "tt_init(1048576)", 1))
    sp.run(["gcc", "-O2", "-std=c99", "-w", "-DRELEASE_PROBE", *build.FLAGS, "-I", str(eng), str(p), "-o", str(HERE / "probe")], check=True)

def main():
    name = sys.argv[1]
    if "/" in sys.argv[2]:      # trace.py NAME FEN CAP
        g, num, cap = (None, 0, 0, [sys.argv[2]]), 0, int(sys.argv[3])
    else:
        suite, grp, num = sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
        g, = [x for x in lab.groups([suite]) if x[1] == grp]
        cap = int(sys.argv[5]) if len(sys.argv) > 5 else g[2]
    # keep the lines up to and including the wanted search
    lines, k = [], -1
    for l in g[3]:
        k += l[0] not in "+!"
        lines.append(l)
        if k == num:
            break
    host_probe()
    d = lab.OUT / "out" / name
    w = prof.Prof(str(d / "mac.dsk"))
    try:
        base = prof.code_base(w, d / "mac.elf")
        nm = {f[2]: int(f[0], 16) for f in (l.split() for l in sp.check_output(["nm", str(d / "mac.elf")], text=True).splitlines()) if len(f) == 3}
        for s, i in ENTRY.items():
            w._cmd(f"PF WATCH {nm[s] + base:x} {i}")
        for s, i in EXTRA.items():
            w._cmd(f"PF WATCH {nm[s] + base:x} {i}")
        for s in RETS:
            w._cmd(f"PF WATCH {nm[s] + base:x} 9")
        gf = HERE / "guest.bin"
        n = -1
        for l in lines:
            if l[0] == "+":
                w.play_move(l[1:]); continue
            if l[0] != "?":
                w.reset_snapshot(); w.new_game()
                if l[0] == "!": continue
                w.set_fen(l)
            n += 1
            if n == num: w._cmd(f"PF TRACE {gf}")
            try: r = w.search(0, 0, max_nodes=cap)
            except RuntimeError as e: print("guest:", str(e)[-60:]); r = dict(move=0, score=0, depth=0, nodes=0); break
        w._cmd("PF TRACE OFF")
    finally:
        w.close()
    env = dict(os.environ, TRACE_OUT=str(HERE / "host.bin"))
    out = sp.run([str(HERE / "probe"), str(cap)], input="\n".join(lines) + "\n", stdout=sp.PIPE, text=True, env=env).stdout.splitlines()
    print("guest", [r[k] for k in ("move", "score", "depth", "nodes")], "host", out[-1].split()[-4:])
    G, at, X = [], [], []
    back = {i: n for n, i in EXTRA.items()}
    b = gf.read_bytes()
    for o in range(0, len(b), 356):
        r = b[o:o + 356]
        reg = struct.unpack(">16I", r[4:68])
        if r[0] >= 20:
            X.append((len(G), back[r[0]], reg, struct.unpack(">h", r[132 + 12:132 + 14])[0], r[132:292], reg[14], r[132+176:132+180], r[68:132]))
            continue
        if r[0] == 9:
            sc = struct.unpack(">h", struct.pack(">I", reg[0])[2:])[0]
            G.append((9, struct.unpack(">h", r[132 + 12:132 + 14])[0], sc, 0, 0))
            continue
        G.append((r[0], struct.unpack(">h", r[132 + 12:132 + 14])[0], struct.unpack(">h", struct.pack(">I", reg[6])[2:])[0] if r[0] < 6 or r[0] > 9 else 0,
                  struct.unpack(">h", struct.pack(">I", reg[7])[2:])[0], struct.unpack(">I", r[132 + 112:132 + 116])[0]))
    H = [REC.unpack_from(x) for x in [ (HERE / "host.bin").read_bytes()[o:o + REC.size] for o in range(0, (HERE / "host.bin").stat().st_size, REC.size)]]
    total = len(H)
    if num: # the host log covers every search: align on the tail that belongs to the last one
        last = max(i for i, l in enumerate(lines) if l[0] not in "+!")
        sp.run([str(HERE / "probe"), str(cap)], input="\n".join(lines[:last]) + "\n", stdout=sp.PIPE, text=True, env=dict(env, TRACE_OUT=str(HERE / "prev.bin")))
        H = H[(HERE / "prev.bin").stat().st_size // REC.size:]
    H = [h if h[0] != 9 else (9, h[1], h[2], 0, 0) for h in H]
    idx = list(range(len(H)))
    total_h = len(H)
    if os.environ.get("NORET"):     # node entries only: open-window quiescence returns are not in the host's log
        G = [g for g in G if g[0] != 9]; idx = [k for k, h in enumerate(H) if h[0] != 9]; H = [H[k] for k in idx]
    m = min(len(G), len(H))
    for i in range(m):
        if G[i] != H[i]:
            break
    else:
        i = m
    print(f"{len(G)} guest and {len(H)} host entries, first difference at {i}")
    fmt = lambda e: f"{'returns':12s} ply {e[1]:2d} score {e[2]:6d}                     " if e[0] == 9 else f"{KIND[e[0]]:12s} ply {e[1]:2d} depth {e[2]:2d} alpha {e[3]:6d} hash {e[4]:08x}"
    for j in range(max(0, i - max(8, int(os.environ.get("BACK", 1)))), min(m, i + int(os.environ.get("MORE", 3)))):
        for x in X:
            if x[0] == j and j >= i - int(os.environ.get("BACK", 1)):
                print(f"      .. {x[1]:8s} ply {x[3]} d0-d7", " ".join(f"{v & 0xffffffff:x}" for v in x[2][:8]), f"a6 {x[5]:x} nextK {x[6].hex()} rec", x[4].hex(" ", 4), "stack", x[7][:32].hex(" ", 2))
        print(j, "GUEST", fmt(G[j]), "| HOST", fmt(H[j]), "" if G[j] == H[j] else "  <<<")
    if i and i < m:
        h = G[i - 1][4]
        print("earlier visits of", f"{h:08x}:", [(j, KIND[G[j][0]], G[j][1:4]) for j in range(i - 1) if G[j][4] == h][-6:])
        for up in range(1, 3):  # the host's position at the parent, and its children so far
            ply = min(G[i][1], H[i][1]) - up
            j = max([x for x in range(i) if G[x][0] != 9 and G[x][1] == ply], default=None)
            if j is None: continue
            print(f"parent at {j}: {fmt(G[j])}; its children:", " ".join(f"{G[x][4]:08x}" for x in range(j, i) if G[x][0] != 9 and G[x][1] == ply + 1))
            r = sp.run([str(HERE / "probe"), str(cap)], input="\n".join(lines) + "\n", capture_output=True, text=True,
                       env=dict(env, TRACE_AT=str(idx[j] + total - total_h)))
            print(r.stderr)
    return G, H, i

if __name__ == "__main__":
    main()
