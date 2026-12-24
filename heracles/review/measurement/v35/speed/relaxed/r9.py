"""R9: third round of networks (net10.py) and three extensions of the parent credit and history constants, on/off against x1. Clock and runner of tmfact_r7.py.
  r9.py nets TREE | build TREE [plain NAME] | design OUT.json SEED LO HI | run DESIGN.json OUT.jsonl"""
import re, sys, os, json
from pathlib import Path
import tmfact_r7 as T, r8
A = T.A; NAME = "r9"; NETFILE = A / "bin/nets_r9.bin"
SLOT = ["hist2", "pcmx", "pcmc", "net"]; ON = ["hist2", "pcmx", "pcmc", "oldm", "mixe", "pow"]        # soft = oldm x mixe x pow
def vals(names, x, net=None):
    v = dict(zip(names, x)); i = sum((v[k] > 0) * w for k, w in (("oldm", 4), ("mixe", 2), ("pow", 1))) if net is None else net
    return [str(int(v[k] > 0)) for k in SLOT[:3]] + [str(i)]
def edits(sc):
    s = sc.parent; t = (s / "tune.h").read_text()
    for k, a, b in (("CONTB", 7, 8), ("MALUS", 5, 4)): t, n = re.subn(rf"(#define T_{k}\s+){a}\b", rf"\g<1>(g_tm[0] ? {b} : {a})", t); assert n == 1, k
    (s / "tune.h").write_text(t.replace("#define T_RFP ", "extern int g_tm[];\n#define T_RFP ", 1)); H = lambda m, x: "{ " + ", ".join(str(min(m * d * d, x)) for d in range(16)) + " }"
    t = sc.read_text(); t, n = re.subn(r"AB_LINK const int16_t HIST_BONUS\[16\]\s+= \{[^}]*\};", f"int g_tm[4]; static const int16_t HB_[2][16] = {{ {H(27, 1459)}, {H(30, 1600)} }};\n#define HIST_BONUS HB_[g_tm[0]]\n", t); assert n == 1
    a = "            history_cell(&HISTORY(b->side ^ 1u, PLY(ply - 1).move), pb, pb << 3, 1);\n"; assert t.count(a) == 1
    t = t.replace(a, """            if (g_tm[2]) {
                HMove pm = PLY(ply - 1).move; uint16_t k = b->sq[MV_TO88(pm)] | ((pm & 0x7700) >> 1), one = ch_prefix[PLY(ply - 2).dest], two = ply >= 2 ? ch_prefix[PLY(ply - 3).dest] : 0; int16_t cb = pb * T_CONTB / 4;
                if (one) history_cell(&continuation[0][one ^ k], cb, cb << 3, 1);
                if (two) history_cell(&continuation[1][two ^ k], cb, cb << 3, 1);
            }
            if (g_tm[1]) pb += pb >> 1;
""" + a); sc.write_text(t)
    n = s / "nnue.c"; t = n.read_text(); a = "#define NNUE_B1_RT(bkt) NNUE_B1[bkt]"; assert t.count(a) == 1; n.write_text(t.replace(a, "#define NNUE_B1_RT(bkt) g_nnue_b1[bkt]"))
def patch():
    T.K = SLOT; T.edits = edits; T.evaluation = lambda s: None; T.pieces = lambda s: None; T.SET = "memcpy(g_tm, masks[sd], sizeof g_tm); net_use(g_tm[3]);"
    old = str(A / "bin/nets.bin"); assert T.LOADER.count(old) == 1; T.LOADER = T.LOADER.replace(old, str(NETFILE)); T.NETS = [f"y{i}" for i in range(8)] + ["c3q"]     # the ninth is the network in TREE (x1)
if __name__ == "__main__":
    a = sys.argv
    if a[1] == "nets":
        import shutil; patch(); keep = A / "bin/nets.bin"; shutil.copy2(keep, A / "bin/nets_keep.bin"); T.nets(a[2]); keep.rename(NETFILE); (A / "bin/nets_keep.bin").rename(keep)
    elif a[1] == "build": patch(); T.build(a[4] if len(a) > 3 else NAME, a[2], len(a) > 3)
    else:
        r8.NAME = NAME; r8.NETFILE = NETFILE; r8.ON = dict.fromkeys(ON); r8.vals = vals; r8.main(a)
