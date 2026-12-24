"""Pawn-king cache census on the main suites: misses per evaluation for several cache sizes and keys; how often a miss's pawns/kings differ by one step from the parent.  pkmiss.py"""
import re, subprocess as sp, threading
import evals as V
d = V.A / "bin/e_pk"; V.make("pk")
e = (d / "engine/eval.c").read_text()
e = e.replace("rx_ne++, sc = nnue_eval_board(b);", "rx_ne++, pk_census(b), sc = nnue_eval_board(b);")
e = e.replace("static unsigned long rx_ne;", '''static unsigned long rx_ne;
#define PKN 7
static unsigned long pk_m[PKN]; static uint64_t *pk_t[PKN]; static const int pk_bits[PKN] = { 12, 13, 14, 15, 14, 14, 22 };
static uint64_t pk_z(uint64_t x) { x += 0x9E3779B97F4A7C15ull; x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ull; x = (x ^ (x >> 27)) * 0x94D049BB133111EBull; return x ^ (x >> 31); }
static void pk_census(const Board *b)
{
    uint64_t p = 0; int i, c, k;
    for (c = 0; c < 2; c++) for (i = 0; i < b->pwcount[c]; i++) p ^= pk_z(c * 128 + b->pwlist[c][i] + 1);
    uint64_t kk = p ^ pk_z(1000 + b->nplist[0][0]) ^ pk_z(2000 + b->nplist[1][0]);
    for (k = 0; k < PKN; k++) {
        uint64_t key = k == 4 ? kk ^ pk_z(3000 + b->side) : k == 5 ? kk ^ pk_z(4000 + b->phase / 3) : kk, *t;
        if (!pk_t[k]) pk_t[k] = calloc(1ul << pk_bits[k], 8);
        t = &pk_t[k][key & ((1ul << pk_bits[k]) - 1)];
        if (*t != key) { pk_m[k]++; *t = key; }
    }
}''').replace("#include <stdio.h>", "#include <stdio.h>\n#include <stdlib.h>")
e = e.replace('fprintf(stderr, "EVALS %lu\\n", rx_ne);', 'fprintf(stderr, "EVALS %lu\\nPK", rx_ne); for (int k = 0; k < PKN; k++) fprintf(stderr, " %lu", pk_m[k]); fprintf(stderr, "\\n");')
(d / "engine/eval.c").write_text(e)
sp.run(["gcc", "-O2", "-std=gnu99", "-w", "-DRELEASE_PROBE", *V.build.FLAGS, "-DR1=2", "-I", str(d / "engine"), str(d / "probe.c"), "-o", str(d / "probe")], check=True)
out = {}
def go(x): r = sp.run([str(d / "probe"), str(x["nodes"])], input="\n".join(x["lines"]) + "\n", capture_output=True, text=True); out[x["key"]] = (int(re.search(r"EVALS (\d+)", r.stderr)[1]), list(map(int, re.search(r"PK (.*)", r.stderr)[1].split())))
th = [threading.Thread(target=go, args=(x,)) for x in V.S]; [t.start() for t in th]; [t.join() for t in th]
names = ["4K entries", "8K", "16K", "32K", "16K, side in key", "16K, phase bucket in key", "4M (compulsory)"]
print(f"{'cache':26}" + "".join(f"{k:>14}" for k in out) + f"{'all':>10}")
for i, n in enumerate(names): print(f"{n:26}" + "".join(f"{100*v[1][i]/v[0]:13.1f}%" for v in out.values()) + f"{100*sum(v[1][i] for v in out.values())/sum(v[0] for v in out.values()):9.1f}%")
