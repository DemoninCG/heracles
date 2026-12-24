"""Host counters: what in-check nodes really need, for an evasion path in the core."""
from pathlib import Path
import subprocess as sp, sys, threading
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
static int lg(Board *b, HMove m) { Undo u; if (!make_move_fast(b, m, &u, 1)) return 0; unmake_move(b, &u); return 1; }
static int ties(const int *v, int n) { int t = 0; for (int i=0;i<n;i++) for (int j=i+1;j<n;j++) if (v[i]==v[j]) t++; return t; }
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


ra("    if (charge_node()) return 0;\n", """    if (charge_node()) return 0;
    int qs_t = 0, qs_z = 0, qs_n = 0, qs_nt = 0, qs_on = 0, qs_p = 0;
""")
ra("""                    idx = 0;
                    stage = &&P6_STG_QUIET;""", """                    idx = 0;
                    qs_on = !in_chk; qs_t = qs_z = qs_n = qs_nt = qs_p = 0;
                    if (qs_on) { ST(1, "stages"); STA(2, "moves", cnt - q_spec_end); STA(3, "positive", q_pos_end - q_spec_end); STA(4, "zero", q_neg_start - q_pos_end); STA(5, "negative", cnt - q_neg_start);
                      if (q_spec_end) ST(6, "with special"); int r6 = 0, r7 = 0; for (int pi = 0; pi < (int)b->pwcount[b->side]; pi++) { int r = b->pwlist[b->side][pi] & 0x70; if (b->side == WHITE) { r6 |= r == 0x50; r7 |= r == 0x60; } else { r6 |= r == 0x20; r7 |= r == 0x10; } }
                      if (threat_sq != SQ_NONE) ST(7, "threat"); if (r6) ST(8, "rank six"); if (r7) ST(9, "rank seven"); if (threat_sq == SQ_NONE && !r6 && !r7) ST(10, "plain stage"); if (pv_node) ST(11, "pv stage"); ST(60 + (depth > 9 ? 9 : depth), "depth"); STA(70 + (depth > 9 ? 9 : depth), "moves at depth", cnt); if (!cnt) ST(12, "none"); if (cnt > 40) ST(13, "over 40"); }
                    stage = &&P6_STG_QUIET;""")
ra("""                    if (idx < q_pos_end) {
                        cand = pick_best_move(moves, scores, q_pos_end, idx);""", """                    if (qs_on && idx >= q_spec_end && idx < q_pos_end) { int mx = -32768, c = 0; for (int j = idx; j < q_pos_end; j++) if (scores[j] > mx) { mx = scores[j]; c = 1; } else if (scores[j] == mx) c++; ST(20, "positive picks"); STA(21, "positive scan", q_pos_end - idx); if (c > 1) { ST(22, "tied positive picks"); if (!qs_t++) ST(23, "stages with a positive tie"); } qs_p++; }
                    if (qs_on && idx >= q_pos_end && idx < q_neg_start) { ST(24, "zero picks"); if (!qs_z++) { ST(25, "stages reaching zero"); if (q_neg_start - q_pos_end > 1) ST(26, "of these with 2+ zeros"); } }
                    if (qs_on && idx >= q_neg_start) { int mx = -32768, c = 0; for (int j = idx; j < cnt; j++) if (scores[j] > mx) { mx = scores[j]; c = 1; } else if (scores[j] == mx) c++; ST(30, "negative picks"); STA(31, "negative scan", cnt - idx); if (!qs_n++) ST(32, "stages reaching negative"); if (c > 1) { ST(33, "tied negative picks"); if (!qs_nt++) ST(34, "stages with a negative tie"); } if (qs_n > 8) ST(35, "negative picks past 8"); }
                    if (idx < q_pos_end) {
                        cand = pick_best_move(moves, scores, q_pos_end, idx);""")
Path("search_q.c").write_text(pre + Q + A)
src = Path("stat_main.c").read_text().replace('#include "search_stat.c"', '#include "search_q.c"').replace("struct Board_;", "")
Path("q_main.c").write_text(src)
sp.run(["gcc", "-O2", "-w", "-std=gnu99", "-DP6_NATIVE", *build.FLAGS, "-I", str(E), "-I", ".", "q_main.c", "-o", "q_main"], check=True)
tot = Counter(); names = {}; res = {}; ps = []
for x in lab.suites():
    if x["key"] in lab.MAIN:
        ps.append((x, sp.Popen(["./q_main", str(x["nodes"])], stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE, text=True)))
def go(x, p): res[x["key"]] = p.communicate("\n".join(x["lines"]) + "\n")
th = [threading.Thread(target=go, args=a) for a in ps]
[t.start() for t in th]; [t.join() for t in th]
nodes = 0
for k, (o, e) in res.items():
    nodes += sum(int(l.split()[3]) for l in o.splitlines())
    for l in e.splitlines():
        i, n, v = l.split("\t"); tot[int(i)] += int(v); names[int(i)] = n
print(f"{nodes:,} nodes")
for i in sorted(tot): print(f"{i:4d} {names[i]:18s} {tot[i] / nodes:8.4f}")
