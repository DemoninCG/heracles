"""Reference results for the curve network n_c3q: frozen 3.5 source, EGOFF, the new network header, and the C table loop
extended by the two curve terms. No speed work in it, so it checks the speed work. Writes build/fast35/suites-c3q.json.
First the same source with the old network must give the present reference (suites.json)."""
import hashlib, json, shutil, sys, tarfile
import build
from oracle36 import LAB, OUT, TARBALL, SHA, OLD, NEW, traces
HEADER = OUT / "net/src/n_c3q/nnue_data_v33.h"
A = "int32_t num = (int32_t)(int16_t)w1 * (int16_t)(q * q);\n                int32_t val = (num >= 0) ? ((num + 8192) >> 14)"
B = A.replace(";\n", ";\n                { int x = q > 64 ? q - 64 : 0; num += (int32_t)NNUE_U1[b * (2 * NNUE_H) + n] * (q << 7) + (int32_t)NNUE_H1[b * (2 * NNUE_H) + n] * (x * x); }\n", 1)
if __name__ == "__main__":
    suites = json.loads((OUT / "suites.json").read_text()); assert hashlib.sha256(TARBALL.read_bytes()).hexdigest() == SHA
    ref = OUT / "ref37"; shutil.rmtree(ref, ignore_errors=True); ref.mkdir()
    with tarfile.open(TARBALL) as tf: tf.extractall(ref, filter="data")
    src = ref / "heracles-3.5"; ev = src / "engine/eval.c"; t = ev.read_text(); assert t.count(OLD) == 1; ev.write_text(t.replace(OLD, NEW))
    build.host(src, ref, []); assert traces(ref / "probe", suites) == [s["expected"] for s in suites], "old network does not reproduce suites.json"
    nn = src / "engine/nnue.c"; t = nn.read_text(); assert t.count(A) == 1; nn.write_text(t.replace(A, B)); shutil.copy2(HEADER, src / "engine/nnue_data_v33.h")
    build.host(src, ref, []); got = traces(ref / "probe", suites); n = sum(a != b for s, g in zip(suites, got) for a, b in zip(s["expected"], g))
    for s, g in zip(suites, got): s["expected"] = g
    other = json.loads((OUT / "out/astra-curves-c3q/suites.json").read_text())
    print("equal to Astra's reference:", [s["expected"] for s in other] == got, "| changed by the network:", n, "of", sum(map(len, got)))
    (OUT / "suites-c3q.json").write_text(json.dumps(suites) + "\n")
    print("header", hashlib.sha256(HEADER.read_bytes()).hexdigest()[:16], "written", OUT / "suites-c3q.json")
