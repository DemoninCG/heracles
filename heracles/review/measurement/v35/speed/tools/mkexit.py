"""Host counters: how zero-window nodes leave, for the core's design."""
from pathlib import Path
import shutil, subprocess as sp, sys, json, os
from collections import Counter
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed")
import build, lab
E = build.TREE / "heracles/engine"
s = (E / "search.c").read_text()
def rep(a, b, n=1):
    global s
    assert s.count(a) >= 1, a
    s = s.replace(a, b, n)
rep('AB_LINK SearchCtx g_ctx;', '''#include <stdio.h>
#define STN 200
static unsigned long long st[STN]; static const char *stn[STN];
#define ST(i,name) (st[i]++, stn[i]=name)
#define STA(i,name,v) (st[i]+=(v), stn[i]=name)
#define NW(a,z) ((z)-(a)==1 && (z)>=-28870 && (z)<=28871)
AB_LINK SearchCtx g_ctx;''')
q = s.index("Score q_entry(Board *b, Score alpha"); a = s.index("Score ab_entry(Board *b, Score alpha, Score beta, int PLY_PARAM")
Q, A, pre = s[q:a], s[a:], s[:q]
def rq(x, y):
    global Q
    assert x in Q, x
    Q = Q.replace(x, y, 1)
def ra(x, y):
    global A
    assert x in A, x
    A = A.replace(x, y, 1)
rq("    if (!mode) {\n        /* Preserve", "    int zw = NW(alpha,beta) && mode != 2; int B = mode ? 20 : 0;\n    if (zw) { if (mode) ST(20,\"q1\"); else ST(0,\"q0\"); }\n    if (!mode) {\n        /* Preserve")
rq("return RC_DRAW_SCORE;", "{ if (zw) ST(1,\"q0 draw\"); return RC_DRAW_SCORE; }")
rq("        if (fl == TT_EXACT) return ts;\n        if (fl == TT_LOWER && ts >= beta) return ts;\n        if (fl == TT_UPPER && ts <= alpha) return ts;\n",
   "        if (zw) ST(B+2,\"q tt hit\");\n        if (fl == TT_EXACT || (fl == TT_LOWER && ts >= beta) || (fl == TT_UPPER && ts <= alpha)) { if (zw) ST(B+3,\"q tt cut\"); return ts; }\n")
rq("        stand_pat = quiet_stand(b, alpha, beta, ply, mode);\n", '''        if (zw) {
            int ph = b->phase > 4; Score mat = b->side == WHITE ? b->mat : -b->mat;
            const EvalEntry *e = &g_eval_tt[b->hash & EVAL_TT_MASK]; int hit = e->key16 == (b->hash_hi | 1u);
            if (ph && mat >= beta+450) ST(B+4, "q mat high"); else if (ph && mat <= alpha-450) ST(B+5, "q mat low");
            else if (hit) ST(B+6, "q eval cached"); else ST(B+7, "q eval needed");
        }
        stand_pat = quiet_stand(b, alpha, beta, ply, mode);
''')
rq("        if (stand_pat >= beta) return stand_pat;\n", "        if (zw && stand_pat < beta) ST(B+9, \"q stand below\"); else if (zw) ST(B+8, \"q stand cut\");\n        if (stand_pat >= beta) return stand_pat;\n")
rq("        if (n == 0) return best;\n", "        if (zw) { ST(B+10, \"q gens\"); STA(B+11, \"q gen moves\", n); if (!n) ST(B+12, \"q gen empty\"); if (n==1) ST(B+13, \"q gen one\"); }\n        if (n == 0) return best;\n")
rq("            if (!mk) continue;\n            legal++;\n", "            if (zw) ST(B+14, \"q makes\");\n            if (!mk) continue;\n            legal++;\n")
ra("    if (charge_node()) return 0;\n", "    int zw = NW(alpha,beta) && ply > 0; int B = in_chk ? 80 : 40;\n    if (zw) { if (in_chk) ST(80,\"chk\"); else ST(40,\"ab\"); if (excl) ST(B+1,\"excl\"); if (depth == 1) ST(B+18,\"depth 1\"); if (depth == 2) ST(B+19,\"depth 2\"); }\n    if (charge_node()) return 0;\n")
ra("return RC_DRAW_SCORE;", "{ if (zw) ST(B+2,\"draw\"); return RC_DRAW_SCORE; }")
ra("            if (fl == TT_EXACT) return ts;\n            if (fl == TT_LOWER && ts >= beta) return ts;\n            if (fl == TT_UPPER && ts <= alpha) return ts;\n",
   "            if (fl == TT_EXACT || (fl == TT_LOWER && ts >= beta) || (fl == TT_UPPER && ts <= alpha)) { if (zw) ST(B+3,\"tt cut\"); return ts; }\n")
ra("        if (!was_lazy) {\n", "        if (zw) { if (was_lazy) ST(B+4,\"lazy eval\"); else { const EvalEntry *e = &g_eval_tt[b->hash & EVAL_TT_MASK]; if (e->key16 == (b->hash_hi | 1u)) ST(B+5, \"eval cached\"); else ST(B+6,\"eval needed\"); } }\n        if (!was_lazy) {\n")
ra("            if (eval - rfp_margin >= beta) {\n", "            if (eval - rfp_margin >= beta) {\n                if (zw) { ST(B+7,\"rfp\"); if (PLY(ply).ev == EV_NONE) ST(B+8,\"rfp on lazy\"); }\n")
ra("            if (qsc <= alpha) return qsc;\n", "            if (zw) { ST(B+9,\"razor\"); if (qsc <= alpha) ST(B+10,\"razor cut\"); }\n            if (qsc <= alpha) return qsc;\n")
ra("            if (nsc >= beta) {\n", "            if (zw) { ST(B+11,\"null\"); if (nsc >= beta) ST(B+12,\"null cut\"); }\n            if (nsc >= beta) {\n")
ra("    /* Staged move loop */\n", "    if (zw) { ST(B+13,\"loop\"); if (PLY(ply).ev == EV_NONE && !in_chk) ST(B+14,\"loop on lazy\"); }\n    /* Staged move loop */\n")
ra("                if (!mk) continue;\n                legal++;\n", "                if (zw) { ST(B+15,\"makes\"); if (MV_IS_CAP(m)) ST(B+16,\"makes cap\"); if (PC_TYPE(b->sq[mk ? MV_TO88(m) : MV_FROM88(m)]) == PT_KING) ST(B+17,\"makes king\"); }\n                if (!mk) { if (zw) ST(B+20,\"illegal\"); continue; }\n                if (zw && mk == 2) ST(B+21,\"gives check\");\n                legal++;\n")
Path("search_exit.c").write_text(pre + Q + A)
src = Path("stat_main.c").read_text().replace('#include "search_stat.c"', '#include "search_exit.c"').replace("struct Board_;", "")
Path("exit_main.c").write_text(src)
sp.run(["gcc", "-O2", "-w", "-std=gnu99", *build.FLAGS, "-I", str(E), "-I", ".", "exit_main.c", "-o", "exit_main"], check=True)
tot = Counter(); names = {}
ps = []
for x in lab.suites():
    if x["key"] in lab.MAIN:
        p = sp.Popen(["./exit_main", str(x["nodes"])], stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE, text=True)
        ps.append((x, p))
import threading
res = {}
def go(x, p): res[x["key"]] = p.communicate("\n".join(x["lines"]) + "\n")
th = [threading.Thread(target=go, args=a) for a in ps]
[t.start() for t in th]; [t.join() for t in th]
for k, (o, e) in res.items():
    for l in e.splitlines():
        i, n, v = l.split("\t"); tot[int(i)] += int(v); names[int(i)] = n
N = 20455510
for i in sorted(tot): print(f"{i:4d} {names[i]:18s} {tot[i] / N:8.4f}")
