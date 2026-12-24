"""qval.py MODEL...: quantised validation loss, plain and with the 0.90 gain and tempo steps removed/kept"""
import subprocess as sp, sys, tempfile
from pathlib import Path
import numpy as np
import export36 as E
def run(idx, b0, w1, b1, cv=None):
    d = Path(tempfile.mkdtemp(dir="/tmp/claude-1000/s/700687860480/scratchpad")); w0 = np.zeros((768, 112), int); w0[E.ROWS] = E.CB[idx]
    f = lambda n, a, s: f"static const int {n}{s} = {{" + ",".join(map(str, np.ravel(a))) + "};\n"
    (d / "rowdata.h").write_text(f("Q_B0", b0, "[112]") + f("Q_B1", b1, "[8]") + "static const int Q_W0[768][112] = {" + ",".join("{" + ",".join(map(str, r)) + "}" for r in w0) + "};\nstatic const int Q_W1[8][2][112] = {" + ",".join("{" + ",".join("{" + ",".join(map(str, v)) + "}" for v in b) + "}" for b in w1) + "};\n" + "".join(f("Q_" + n, x, "[8][2][112]") for n, x in zip(("U1", "H1"), cv or [np.zeros((8, 2, 112), int)] * 2)))
    sp.run(["gcc", "-Ofast", "-march=znver2", "-fopenmp", "-w", "-I", str(d), str(E.HERE / "qval.c"), "-o", str(d / "q"), "-lm"], check=True); return sp.check_output([str(d / "q"), str(E.HERE / "big20.bin")]).decode().strip()
if __name__ == "__main__":
    for m in sys.argv[1:]:
        w0, b0, w1, b1 = E.read(m); idx, qb, W, B = E.quant(m); k = 400 * 1.57 * 16
        print(Path(m).name, "ungained", run(idx, qb, np.clip(np.rint(w1 * k), -30000, 30000).astype(int), np.rint(b1 * k).astype(int), E.curves_plain(m)))
