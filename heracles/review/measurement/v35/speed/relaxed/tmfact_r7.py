"""Combined run R7: time constants, evaluation scale, the pieces of bundle 2 and the eight networks, on a shared 40-move clock
(host counts as time). tmfact.py with nine more factors; the network of each side is chosen by mix, pow and dis (net8.py).

  tmfact.py build NAME TREE                      C runner from TREE/heracles with run-time constants -> bin/NAME/tm_runner
  tmfact.py design OUT.json NAME RUNNER SEED LO HI
  tmfact.py run DESIGN.json OUT.jsonl            (under mguard; resumes; workers from J)
  tmfact.py show DESIGN.json OUT.jsonl
Runner, clock, limits and adjudication are those of the 3.6 stage S2 (v36/tm36.py): 3.6 million counts for 40 moves, play from move 9.
Each opening is one reversed pair: setting x against its exact opposite, rows as in tnfact.py.
"""
import json, multiprocessing as mp, os, shutil, subprocess as sp, sys, time
from pathlib import Path
import numpy as np
A = Path(__file__).resolve().parent
sys.path[:0] = ["/home/corban/heracles/heracles/review/measurement/v36", "/home/corban/heracles/heracles/review/measurement/method", str(A)]
import factorial as F, tm36, tnfact
import importlib.util                        # the method folder has another module called build
_s = importlib.util.spec_from_file_location("speed_build", "/home/corban/heracles/heracles/review/measurement/v35/speed/build.py"); B = importlib.util.module_from_spec(_s); _s.loader.exec_module(B)
from common import book, digest, guarded
# name: (value now, low, high)
P = dict(tfl=(173, 148, 198), tdom=(82, 64, 100), tdoms=(96, 84, 108), tdomi=(2, 1, 3), tst=(96, 82, 110), tsti=(3, 2, 4), tct=(154, 136, 172), tcts=(51, 38, 64),
         tbase=(110, 100, 120), ttr1=(41, 24, 58), ttr2=(51, 32, 70), tlo=(104, 92, 116), thi=(192, 160, 224), tcut=(92, 80, 104), tfh=(0, 0, 1),
         # evaluation: gain of the network part /128 and side-to-move bonus in centipawns by phase group (buckets 0-2, 3-5, 6-7), then the fixed piece values
         gL=(128, 116, 140), gM=(128, 116, 140), gH=(128, 116, 140), oL=(0, -6, 6), oM=(0, -6, 6), oH=(0, -6, 6),
         mP=(94, 88, 100), mN=(338, 320, 356), mB=(353, 335, 371), mR=(518, 490, 546), mQ=(981, 931, 1031),
         corrg=(16, 12, 20),     # strength of the evaluation correction, 256ths of the cell sum
         # pieces of bundle 2, off or on
         pcm=(0, 0, 1), evq=(0, 0, 1), sing=(0, 0, 1), hist=(0, 0, 1), prun=(0, 0, 1), kchk=(0, 0, 1),
         # network w<4 mix + 2 pow + dis>; mix = 2 is the present one
         mix=(2, 0, 1), pow=(0, 0, 1), dis=(0, 0, 1))
K = list(P)

def edits(sc):
    t = sc.read_text()
    def r(a, b, n=1):
        nonlocal t
        assert t.count(a) == n, (t.count(a), a); t = t.replace(a, b)
    r('#include "quiet.h"\n', '#include "quiet.h"\nint g_tm[%d];\n' % len(K) + "".join(f"#define {k} g_tm[{i}]\n" for i, k in enumerate(K)))
    r("(soft_lim * 173u) >> 7", "(soft_lim * (uint32_t)tfl) >> 7"); r("(soft_lim * 82u) >> 7", "(soft_lim * (uint32_t)tdom) >> 7")
    r("(soft_lim * 96u) >> 7", "(soft_lim * (uint32_t)tst) >> 7"); r("(soft_lim * 154u) >> 7", "(soft_lim * (uint32_t)tct) >> 7")
    r("g_ctx.root_best_nodes * 4u >= iter_nodes * 3u && stable_iters >= 2", "(uint64_t)g_ctx.root_best_nodes * 128 >= (uint64_t)iter_nodes * tdoms && stable_iters >= tdomi")
    r("stable_iters >= 3", "stable_iters >= tsti")
    # the present test is 5 * best < 2 * iteration; 51 / 128 is the nearest share
    r("g_ctx.root_best_nodes * 5u < iter_nodes * 2u", "(tcts == 51 ? g_ctx.root_best_nodes * 5u < iter_nodes * 2u : (uint64_t)g_ctx.root_best_nodes * 128 < (uint64_t)iter_nodes * tcts)")
    r("int32_t f = 110 + ((((int32_t)tm_prev - sc) * 41) >> 5) + (((lastm - sc) * 51) >> 4);", "int32_t f = tbase + ((((int32_t)tm_prev - sc) * ttr1) >> 5) + (((lastm - sc) * ttr2) >> 4);")
    r("if (f < 104) f = 104;", "if (f < tlo) f = tlo;"); r("else if (f > 192) f = 192;", "else if (f > thi) f = thi;")
    r("(soft_lim * 92u) >> 7", "(soft_lim * (uint32_t)tcut) >> 7")
    r("        uint32_t iter_nodes_start = node_count();\n", "        uint32_t iter_nodes_start = node_count();\n        int fh_stop = 0;\n")
    r("                } else if (sc >= beta) {\n                    beta = (Score)(beta + delta);", "                } else if (sc >= beta) {\n                    if (tfh && d > 1 && soft_lim && lim->ticks_fn && lim->ticks_fn() - g_ctx.start_ticks >= ((soft_lim * (uint32_t)tcut) >> 7)) { fh_stop = 1; break; }\n                    beta = (Score)(beta + delta);")
    r("        if (g_ctx.stopped) break;\n        if (sc > SCORE_MATE_IN_MAX", "        if (g_ctx.stopped) break;\n        if (fh_stop) break;\n        if (sc > SCORE_MATE_IN_MAX")
    sc.write_text(t)

def evaluation(s):
    """nnue.c: scale the network part around today's bonus of 12 cp, then add the change of the bonus; board.c: piece values that can be changed"""
    c = s / "nnue.c"; t = c.read_text(); a = "        return (Score)((sum >> 4) + mat_stm);"; assert t.count(a) == 1
    t = t.replace(a, "        { int g_ = bkt < 3 ? 0 : bkt < 6 ? 1 : 2; sum = (int32_t)((((int64_t)sum - 192) * g_tm[%d + g_] + 64) >> 7) + 192 + 16 * g_tm[%d + g_]; }\n" % (K.index("gL"), K.index("oL")) + a)
    a = '#include "nnue.h"\n'; assert t.count(a) == 1; c.write_text(t.replace(a, a + "extern int g_tm[];\n"))
    c = s / "correction.h"; t = c.read_text(); a = "    Score v = raw + (Score)(((int32_t)c * T_CORRG) >> 8);"; assert t.count(a) == 1; c.write_text(t.replace(a, a.replace("T_CORRG", "g_tm[%d]" % K.index("corrg"))))
    c = s / "board.c"; t = c.read_text(); a = "const int16_t MAT_SKIP_PC[16] = {"; assert t.count(a) == 1; c.write_text(t.replace(a, a[6:]))

def pieces(s):
    G = lambda k: "g_tm[%d]" % K.index(k)
    def e(f, *rs):
        t = (s / f).read_text()
        for a, b in rs: assert t.count(a) == 1, (f, t.count(a), a); t = t.replace(a, b)
        (s / f).write_text(t)
    import re
    t = (s / "tune.h").read_text()
    for k, a, b, g in (("NMPX", 5, 7, "prun"), ("CONTB", 6, 7, "hist"), ("MALUS", 6, 5, "hist")): t, n = re.subn(r"(#define T_%s\s+)\d+" % k, r"\g<1>(%s ? %d : %d)" % (G(g), b, a), t); assert n == 1
    (s / "tune.h").write_text(t.replace("#define T_RFP ", "extern int g_tm[];\n#define T_RFP ", 1))
    H = lambda m, x: "{ " + ", ".join(str(min(m * d * d, x)) for d in range(16)) + " }"; R = lambda q, v: "{ " + ", ".join(str(v * d or q) for d in range(7)) + " }"
    t = (s / "search.c").read_text(); noclamp = "h_rate(int16_t size)" in t; t = re.sub(r"AB_LINK const int16_t HIST_BONUS\[16\]\s+= \{[^}]*\};", "", t)
    (s / "search.c").write_text(t)
    old = "history_cell(&HISTORY(b->side ^ 1u, PLY(ply - 1).move), pb, " + ("h_rate(pb));" if noclamp else "pb << 3, 1);")
    e("search.c",
      ("AB_LINK const int16_t RFP_MARGIN[7]     = BY_PLY(T_RFP);", "static const int16_t RFP_M_[2][7] = { %s, %s }, HIST_B_[2][16] = { %s, %s }, R1_M_[2][7] = { %s, %s };\n#define RFP_MARGIN RFP_M_[%s]\n#define HIST_BONUS HIST_B_[%s]\n#define R1_MARGIN R1_M_[%s]" % (R(0, 99), R(0, 105), H(24, 1318), H(27, 1459), R(31, 99), R(31, 105), G("prun"), G("hist"), G("prun"))),
      ("AB_LINK const int16_t R1_MARGIN[7]      = { T_QMARGIN, T_RFP, 2*T_RFP, 3*T_RFP, 4*T_RFP, 5*T_RFP, 6*T_RFP };", ""),
      ("    if (depth >= 6 && tt_move != MV_NONE && ply > 0 &&", "    if (depth >= 6 - %s && tt_move != MV_NONE && ply > 0 &&" % G("sing")),
      ("Score sbeta = (Score)(ts - 2 * depth);", "Score sbeta = (Score)(ts - (4 - %s) * depth / 2);" % G("sing")),
      ("if (m == k0 || m == cm) r1--;", "if (!%s && (m == k0 || m == cm)) r1--;" % G("kchk")), ("if (m == k0 || m == cm) R--;", "if (!%s && (m == k0 || m == cm)) R--;" % G("kchk")),
      ("if (child_chk) R--;", "if (!%s && child_chk) R--;" % G("kchk")),
      ("    sint n, i, legal = 0;\n    Undo u;", "    sint n, i, legal = 0, ev_quiet = 0;\n    Undo u;"),
      ("        if (!q_in_chk && m == tt_move) continue;\n\n", "        if (!q_in_chk && m == tt_move) continue;\n        if (%s && q_in_chk && ev_quiet >= 2 && !MV_IS_TACTICAL(m) && best > -SCORE_MATE_IN_MAX) continue;\n\n" % G("evq")),
      ("            if (!mk) continue;\n            legal++;\n#if defined(C3) && C3 != 3\n            corr_push(b, ply);\n#endif\n#ifdef HERACLES_SB\n            if (SW_IS(SW_CORR)) g_sb.pkey[ply + 1] = sb_ck;\n            /* EXP_QSMC", "            if (!mk) continue;\n            legal++;\n            if (!MV_IS_TACTICAL(m)) ev_quiet++;\n#if defined(C3) && C3 != 3\n            corr_push(b, ply);\n#endif\n#ifdef HERACLES_SB\n            if (SW_IS(SW_CORR)) g_sb.pkey[ply + 1] = sb_ck;\n            /* EXP_QSMC"),
      ("            corr_learn(b, ply, depth, best_score, raw_eval);\n#endif\n", "            corr_learn(b, ply, depth, best_score, raw_eval);\n#endif\n        if (%s && flag == TT_UPPER && depth >= 2 && ply > 0 && PLY(ply - 1).move != MV_NONE && !MV_IS_TACTICAL(PLY(ply - 1).move)) { int16_t pb = HIST_BONUS[depth < 16 ? depth : 15]; %s }\n" % (G("pcm"), old)))
    e("nnue.c", ("#define NNUE_B1_RT(bkt) NNUE_B1[bkt]", "#define NNUE_B1_RT(bkt) g_nnue_b1[bkt]"))

NETS = ["w%d" % i for i in range(8)] + ["c3q"]
TABLES = "X(g_nnue_w0) X(g_nnue_b0) X(g_nnue_lut) X(g_nnue_b1)"
def nets(tree):
    """bin/nets.bin: the filled network tables of w0..w7 (net8.py build) and of the network in TREE"""
    out = b""; w = A / "bin/netdump"; w.mkdir(exist_ok=True); c = w / "netdump.c"
    c.write_text('#include <stdio.h>\n#include "engine_unity.c"\nint main(void){board_init_tables();nnue_init();\n#define X(t) fwrite(t,1,sizeof t,stdout);\n%s\nreturn 0;}\n' % TABLES)
    for n in NETS:
        s = A.parent / "net/src" / n if n != "c3q" else Path(tree) / "heracles/engine"
        sp.run(["gcc", "-O2", "-std=c99", "-w", *B.FLAGS, "-I", str(s), str(c), "-o", str(w / n)], check=True); o = sp.check_output([str(w / n)]); assert not out or len(out) % len(o) == 0; out += o
    (A / "bin/nets.bin").write_bytes(out); print("nets.bin", len(out) // len(NETS), "bytes each", digest(A / "bin/nets.bin")[:12])

LOADER = """
#define X(t) + sizeof t
enum { NETSIZE = 0 %s };
#undef X
static char *net_mem[9];
static void net_use(int i)
{
    if (!net_mem[i]) { FILE *f = fopen("%s", "rb"); net_mem[i] = malloc(NETSIZE); if (!f || fseek(f, (long)i * NETSIZE, SEEK_SET) || fread(net_mem[i], 1, NETSIZE, f) != NETSIZE) { fprintf(stderr, "no network\\n"); exit(4); } fclose(f); }
    const char *p = net_mem[i];
#define X(t) memcpy(t, p, sizeof t); p += sizeof t;
    %s
#undef X
}
""" % (TABLES, A / "bin/nets.bin", TABLES)

SET = """net_use(masks[sd][%d] * 4 + masks[sd][%d] * 2 + masks[sd][%d]); """ % tuple(K.index(k) for k in ("mix", "pow", "dis")) + """memcpy(g_tm, masks[sd], sizeof g_tm); { int m_ = 0; for (int k = 0; k < 5; k++) { MAT_SKIP_PC[1 + k] = (int16_t)g_tm[%d + k]; MAT_SKIP_PC[9 + k] = (int16_t)-g_tm[%d + k]; }
          for (int q = 0; q < 128; q++) if (!(q & 0x88)) m_ += MAT_SKIP_PC[b.sq[q] & 15]; b.mat = (int16_t)m_; }""" % (K.index("mP"), K.index("mP"))

def build(name, tree, plain=False):
    d = A / "bin" / name; d.mkdir(exist_ok=True); s = d / "engine"; src = Path(tree); src = src / "heracles/engine" if (src / "heracles/engine").exists() else src; shutil.rmtree(s, ignore_errors=True); shutil.copytree(src, s)
    c = tm36.RUNNER_C % dict(cycle=tm36.CYCLE)
    for a, b in (("g_tm36 = masks[sd];", "" if plain else SET), ("const unsigned masks[2]", "int *const masks[2]"),
                 ("    if (argc != 4) return 2;\n    unsigned a = (unsigned)strtoul(argv[1], NULL, 0), bm = (unsigned)strtoul(argv[2], NULL, 0);\n", "    if (argc != 2 + 2 * %d) return 2;\n    int a[%d], bm[%d];\n    for (int i = 0; i < %d; i++) { a[i] = atoi(argv[2 + i]); bm[i] = atoi(argv[2 + %d + i]); }\n" % ((len(K),) * 5)),
                 ("unsigned masks[2];", "int *masks[2];"), ("play(argv[3], ", "play(argv[1], ")): assert c.count(a) == 1, a; c = c.replace(a, b)
    if not plain: edits(s / "search.c"); evaluation(s); pieces(s); c = c.replace("static uint32_t ticks(void)", LOADER + "static uint32_t ticks(void)", 1)
    t = (s / "tt.c").read_text(); a = "static TTBucket *g_tt = NULL;"; assert t.count(a) == 1; (s / "tt.c").write_text(t.replace(a, "TTBucket *g_tt = NULL;"))
    (s / "tm_runner.c").write_text(c); sp.run(["gcc", "-O3", "-std=c99", "-w", "-D_GNU_SOURCE", *B.FLAGS, "-I", str(s), str(s / "tm_runner.c"), "-o", str(d / "tm_runner")], check=True)
    print("built", d / "tm_runner", digest(d / "tm_runner")[:12])

vals = lambda d, x: [str(d["levels"][k][v > 0]) for k, v in zip(d["levels"], x)]
def pair(job):
    d, line, fen, x = job; t = time.monotonic(); o = sp.check_output([str(A / "bin" / d["engine"] / "tm_runner"), fen, *vals(d, x), *vals(d, [-v for v in x])], text=True); out = []
    for s in o.split("\n"):
        if s.strip(): g, score, plies, why, flag = s.split(); out.append([line, x, int(g), float(score), int(plies), why, 0, 0, round((time.monotonic() - t) / 2, 3), int(flag)])
    assert len(out) == 2; return out

if __name__ == "__main__":
    a = sys.argv
    if a[1] == "nets": nets(a[2])
    elif a[1] == "build": build(a[2], a[3], len(a) > 4)
    elif a[1] == "design":
        d = dict(name=a[3], levels={k: list(v[1:]) for k, v in P.items()}, lines=[int(a[6]), int(a[7])], seed=int(a[5]), engine=a[4], sha256=digest(A / "bin" / a[4] / "tm_runner"), nets=digest(A / "bin/nets.bin"))
        X = np.array(list(tnfact.rows(d).values())); print(len(K), "factors,", len(X), "pairs, balance", np.abs(X.mean(0)).max(), "correlation", np.abs(X.T @ X / len(X) - np.eye(len(K))).max()); Path(a[2]).write_text(json.dumps(d, indent=1))
    elif a[1] == "show": tnfact.show(Path(a[2]), Path(a[3])); r = [json.loads(l) for l in open(a[3])]; print("flags", sum(x[9] > 0 for x in r), "of", len(r), "games; mean plies %.0f" % np.mean([x[4] for x in r]))
    else:
        dp, dest = Path(a[2]).resolve(), Path(a[3]).resolve(); d = json.loads(dp.read_text()); assert digest(A / "bin" / d["engine"] / "tm_runner") == d["sha256"] and digest(A / "bin/nets.bin") == d["nets"]
        guarded(); monitor = os.getppid(); done = tnfact.load(dest) if dest.exists() else {}; dest.write_text("".join(json.dumps(r) + "\n" for k in sorted(done) for r in done[k]))
        lo, hi = d["lines"]; fens = dict(zip(range(lo, hi), book(lo, hi))); todo = [(d, l, fens[l], x) for l, x in sorted(tnfact.rows(d).items()) if l not in done]
        print(f"{d['name']}: {len(todo)} pairs to play, {len(done)} done", flush=True)
        with mp.Pool(int(os.environ.get("J", 6))) as pool, dest.open("a", buffering=1) as f:
            for recs in pool.imap_unordered(pair, todo, chunksize=1):
                for r in recs: f.write(json.dumps(r) + "\n")
                if os.getppid() != monitor: pool.terminate(); raise SystemExit("guard gone")
