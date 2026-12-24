"""As mkcap.py: the slot's own tag as filter, cheap hashes."""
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
#define NS 6
#define NH 6
#define NM 4
static unsigned long long cs_n, hit[NS][NH][NM], fill[NS][NH][NM];
static uint32_t tag[NS][NH][NM][1024]; static uint8_t st[NS][NH][NM][1024];
static const int cs_size[NS] = {32, 64, 96, 128, 192, 256};
static void cs_one(int pc, int from, int to, int cap, int wx, int bx) {
    uint32_t key = 1 + (pc | (uint32_t)from << 4 | (uint32_t)to << 12 | (uint32_t)cap << 20 | (uint32_t)(wx & 1) << 28 | (uint32_t)(bx & 1) << 29), g = key * 2654435761u; g ^= g >> 15;
    int f6 = (from & 7) | (from >> 1 & 56), t6 = (to & 7) | (to >> 1 & 56);
    uint32_t h[NH]; h[0] = g & 0xffff;
    h[1] = ((from * 0x55u) ^ (to * 0x1du) ^ (cap * 0x35u) ^ (pc * 0x4bu)) & 0xffff;
    h[2] = (((from << 8 | to) ^ (pc << 8 | cap) * 16u) * 40503u) >> 8 & 0xffff;           /* two words xored, one mulu */
    h[3] = (((from << 8 | to) ^ (pc << 8 | cap) * 8u) * 40503u) >> 8 & 0xffff;
    h[4] = ((to ^ from * 2 ^ cap * 4 ^ pc * 32) & 0x3ff) * 64u + 7;
    h[5] = (((from << 8 | to) + (pc << 8 | cap) * 0x1b5u) * 40503u) >> 8 & 0xffff;
    for (int i = 0; i < NS; i++) for (int k = 0; k < NH; k++) { int a = (int)((unsigned long long)h[k] * cs_size[i] >> 16);
        for (int m = 0; m < NM; m++) { uint32_t *t = &tag[i][k][m][a]; uint8_t *s = &st[i][k][m][a];   /* s: 0 = tag only, 1.. = row built, extra lives */
            int top = m == 0 ? 2 : m == 1 ? 4 : m == 2 ? 8 : 4, gain = m == 3 ? 2 : 1;
            if (*t == key) { if (*s) { hit[i][k][m]++; *s = *s + gain > top ? top : *s + gain; } else { fill[i][k][m]++; *s = 1; } }
            else if (*s > 1) (*s)--; else { *t = key; *s = 0; } } }
}
'''
nn = HDR + nn
nn = sub(nn, "    const NnueAcc *acc = nnue_sync(b);", '''    int k_ = b->acc - g_nnue_acc, d_ = b->acc->dirty_w | b->acc->dirty_b, p_ = k_;
    if (d_) { while (p_ > 0 && (g_nnue_acc[p_].dirty_w | g_nnue_acc[p_].dirty_b)) p_--; }
    int one_ = d_ && k_ - p_ == 1 && !(b->acc->dirty_w == 2 || b->acc->dirty_b == 2), cap_ = one_ && b->acc->cap_pc && b->acc->mv_pc == b->acc->mv_to_pc;
    const NnueAcc *acc = nnue_sync(b);
    if (cap_) { cs_n++; const NnueAcc *c_ = b->acc; cs_one(c_->mv_pc, c_->mv_from, c_->mv_to, c_->cap_pc, c_->w_xor, c_->b_xor); }''')
Path("nnue_acc.c").write_text(nn)
src = Path("q_main.c").read_text().replace('"search_q.c"', '"search.c"').replace('"nnue.c"', '"nnue_acc.c"')
i = src.index("    unsigned long long N=0;")
src = src[:i] + '''    fprintf(stderr, "N\\t%llu\\n", cs_n);
    for (int i = 0; i < NS; i++) for (int k = 0; k < NH; k++) for (int m = 0; m < NM; m++) fprintf(stderr, "S\\t%d\\t%d\\t%d\\t%llu\\t%llu\\n", cs_size[i], k, m, hit[i][k][m], fill[i][k][m]);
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
nodes = 0; n = 0; H = Counter(); F = Counter()
for k, (o, e) in res.items():
    nodes += sum(int(l.split()[3]) for l in o.splitlines())
    for l in e.splitlines():
        f = l.split("\t")
        if f[0] == "N": n += int(f[1])
        else: H[tuple(map(int, f[1:4]))] += int(f[4]); F[tuple(map(int, f[1:4]))] += int(f[5])
print(f"{nodes:,} nodes, {n/nodes:.4f} captures/node; gain in cycles/node, 1568 per hit, 3800 per fill, 80 per lookup")
print("hash:      ideal   xor of multiples   mulu/16    mulu/8   shifts   mulu 0x1b5")
for s in (32, 64, 96, 128, 192, 256):
    for m, name in enumerate(("lives 2", "lives 4", "lives 8", "lives 4, +2")):
        print(f"{s:4d} rows {s*448//1024:3d} KB {name:12s}" + "".join(f"  {(H[s,k,m]*1568-F[s,k,m]*3800-n*80)/nodes:+7.1f} ({H[s,k,m]/n:.2f})" for k in range(6)))
