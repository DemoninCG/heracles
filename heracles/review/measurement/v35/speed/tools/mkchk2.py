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
static int nchk(const Board *b) { int k = b->nplist[b->side][0], n = 0; for (int f=0; f<128; f++) if (!(f&0x88) && b->sq[f] && ((b->sq[f]>>3) != b->side)) {
    int pc = b->sq[f], pt = pc&7, d = k-f; 
    if (pt==1) { int u = pc>>3 ? -16 : 16; if (d==u-1||d==u+1) n++; }
    else if (pt==2) { static const int o[8]={-33,-31,-18,-14,14,18,31,33}; for (int i=0;i<8;i++) if (o[i]==d) n++; }
    else if (pt!=6) { static const int o[8]={-17,-15,15,17,-16,-1,1,16}; for (int i=pt==4?4:0;i<(pt==3?4:8);i++) for (int t=f+o[i]; !(t&0x88); t+=o[i]) { if (t==k) n++; if (b->sq[t]) break; } } }
    return n; }
static inline int impossible_evasion(const Board *b, HMove m, int *checker);
static int g_ck, g_dbl;
static int pe(Board *b, HMove m) { if (MV_FROM88(m) == b->nplist[b->side][0]) return 1; if (g_dbl) return 0; return !impossible_evasion(b, m, &g_ck); }
static int lastr(Board *b, HMove m) { return PC_TYPE(b->sq[MV_FROM88(m)]) == 1 && ((MV_TO88(m)>>4)%7==0); }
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
rq("        if (!q_in_chk && m == tt_move) continue;\n", """        if (!q_in_chk && m == tt_move) continue;
        if (q_in_chk && n > 1 && !tied) { int ck = -1; g_ck = -1; g_dbl = nchk(b) > 1; if (pe(b, m)) for (int j=i+1;j<n;j++) if (scores[j] == scores[i] && pe(b, moves[j])) { tied = 1; ST(115, "q tie reached"); if (scores[i] == 0) ST(116, "q zero tie reached"); break; } }
""")
rq("    sint n, i, legal = 0;\n", "    sint n, i, legal = 0, tied = 0;\n")
rq("    } else {\n#if defined(C3) && C3 != 3\n        stand_pat = corr_stand", '''        { int v[256], k=0; for (i=0;i<n;i++) if (lg(b, moves[i])) v[k++] = n > 1 ? scores[i] : 0;
          STA(102, "q chk moves", n); STA(103, "q chk legal", k); ST(104 + (k>3?3:k), k==0?"q legal 0":k==1?"q legal 1":k==2?"q legal 2":"q legal 3+");
          if (ties(v,k)) ST(108, "q chk ties"); if (tt_move) ST(109, "q chk has tt");
          g_ck = -1; g_dbl = nchk(b) > 1; if (g_dbl) ST(110, "q double"); if (b->ep_sq != SQ_NONE) ST(111, "q ep set");
          int pr = 0; k = 0; for (i=0;i<n;i++) if (pe(b, moves[i])) { v[k++] = n > 1 ? scores[i] : 0; pr |= lastr(b, moves[i]); }
          STA(112, "q pseudo ev", k); if (ties(v,k)) ST(113, "q pseudo ties"); if (pr) ST(114, "q promo ev"); }
    } else {
#if defined(C3) && C3 != 3
        stand_pat = corr_stand''')
ra("                cnt = movegen_tactical(b, moves);\n                if (cnt) first_tactical(b, moves, scores, cnt, MV_NONE);\n", '''                cnt = movegen_tactical(b, moves);
                if (cnt) first_tactical(b, moves, scores, cnt, MV_NONE);
                if (in_chk) { int v[256], k=0; for (int i=0;i<cnt;i++) if (moves[i] != tt_move && lg(b, moves[i])) v[k++] = score_tactical(b, moves[i]);
                    ST(120, "chk tact"); STA(121, "chk tact moves", cnt); STA(122, "chk tact legal", k); ST(123+(k>2?3:k), k==0?"tact legal 0":k==1?"tact legal 1":k==2?"tact legal 2":"tact legal 3+");
                    if (ties(v,k)) ST(127, "tact ties");
                    g_ck = -1; g_dbl = nchk(b) > 1; if (g_dbl) ST(128, "chk double"); if (b->ep_sq != SQ_NONE) ST(129, "chk ep set"); int pr = 0; k = 0;
                    for (int i=0;i<cnt;i++) if (pe(b, moves[i])) { v[k++] = score_tactical(b, moves[i]); pr |= lastr(b, moves[i]); }
                    STA(130, "chk tact pseudo", k); if (ties(v,k)) ST(131, "tact pseudo ties"); if (pr) ST(132, "tact promo"); if (!k) ST(133, "tact pseudo none"); if (k == 1) ST(134, "tact pseudo one"); }
''')
ra('''                    idx = 0;
                    stage = &&P6_STG_QUIET;
                }
            }
            continue;
        P6_STG_QUIET: {''', '''                    if (in_chk) { int v[256], k=0, z=0; for (int i=0;i<cnt;i++) { HMove q = moves[i]; if (q==tt_move||q==k0||q==k1||q==cm||!lg(b,q)) continue;
                            int sc = i < q_pos_end || i >= q_neg_start ? scores[i] : 0; v[k++] = sc; z += sc == 0; }
                        ST(140, "chk quiet"); STA(141, "chk quiet moves", cnt); STA(142, "chk quiet legal", k); ST(143+(k>3?4:k), k==0?"quiet legal 0":k==1?"quiet legal 1":k==2?"quiet legal 2":k==3?"quiet legal 3":"quiet legal 4+");
                        if (k>1 && ties(v,k)) { ST(148, "quiet ties"); if (z>1) ST(149, "quiet zero ties"); } if (!q_spec_end) ST(150, "no special");
                        g_ck = -1; g_dbl = nchk(b) > 1; int pr = 0; k = z = 0; for (int i=0;i<cnt;i++) { HMove q = moves[i]; if (!pe(b,q)) continue; int r = MV_TO88(q)>>4; pr |= PC_TYPE(b->sq[MV_FROM88(q)])==1 && (r==0||r==1||r==6||r==7);
                            int sc = i < q_pos_end || i >= q_neg_start ? scores[i] : 0; v[k++] = sc; z += sc == 0; }
                        STA(151, "quiet pseudo", k); if (ties(v,k)) { ST(152, "quiet pseudo ties"); if (z > 1) ST(153, "quiet pseudo zero"); } if (pr) ST(154, "quiet promo/7th"); if (!k) ST(155, "quiet pseudo none"); }
                    else { ST(160, "plain quiet"); STA(161, "plain quiet moves", cnt); STA(162, "positive", q_pos_end - q_spec_end); STA(163, "zero", q_neg_start - q_pos_end); STA(164, "negative", cnt - q_neg_start); if (depth <= 4 && !pv_node && best_score > -SCORE_MATE_IN_MAX && legal) ST(165, "plain prn"); }
                    idx = 0;
                    stage = &&P6_STG_QUIET;
                }
            }
            continue;
        P6_STG_QUIET: {''')
Path("search_chk2.c").write_text(pre + Q + A)
src = Path("stat_main.c").read_text().replace('#include "search_stat.c"', '#include "search_chk2.c"').replace("struct Board_;", "")
Path("chk_main2.c").write_text(src)
sp.run(["gcc", "-O2", "-w", "-std=gnu99", "-DP6_NATIVE", *build.FLAGS, "-I", str(E), "-I", ".", "chk_main2.c", "-o", "chk_main2"], check=True)
tot = Counter(); names = {}; res = {}; ps = []
for x in lab.suites():
    if x["key"] in lab.MAIN:
        ps.append((x, sp.Popen(["./chk_main2", str(x["nodes"])], stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE, text=True)))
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
