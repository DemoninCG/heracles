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
rq("        n = movegen_all(b, moves);\n", "        if (NW(alpha,beta)) ST(100,\"q chk gen\"); else ST(101,\"q chk gen wide\");\n        n = movegen_all(b, moves);\n")
rq("    } else {\n#if defined(C3) && C3 != 3\n        stand_pat = corr_stand", '''        { int v[256], k=0; for (i=0;i<n;i++) if (lg(b, moves[i])) v[k++] = n > 1 ? scores[i] : 0;
          STA(102, "q chk moves", n); STA(103, "q chk legal", k); ST(104 + (k>3?3:k), k==0?"q legal 0":k==1?"q legal 1":k==2?"q legal 2":"q legal 3+");
          if (ties(v,k)) ST(108, "q chk ties"); if (tt_move) ST(109, "q chk has tt"); }
    } else {
#if defined(C3) && C3 != 3
        stand_pat = corr_stand''')
ra("                cnt = movegen_tactical(b, moves);\n                if (cnt) first_tactical(b, moves, scores, cnt, MV_NONE);\n", '''                cnt = movegen_tactical(b, moves);
                if (cnt) first_tactical(b, moves, scores, cnt, MV_NONE);
                if (in_chk) { int v[256], k=0; for (int i=0;i<cnt;i++) if (moves[i] != tt_move && lg(b, moves[i])) v[k++] = score_tactical(b, moves[i]);
                    ST(120, "chk tact"); STA(121, "chk tact moves", cnt); STA(122, "chk tact legal", k); ST(123+(k>2?3:k), k==0?"tact legal 0":k==1?"tact legal 1":k==2?"tact legal 2":"tact legal 3+");
                    if (ties(v,k)) ST(127, "tact ties"); }
''')
ra('''                    idx = 0;
                    stage = &&P6_STG_QUIET;
                }
            }
            continue;
        P6_STG_QUIET: {''', '''                    if (in_chk) { int v[256], k=0, z=0; for (int i=0;i<cnt;i++) { HMove q = moves[i]; if (q==tt_move||q==k0||q==k1||q==cm||!lg(b,q)) continue;
                            int sc = i < q_pos_end || i >= q_neg_start ? scores[i] : 0; v[k++] = sc; z += sc == 0; }
                        ST(140, "chk quiet"); STA(141, "chk quiet moves", cnt); STA(142, "chk quiet legal", k); ST(143+(k>3?4:k), k==0?"quiet legal 0":k==1?"quiet legal 1":k==2?"quiet legal 2":k==3?"quiet legal 3":"quiet legal 4+");
                        if (k>1 && ties(v,k)) { ST(148, "quiet ties"); if (z>1) ST(149, "quiet zero ties"); } if (!q_spec_end) ST(150, "no special"); }
                    else { ST(160, "plain quiet"); STA(161, "plain quiet moves", cnt); STA(162, "positive", q_pos_end - q_spec_end); STA(163, "zero", q_neg_start - q_pos_end); STA(164, "negative", cnt - q_neg_start); if (depth <= 4 && !pv_node && best_score > -SCORE_MATE_IN_MAX && legal) ST(165, "plain prn"); }
                    idx = 0;
                    stage = &&P6_STG_QUIET;
                }
            }
            continue;
        P6_STG_QUIET: {''')
Path("search_chk.c").write_text(pre + Q + A)
src = Path("stat_main.c").read_text().replace('#include "search_stat.c"', '#include "search_chk.c"').replace("struct Board_;", "")
Path("chk_main.c").write_text(src)
sp.run(["gcc", "-O2", "-w", "-std=gnu99", "-DP6_NATIVE", *build.FLAGS, "-I", str(E), "-I", ".", "chk_main.c", "-o", "chk_main"], check=True)
tot = Counter(); names = {}; res = {}; ps = []
for x in lab.suites():
    if x["key"] in lab.MAIN:
        ps.append((x, sp.Popen(["./chk_main", str(x["nodes"])], stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE, text=True)))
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
