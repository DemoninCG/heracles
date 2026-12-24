"""varcheck.py LABEL "K=V K=V ...": copy of the tuned tree with other values in tune.h; its own C search is the reference for its own Mac disk.
Prints the number of differing searches of the 299 (all are run, none stops the rest)."""
import fcntl, json, os, re, shutil, subprocess as sp, sys
from pathlib import Path
F = Path("/home/corban/heracles/heracles/build/fast35"); LAB = "/home/corban/heracles/heracles/review/measurement/v35/speed"; sys.path.insert(0, LAB)
name, sets = sys.argv[1], sys.argv[2].split(); tree = F / "scratch" / ("var_" + name); shutil.rmtree(tree, ignore_errors=True)
shutil.copytree(F / "tuned", tree, ignore=shutil.ignore_patterns(".git", "build")); h = tree / "heracles/engine/tune.h"; t = h.read_text()
for kv in sets:
    k, v = kv.split("="); t, n = re.subn(rf"(#define T_{k}\s+)-?\d+", rf"\g<1>{v}", t); assert n == 1, k
h.write_text(t); os.environ["FAST_TREE"] = str(tree)
import build, lab
from oracle36 import traces
d = build.OUT / "out" / ("var-" + name); d.mkdir(parents=True, exist_ok=True)
build.host(tree / "heracles", d, []); s = json.loads((F / "suites-c3q.json").read_text()); got = traces(d / "probe", s)
for x, g in zip(s, got): x["expected"] = g
ref = d / "suites.json"; ref.write_text(json.dumps(s)); lk = open(F / "scratch/mac.lock", "w"); fcntl.flock(lk, fcntl.LOCK_EX); m = build.mac(tree / "heracles", d, []); lk.close()
r = sp.run([sys.executable, "-B", LAB + "/lab.py", "bench", str(d / "mac.dsk"), "--suite", "all", "-j", "2"], env=dict(os.environ, SUITES=str(ref)), capture_output=True, text=True)
print(name, "|", (r.stdout.strip().splitlines() or r.stderr.strip().splitlines())[-1][:230], "| free", m["free"])
