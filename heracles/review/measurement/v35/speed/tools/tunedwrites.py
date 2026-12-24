"""tunedwrites.py cache|writes NAME [arguments of c3q_cache.py / c3q_writes.py]: those two checks (contents of the evaluation cache after every search;
order, node, address and value of every write to it) against the switchboard source of a tuned build, net/src/s_NAME, instead of the frozen exact-line C.
Suites: suites-NAME.json and out/heldout-NAME. SUITES must name the first. First: cache NAME --record."""
import hashlib, json, os, shutil, sys
from pathlib import Path
F = Path(__file__).resolve().parent; what, name = sys.argv[1:3]; sys.argv = [what] + sys.argv[3:]; sys.path.insert(0, str(F / "out/astra-checks"))
import c3q_cache as C
mask = json.loads((F / "approx/bin" / ("s_" + name) / "bundle.json").read_text())["mask"]; ref = F / "refs" / name; root = F / "out" / ("cache-" + name)
if not ref.exists():
    shutil.copytree(F / "net/src" / ("s_" + name), ref / "heracles-3.5/engine"); shutil.copy2(F / "out" / ("oracle-s_" + name) / "probe_1mb.c", ref / "probe_1mb.c")
new = dict(MAIN=F / f"suites-{name}.json", EXTRA=F / f"out/heldout-{name}/suites.json", ROOT=root, REF=ref, HEADER=C.digest(ref / "heracles-3.5/engine/nnue_data_v33.h"), FLAGS=C.FLAGS + ["-DR1=2", f"-DRX_INIT={mask}"])
mods = [C]
if what == "writes": import c3q_writes as W; mods.append(W)
for m in mods: [setattr(m, k, v) for k, v in new.items()]
mods[-1].main()
