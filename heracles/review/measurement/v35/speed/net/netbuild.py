"""netbuild.py NAME MODEL: exact-line engine with MODEL's weights -> net/src/NAME (engine source) and approx/bin/NAME/uci"""
import shutil, subprocess as sp, sys
import export36 as E, numpy as np, build
def make(name, model, tree=E.LAB / "build/fast35/work/heracles/engine", flags=()):
    src = E.HERE / "src" / name; shutil.rmtree(src, ignore_errors=True); shutil.copytree(tree, src)
    t = (src / "nnue.c").read_text(); a = "int32_t num = (int32_t)(int16_t)w1 * (int16_t)(q * q);\n                int32_t val = (num >= 0) ? ((num + 8192) >> 14)"; assert t.count(a) == 1
    (src / "nnue.c").write_text(t.replace(a, a.replace(";\n", ";\n#ifdef NNUE_CURVES\n                { int x = q > 64 ? q - 64 : 0; num += (int32_t)NNUE_U1[b * (2 * NNUE_H) + src] * (q << 7) + (int32_t)NNUE_H1[b * (2 * NNUE_H) + src] * (x * x); }\n#endif\n", 1)))
    cv = E.curves(model); p = np.load(E.HERE / "perm_released.npy"); idx, b0, w1, b1 = E.quant(model); b, before, after = E.calibrated(idx[:, p], b0[p], w1[:, :, p], b1, src, cv=[x[:, :, p] for x in cv] if cv else None, flags=flags)
    print(name, "tempo before", np.round(before, 1), "after", np.round(after, 1), "output bias", b)
    w = E.CB[idx[:, p]]; s = np.zeros((12, 64, 112)); full = np.zeros((768, 112)); full[E.ROWS] = w; full = full.reshape(12, 64, 112)
    hi = b0[p] + np.sort(np.maximum(full, 0).max(0), 0)[-32:].sum(0); lo = -b0[p] + np.sort(np.maximum(-full, 0).max(0), 0)[-32:].sum(0); m = np.maximum(hi, lo); print("lanes safe at eight", (m <= 4095).sum(), "largest bound", m.max())
    out = E.LAB / "build/fast35/approx/bin" / name; out.mkdir(parents=True, exist_ok=True)
    sp.run(["gcc", "-O3", "-std=c99", "-w", *build.FLAGS, *flags, "engine_unity.c", "uci.c", "-o", str(out / "uci")], cwd=src, check=True)
if __name__ == "__main__": make(sys.argv[1], sys.argv[2], *([E.LAB / "build/fast35/sb/heracles/engine", ["-DR1=2"]] if sys.argv[1].startswith("s_") else []))
