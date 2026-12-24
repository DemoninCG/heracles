"""Host counters: network evaluations by kind of the last move and state of the parent's accumulator."""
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
nn = '#include <stdio.h>\nstatic unsigned long long pk[4][16]; static unsigned long long mk[16];\n' + sub(nn, "    const NnueAcc *acc = nnue_sync(b);", '''    {
        const NnueAcc *a_ = b->acc; int d_ = a_ ? a_->dirty_w | a_->dirty_b : 0, w_, k_;
        if (!d_) { w_ = 0; k_ = 0; }
        else {
            const NnueAcc *p_ = a_; int bad_ = 0;
            while (p_ > g_nnue_acc && (p_->dirty_w | p_->dirty_b)) { if (p_->rk_pc || p_->dirty_w == 2 || p_->dirty_b == 2) bad_ = 1; p_--; }
            w_ = a_ - p_ == 1 ? 1 : 2;
            k_ = a_->mv_pc != a_->mv_to_pc ? (a_->cap_pc ? 2 : 1) : a_->rk_pc ? 3 : (a_->dirty_w == 2 || a_->dirty_b == 2) ? 4 : a_->cap_pc && a_->cap_sq != a_->mv_to ? 5 : a_->cap_pc ? 7 : 6;
            if (w_ == 2 && bad_) k_ += 8;
        }
        pk[w_][k_]++;
    }
    const NnueAcc *acc = nnue_sync(b);''')
Path("nnue_promo.c").write_text(nn)
bd = (E / "board.c").read_text()
bd = '#include <stdio.h>\nstatic unsigned long long mvk[8];\n' + sub(bd, "    uint8_t pt    = PC_TYPE(pc);\n", "    uint8_t pt    = PC_TYPE(pc);\n    mvk[MV_IS_PROMO(m) ? (MV_IS_CAP(m) ? 1 : 0) + (MV_PROMO_PT(m) == PT_QUEEN ? 0 : 2) : fl == MF_EP ? 4 : (fl == MF_CASTLE_K || fl == MF_CASTLE_Q) ? 5 : MV_IS_CAP(m) ? 6 : 7]++;\n")
Path("board_promo.c").write_text(bd)
src = Path("acc_dump.c").read_text()
i, j = src.index("static void stat_hook(const void *bv"), src.index("int main")
src = src[:i] + src[j:]
src = src.replace("static void stat_hook(const void *b, const void *cur, int bkt);", "").replace("nnue_hook.c", "nnue_promo.c").replace('"board.c"', '"board_promo.c"').replace('df = fopen(argv[2], "wb");', "")
src = src.replace("fclose(df);", "")
k = src.rindex("return 0;")
src = src[:k] + 'for (int a = 0; a < 3; a++) for (int c = 0; c < 16; c++) if (pk[a][c]) fprintf(stderr, "%d %llu\\n", a * 16 + c, pk[a][c]); for (int a = 0; a < 8; a++) fprintf(stderr, "%d %llu\\n", 100 + a, mvk[a]); ' + src[k:]
Path("promo_main.c").write_text(src)
sp.run(["gcc", "-O2", "-w", "-std=gnu99", "-DP6_NATIVE", *build.FLAGS, "-I", str(E), "-I", ".", "promo_main.c", "-o", "promo_main"], check=True)
res = {}; ps = []
for x in lab.suites():
    if x["key"] in lab.MAIN: ps.append((x, sp.Popen(["./promo_main", str(x["nodes"])], stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE, text=True)))
def go(x, p): res[x["key"]] = p.communicate("\n".join(x["lines"]) + "\n")
th = [threading.Thread(target=go, args=a) for a in ps]
[q.start() for q in th]; [q.join() for q in th]
c = Counter(); N = 0
for o, e in res.values():
    N += sum(int(l.split()[3]) for l in o.splitlines())
    for l in e.splitlines():
        if len(l.split()) == 2 and l.replace(" ", "").isdigit(): i, v = map(int, l.split()); c[i] += v
print(f"{N:,} nodes")
K = ["none pending", "promotion", "capture-promotion", "castling", "king mirror", "en passant", "quiet", "capture", "", "promotion*", "capture-promotion*", "castling*", "king mirror*", "en passant*", "quiet*", "capture*"]
for a, t in enumerate(("clean", "one move pending", "several pending")):
    for k in range(16):
        if c[a * 16 + k]: print(f"  {t:18} {K[k]:20} {c[a*16+k]/N:.5f} per node")
for a, t in enumerate(("queen promotion", "queen capture-promotion", "under", "under capture", "ep", "castling", "capture", "quiet")): print(f"  made: {t:24} {c[100+a]/N:.5f}")
for x, p in ps: print(x["key"], "exit", p.returncode, len(res[x["key"]][0].splitlines()), "searches of", len(x["lines"]), "lines;", res[x["key"]][1][-200:].count("\n"))
