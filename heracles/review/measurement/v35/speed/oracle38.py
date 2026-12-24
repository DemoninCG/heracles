"""oracle38.py BUNDLE OUT.json: reference results of a tuned player. They come from the switchboard source of the matches
(build/fast35/net/src/BUNDLE, compiled with its rule mask), not from the port, so they check both the C and the 68000 port."""
import json, sys
import build
from oracle36 import OUT, traces
name, out = sys.argv[1:3]; suites = json.loads((OUT / "suites-c3q.json").read_text()); mask = json.loads((OUT / "approx/bin" / name / "bundle.json").read_text())["mask"]
dest = OUT / "out" / ("oracle-" + name); dest.mkdir(parents=True, exist_ok=True)
# the suite trees hold engine files at the top; build.host wants src/engine
src = dest / "src"; src.mkdir(exist_ok=True); e = src / "engine"; e.unlink(missing_ok=True); e.symlink_to(OUT / "net/src" / name)
build.host(src, dest, ["-DR1=2", f"-DRX_INIT={mask}"]); got = traces(dest / "probe", suites); n = sum(a != b for s, g in zip(suites, got) for a, b in zip(s["expected"], g))
for s, g in zip(suites, got): s["expected"] = g
(OUT / out).write_text(json.dumps(suites) + "\n"); print("reference", out, "searches changed:", n, "of", sum(map(len, got)))
