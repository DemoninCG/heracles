"""maclanes.py NAME HEADER: the tuned tree with another network -> trees/NAME. Samples the first layer in the 248 main searches of its own C engine,
writes the lane layout for it (mac/nnue_lanes.py), and verifies it. Then: varcheck-style check with FAST_TREE=trees/NAME."""
import json, shutil, subprocess as sp, sys
from pathlib import Path
F = Path(__file__).resolve().parent; sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed"); import build, lab
name, header = sys.argv[1], Path(sys.argv[2]); T = F / "trees" / name; shutil.rmtree(T, ignore_errors=True); shutil.copytree(F / "tuned", T, ignore=shutil.ignore_patterns(".git", "build")); E = T / "heracles/engine"
if header.resolve() != (F / "tuned/heracles/engine/nnue_data_v33.h").resolve(): shutil.copy2(header, E / "nnue_data_v33.h")
d = T / "samples"; d.mkdir(); t = (E / "nnue.c").read_text(); a = "#if NNUE_BIPOLAR\n    {\n        const int16_t (*lut_u)[128] = &g_nnue_lut[bkt][0];"; assert t.count(a) == 1
(d / "nnue_hook.c").write_text(t.replace(a, "    stat_hook(b, acc, bkt);\n" + a)); shutil.copy2(F / "stats/acc_dump.c", d / "acc_dump.c")
sp.run(["gcc", "-O2", "-std=c99", "-w", *build.FLAGS, "-I", str(d), "-I", str(E), str(d / "acc_dump.c"), "-o", str(d / "acc_dump")], check=True, cwd=d)
S = lab.suites(); ps = []; bins = []
for k in lab.MAIN:
    x = [s for s in S if s["key"] == k]; assert len({s["nodes"] for s in x}) == 1, k; b = d / f"{k.replace('/', '_')}.bin"; bins.append(b); p = sp.Popen([str(d / "acc_dump"), str(x[0]["nodes"]), str(b)], stdin=sp.PIPE, stdout=sp.DEVNULL, stderr=sp.PIPE, text=True); ps.append((k, p, "\n".join("\n".join(s["lines"]) for s in x) + "\n"))
import threading
th = [threading.Thread(target=lambda p=p, i=i, k=k: print(k, p.communicate(i)[1].strip())) for k, p, i in ps]; [t.start() for t in th]; [t.join() for t in th]
r = sp.run([sys.executable, "-B", str(E.parent / "mac/nnue_lanes.py"), str(E / "nnue_data_v33.h"), *map(str, bins), "-o", str(E / "nnue_lanes.h")], capture_output=True, text=True); print(r.stdout.strip() or r.stderr.strip()[-600:]); r.check_returncode()
import numpy as np
x = np.concatenate([np.fromfile(b, "<i2").reshape(-1, 452)[:, 4:228] for b in bins]); print(f"active outputs per evaluation in search: {(x > 0).sum(1).mean():.1f} of 224"); [b.unlink() for b in bins]
