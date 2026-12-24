"""Host counters: would a small cache of combined capture rows pay? Simulated for several sizes and fill rules."""
from pathlib import Path
import subprocess as sp, sys, threading
from collections import Counter
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed")
import build, lab
E = build.TREE / "heracles/engine"
nn = (E / "nnue.c").read_text()
def sub(t, a, b, n=1):
    assert a in t, a
    return t.replace(a, b, n)
HDR = '''#include <stdio.h>
static unsigned long long cs_n, cs_q, cs_hit[8][3], cs_fill[8][3], cv_hit[8][3], cv_fill[8][3];
static uint32_t cs_tag[8][3][8192], cv_tag[8][3][8192]; static uint16_t cs_seen[8192], cv_seen[8192];
static const int cs_size[8] = {32, 64, 96, 128, 192, 256, 512, 1024};
static uint32_t cs_mix(uint32_t k) { k *= 2654435761u; return k ^ (k >> 15); }
static void cs_one(uint32_t key, uint32_t tag[8][3][8192], uint16_t *seen, unsigned long long hit[8][3], unsigned long long fill[8][3]) {
    uint32_t h = cs_mix(key + 1); uint16_t s16 = (uint16_t)(h >> 16) | 1; int sl = h & 8191; int again = seen[sl] == s16; seen[sl] = s16;
    for (int i = 0; i < 8; i++) {
        int n = cs_size[i], a = (int)(((unsigned long long)(h & 0xffff) * n) >> 16), b = (int)(((unsigned long long)((h * 40503u >> 8) & 0xffff) * n) >> 16);
        if (tag[i][0][a] == key + 1) hit[i][0]++; else { fill[i][0]++; tag[i][0][a] = key + 1; }
        if (tag[i][1][a] == key + 1) hit[i][1]++; else if (again) { fill[i][1]++; tag[i][1][a] = key + 1; }
        /* a slot loses its row only after a miss without a hit in between */
        static uint8_t age[2][8][8192]; int w = tag == cs_tag;
        if (tag[i][2][a] == key + 1) { hit[i][2]++; if (age[w][i][a] < 3) age[w][i][a]++; } else if (again) { if (age[w][i][a]) age[w][i][a]--; else { fill[i][2]++; tag[i][2][a] = key + 1; age[w][i][a] = 1; } }
    }
}
'''
nn = HDR + nn
nn = sub(nn, "    const NnueAcc *acc = nnue_sync(b);", '''    int k_ = b->acc - g_nnue_acc, d_ = b->acc->dirty_w | b->acc->dirty_b, p_ = k_;
    if (d_) { while (p_ > 0 && (g_nnue_acc[p_].dirty_w | g_nnue_acc[p_].dirty_b)) p_--; }
    int one_ = d_ && k_ - p_ == 1 && !(b->acc->dirty_w == 2 || b->acc->dirty_b == 2), cap_ = one_ && b->acc->cap_pc && b->acc->mv_pc == b->acc->mv_to_pc;
    const NnueAcc *acc = nnue_sync(b);
    if (one_) { if (!cap_) cs_q++; else { cs_n++;
        const NnueAcc *c_ = b->acc; uint32_t x = (c_->w_xor & 7 ? 1u << 28 : 0) | (c_->b_xor & 7 ? 1u << 29 : 0);
        cs_one(x | c_->mv_pc | (uint32_t)c_->mv_from << 4 | (uint32_t)c_->mv_to << 12 | (uint32_t)c_->cap_pc << 20, cs_tag, cs_seen, cs_hit, cs_fill);
        for (int v = 0; v < 2; v++) { int xr = v ? c_->b_xor : c_->w_xor, pf = v ? 8 : 0;
            cs_one((c_->mv_pc ^ pf) | (uint32_t)(c_->mv_from ^ xr) << 4 | (uint32_t)(c_->mv_to ^ xr) << 12 | (uint32_t)(c_->cap_pc ^ pf) << 20, cv_tag, cv_seen, cv_hit, cv_fill); }
    } }''')
Path("nnue_acc.c").write_text(nn)
src = Path("q_main.c").read_text().replace('"search_q.c"', '"search.c"').replace('"nnue.c"', '"nnue_acc.c"')
i = src.index("    unsigned long long N=0;")
src = src[:i] + '''    fprintf(stderr, "N\\t%llu\\t%llu\\n", cs_n, cs_q);
    for (int i = 0; i < 8; i++) for (int p = 0; p < 3; p++) fprintf(stderr, "S\\t%d\\t%d\\t%llu\\t%llu\\t%llu\\t%llu\\n", cs_size[i], p, cs_hit[i][p], cs_fill[i][p], cv_hit[i][p], cv_fill[i][p]);
    return 0;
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
nodes = 0; N = Counter(); S = Counter()
for k, (o, e) in res.items():
    nodes += sum(int(l.split()[3]) for l in o.splitlines())
    for l in e.splitlines():
        f = l.split("\t")
        if f[0] == "N": N["cap"] += int(f[1]); N["quiet"] += int(f[2])
        else:
            for j, n in enumerate(("pair hit", "pair fill", "view hit", "view fill")): S[int(f[1]), int(f[2]), n] += int(f[3 + j])
print(f"{nodes:,} nodes; single-step updates per node: capture {N['cap']/nodes:.4f}, quiet {N['quiet']/nodes:.4f}")
print("pair = one entry of 448 bytes for both views; view = one row of 224 bytes, shared by both views")
for n in (32, 64, 96, 128, 192, 256, 512, 1024):
    for p, name in enumerate(("fill always", "fill on 2nd", "sticky")):
        a, b, c, d = (S[n, p, k] for k in ("pair hit", "pair fill", "view hit", "view fill"))
        print(f"{n:5d} {name:12s} pair: {n*448//1024:4d} KB hit {a/N['cap']:.3f} fill {b/N['cap']:.3f} gain {(a*1568-b*3800-N['cap']*60)/nodes:+7.1f}   view: {n*224//1024:4d} KB hit {c/2/N['cap']:.3f} fill {d/2/N['cap']:.3f} gain {(c*784-d*1900-N['cap']*2*40)/nodes:+7.1f}")
