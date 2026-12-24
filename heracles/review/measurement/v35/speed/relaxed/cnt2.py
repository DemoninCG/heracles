"""Counters: quiet children that end at once on the parent's evaluation, TT-based cutoffs without a network run."""
from pathlib import Path
import subprocess as sp, sys, threading
from collections import Counter
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed")
import build, lab
E = build.TREE / "heracles/engine"
s = (E / "search.c").read_text()
def sub(t, a, b, n=1):
    assert a in t, a
    return t.replace(a, b, n)
s = sub(s, 'AB_LINK SearchCtx g_ctx;', '''#include <stdio.h>
static unsigned long long ct[400];
#define C(i) ct[i]++
#define CA(i,v) ct[i]+=(v)
AB_LINK SearchCtx g_ctx;''')
# every quiet child of a zero-window, unchecked node
old1 = "                        sc = (Score)(-via_gate(b, (Score)(-beta), (Score)(-alpha), ply + 1,\n                                               depth - 1 + (m == tt_move ? se_ext : 0), child_chk, 1));"
assert old1 in s
def wrap(call, dc):
    return f'''{{ int q_ = !is_tact && !(m & MF_CASTLE_K) && !pv_node && !in_chk && ply > 0 && PLY(ply).ev != EV_NONE; int dc_ = ({dc}); if (dc_ < 0) dc_ = 0; unsigned long long n0_ = node_count(); int a_ = alpha;
                        {call}
                        if (q_) {{ int k_ = dc_ > 4 ? 4 : dc_; int gap = a_ - PLY(ply).ev - (dc_ <= 6 ? 99 * dc_ : 9999); unsigned long long n_ = node_count() - n0_;
                          C(10 + k_); CA(20 + k_, n_);
                          int bin = gap < -60 ? 0 : gap < -31 ? 1 : gap < 0 ? 2 : gap < 31 ? 3 : gap < 62 ? 4 : gap < 120 ? 5 : 6;
                          int base = 100 + k_ * 40 + bin * 5; if (child_chk) {{ C(30 + k_); }} else {{ C(base); CA(base + 1, n_); if (sc > a_) C(base + 2); if (n_ <= (dc_ ? 1 : 2)) C(base + 3); if (P6_IN_QUIET) C(base + 4); }} }} }}'''
s = s.replace(old1, wrap(old1.strip(), "depth - 1 + (m == tt_move ? se_ext : 0)"), 1)
old2 = "                        sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1 - R, child_chk, 1));"
assert old2 in s
s = s.replace(old2, wrap(old2.strip(), "depth - 1 - R"), 1)
# evaluations at main nodes that the TT score alone could settle
s = sub(s, "            static_eval = eval_position(b);", '''            C(40); if (!pv_node && depth <= 6 && !excl && beta < SCORE_MATE_IN_MAX && beta > -SCORE_MATE_IN_MAX) { C(41); if (tte) { Score t_ = tt_score_to_search(tte->score, ply); C(42); if (TT_FLAG(tte) != TT_UPPER && t_ - RFP_MARGIN[depth] >= beta) { C(43); uint16_t k16 = (uint16_t)(b->hash_hi | 1u); if (g_eval_tt[b->hash & EVAL_TT_MASK].key16 != k16) C(44); } } }
            static_eval = eval_position(b);''')
s = sub(s, "            if (score >= beta + Q_MARGIN) return beta;" if False else "        P6_STG_GEN_QUIET: {", "        P6_STG_GEN_QUIET: { if (!pv_node && !in_chk) { C(50); if (depth == 1) C(51); if (depth == 1 && PLY(ply).ev != EV_NONE && alpha - PLY(ply).ev >= 31) C(52); if (depth == 1 && PLY(ply).ev != EV_NONE && alpha - PLY(ply).ev >= 31 && static_eval + FUT_MARGIN[1] > alpha) C(53); }")
Path("search_cnt.c").write_text(s)
main = Path("../stats/acc_dump.c").read_text()
i, j = main.index("static void unpack"), main.index("int main")
main = main[:i] + main[j:]
main = main.replace("static void stat_hook(const void *b, const void *cur, int bkt);", "").replace("nnue_hook.c", "nnue.c").replace('"search.c"', '"search_cnt.c"').replace("df = fopen(argv[2], \"wb\");", "").replace('fprintf(stderr, "%lu evals\\n", evn); fclose(df);', 'for (int i = 0; i < 400; i++) if (ct[i]) fprintf(stderr, "%d %llu\\n", i, ct[i]);')
Path("cnt_main.c").write_text(main)
sp.run(["gcc", "-O2", "-w", "-std=gnu99", "-DP6_NATIVE", *build.FLAGS, "-I", str(E), "-I", ".", "cnt_main.c", "-o", "cnt_main"], check=True)
res = {}; ps = []
for x in lab.suites():
    if x["key"] in lab.MAIN:
        ps.append((x, sp.Popen(["./cnt_main", str(x["nodes"])], stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE, text=True)))
def go(x, p): res[x["key"]] = p.communicate("\n".join(x["lines"]) + "\n")
th = [threading.Thread(target=go, args=a) for a in ps]
[q.start() for q in th]; [q.join() for q in th]
c = Counter(); N = 0
for o, e in res.values():
    N += sum(int(l.split()[3]) for l in o.splitlines())
    for l in e.splitlines():
        i, v = map(int, l.split()); c[i] += v
P = lambda i: c[i] / N
print(f"{N:,} nodes")
print("main-node evaluations", round(P(40), 4), " zero window d<=6", round(P(41), 4), " with TT entry", round(P(42), 4), " TT alone cuts", round(P(43), 5), " and not in the eval cache", round(P(44), 5))
print("quiet stage reached (zero window, no check)", round(P(50), 4), " depth 1", round(P(51), 4), " with ev <= alpha-31", round(P(52), 4), " of these not already futile", round(P(53), 4))
B = ["<-60", "-60..-31", "-31..0", "0..31", "31..62", "62..120", ">=120"]
for k in range(5):
    print(f"child depth {k}{'+' if k == 4 else ''}: quiet children {P(10+k):.4f}/node, {P(20+k):.4f} nodes in them, checks {P(30+k):.4f}")
    for b in range(7):
        i = 100 + 40 * k + 5 * b
        if c[i]: print(f"    alpha - ev - margin {B[b]:>9}: {P(i):.5f} children, {P(i+1):.5f} nodes, ended at once {c[i+3]/c[i]:.3f}, raised alpha {100*c[i+2]/c[i]:.3f}%, from the quiet stage {c[i+4]/c[i]:.2f}")
