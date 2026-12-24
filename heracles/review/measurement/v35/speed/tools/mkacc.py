"""Host counters: which stored accumulators are ever read again, by node type and predicted margin."""
from pathlib import Path
import subprocess as sp, sys, threading
from collections import Counter, defaultdict
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed")
import build, lab
E = build.TREE / "heracles/engine"
s = (E / "search.c").read_text(); nn = (E / "nnue.c").read_text(); bd = (E / "board.c").read_text()
def sub(t, a, b, n=1):
    assert a in t, a
    return t.replace(a, b, n)
HDR = '''#include <stdio.h>
#ifndef ACC_ST
#define ACC_ST
static struct { int active, cls, bin, used, nul; } aev[80];
static int a_cls, a_bin; static int16_t pe[80];
static unsigned long long at[8][24][8];
static void a_fin(int k) { if (aev[k].active) { int u = aev[k].used > 5 ? 5 : aev[k].used; at[aev[k].cls][aev[k].bin][u]++; if (aev[k].nul) at[aev[k].cls][aev[k].bin][6]++; aev[k].active = 0; } }
#endif
'''
nn = HDR + nn
nn = sub(nn, "    const NnueAcc *acc = nnue_sync(b);", '''    int k_ = b->acc - g_nnue_acc, d_ = b->acc->dirty_w | b->acc->dirty_b, p_ = k_;
    if (d_) { while (p_ > 0 && (g_nnue_acc[p_].dirty_w | g_nnue_acc[p_].dirty_b)) p_--; if (aev[p_].active) aev[p_].used++; }
    else if (aev[k_].active) { aev[k_].used++; aev[k_].nul = 1; }
    const NnueAcc *acc = nnue_sync(b);
    if (d_) { if (k_ - p_ == 2) g_nnue_acc[k_ - 1].dirty_w = g_nnue_acc[k_ - 1].dirty_b = 1; else for (int j = p_ + 1; j < k_; j++) { a_fin(j); aev[j].active = 1; aev[j].cls = 7; aev[j].bin = 23; aev[j].used = 1; aev[j].nul = 0; }
      a_fin(k_); aev[k_].active = 1; aev[k_].cls = a_cls + 4 * !!b->acc->cap_pc; aev[k_].bin = a_bin; aev[k_].used = 0; aev[k_].nul = 0; }''')
bd = HDR + bd
bd = bd.replace("NnueAcc *acc = ++b->acc;", "NnueAcc *acc = ++b->acc; a_fin(b->acc - g_nnue_acc);")
s = sub(s, 'AB_LINK SearchCtx g_ctx;', '''#define ASET(c, ply, beta) do { a_cls = (c); int e_ = (ply) ? pe[(ply) - 1] : 32767; if (e_ == 32767) a_bin = 22; else { static const int V[8] = {0,100,300,300,500,900,0,0}; e_ = -e_; if (b->acc && (PLY((ply) - 1).move || (c) < 2)) e_ -= V[PC_TYPE(b->acc->cap_pc)]; e_ -= (beta); e_ = (e_ + 5000) / 50 - 100; a_bin = e_ < -10 ? 0 : e_ > 10 ? 20 : e_ + 10; } } while (0)
AB_LINK SearchCtx g_ctx;''')
s = sub(s, "        stand_pat = quiet_stand(b, alpha, beta, ply, mode);", "        ASET(mode ? 1 : 0, ply, beta); stand_pat = quiet_stand(b, alpha, beta, ply, mode); pe[ply] = stand_pat;")
s = sub(s, "            static_eval = eval_position(b);", "            ASET(pv_node ? 3 : 2, ply, beta); static_eval = eval_position(b); pe[ply] = static_eval;")
s = sub(s, "        PLY(ply).ev = EV_NONE;\n        improving = 0;\n    } else {", "        PLY(ply).ev = EV_NONE; pe[ply] = 32767;\n        improving = 0;\n    } else {")
Path("search_acc.c").write_text(s); Path("nnue_acc.c").write_text(nn); Path("board_acc.c").write_text(bd)
src = Path("q_main.c").read_text().replace('"search_q.c"', '"search_acc.c"').replace('"nnue.c"', '"nnue_acc.c"').replace('"board.c"', '"board_acc.c"')
i = src.index("    unsigned long long N=0;")
src = src[:i] + '''    for (int c = 0; c < 8; c++) for (int i = 0; i < 24; i++) for (int u = 0; u < 7; u++) if (at[c][i][u]) fprintf(stderr, "%d\\t%d\\t%d\\t%llu\\n", c, i, u, at[c][i][u]); return 0;
}
'''
Path("acc_main.c").write_text(src)
sp.run(["gcc", "-O2", "-w", "-std=gnu99", "-DP6_NATIVE", *build.FLAGS, "-I", str(E), "-I", ".", "acc_main.c", "-o", "acc_main"], check=True)
res = {}; ps = []
for x in lab.suites():
    if x["key"] in lab.MAIN:
        ps.append((x, sp.Popen(["./acc_main", str(x["nodes"])], stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE, text=True)))
def go(x, p): res[x["key"]] = p.communicate("\n".join(x["lines"]) + "\n")
th = [threading.Thread(target=go, args=a) for a in ps]
[t.start() for t in th]; [t.join() for t in th]
nodes = 0; T = defaultdict(lambda: [0] * 7)
for k, (o, e) in res.items():
    nodes += sum(int(l.split()[3]) for l in o.splitlines())
    for l in e.splitlines():
        c, i, u, v = map(int, l.split("\t")); T[c, i][u] += v
N = ["q first, quiet", "q later, quiet", "ab zero window, quiet", "ab pv, quiet", "q first, capture", "q later, capture", "ab zero window, capture", "ab pv, capture/replayed"]
print(f"{nodes:,} nodes")
S, P = 1344, 4000
for c in range(8):
    tot = [sum(T[c, i][u] for i in range(24)) for u in range(7)]
    n = sum(tot[:6])
    if not n: continue
    print(f"\n{N[c]}: {n/nodes:.4f}/node, never read {tot[0]/n:.3f}, once {tot[1]/n:.3f}, 2+ {sum(tot[2:6])/n:.3f}, null/readout {tot[6]/n:.3f}")
    gain = 0
    for i in range(24):
        t = T[c, i]; m = sum(t[:6])
        if not m: continue
        g = (t[0] * S - (m - t[0]) * P) / nodes
        gain += max(g, 0)
        lab_ = "none" if i == 22 else "replay" if i == 23 else f"{(i-10)*50:+d}"
        print(f"   {lab_:>7s}  {m/nodes:.4f}  unread {t[0]/m:.3f}  gain {g:+7.1f}")
    print(f"   best policy gain {gain:.1f} cycles/node")
