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

rq("    if (!mode) {\n        /* Preserve", "    if (!NW(alpha,beta) || ply == 0) { int z = beta-alpha==1; ST(10+z, z ? \"q mate window\" : \"q pv\");if (!z) { int lo = alpha >= -28871, hi = beta <= 28871; ST(56 + 2*lo + hi, lo ? hi ? \"q pv inside\" : \"q pv high open\" : hi ? \"q pv low open\" : \"q pv full\"); } if (mode == 2) ST(12+z, z ? \"q mate chk\" : \"q pv chk\"); }\n    if (!mode) {\n        /* Preserve")
rq("            if (!mk) continue;\n            legal++;\n", "            if (!NW(orig_alpha,beta)) ST(15, \"q C makes\");\n            if (!mk) continue;\n            legal++;\n")
ra("    if (charge_node()) return 0;\n", """    int cn = !NW(alpha,beta) || ply == 0, ty = ply == 0 ? 0 : beta-alpha==1 ? 1 : 2; if (cn) { ST(20+ty, ty==0?"root":ty==1?"mate window":"pv"); if (in_chk) ST(24+ty, ty==0?"root chk":ty==1?"mate chk":"pv chk"); STA(28+ty, ty==0?"root depth":ty==1?"mate depth":"pv depth", depth); if (excl) ST(32+ty, "excl"); }
    if (ply > 0 && beta - alpha > 1) { int lo = alpha >= -28871, hi = beta <= 28871; ST(50 + 2*lo + hi, lo ? hi ? "pv inside" : "pv high open" : hi ? "pv low open" : "pv full"); if (depth <= 0 || (depth == 1 && in_chk)) ST(54, "pv d0 chk"); if (excl) ST(55, "pv excl"); }
    if (charge_node()) return 0;
""")
ra("                if (!mk) continue;\n                legal++;\n", "                if (cn) ST(40+ty, ty==0?\"root makes\":ty==1?\"mate makes\":\"pv makes\");\n                if (!mk) continue;\n                legal++;\n")
Path("search_pv.c").write_text(pre + Q + A)
src = Path("stat_main.c").read_text().replace('#include "search_stat.c"', '#include "search_pv.c"').replace("struct Board_;", "")
Path("pv_main.c").write_text(src)
sp.run(["gcc", "-O2", "-w", "-std=gnu99", "-DP6_NATIVE", *build.FLAGS, "-I", str(E), "-I", ".", "pv_main.c", "-o", "pv_main"], check=True)
tot = Counter(); names = {}; res = {}; ps = []
for x in lab.suites():
    if x["key"] in lab.MAIN:
        ps.append((x, sp.Popen(["./pv_main", str(x["nodes"])], stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE, text=True)))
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
