"""heldref.py BUNDLE DIR: the 2,000 held-out searches with the answers of build/fast35/out/oracle-BUNDLE/probe -> out/DIR"""
import json, shutil, sys
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed")
from oracle36 import OUT, traces
b, d = sys.argv[1:3]; old = OUT / "out/heldout-c3q"; new = OUT / "out" / d; new.mkdir(exist_ok=True); s = json.loads((old / "suites.json").read_text())
got = traces(OUT / "out" / ("oracle-" + b) / "probe", s); n = sum(a != c for x, g in zip(s, got) for a, c in zip(x["expected"], g))
for x, g in zip(s, got): x["expected"] = g
(new / "suites.json").write_text(json.dumps(s)); shutil.copy2(old / "heldout.py", new / "heldout.py"); print("held-out reference", d, "changed", n, "of", sum(map(len, got)))
