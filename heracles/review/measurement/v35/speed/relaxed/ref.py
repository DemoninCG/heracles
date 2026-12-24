"""Reference results of a relaxed host build on all 299 searches: ref.py NAME -> bin/NAME/suites.json"""
import json, os, subprocess as sp, sys
from pathlib import Path
os.environ.pop("SUITES", None)
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed")
import lab
A = Path(__file__).resolve().parent
def make(name):
    su = lab.suites(); d = A / "bin" / name
    for exe in ("probe", "probe6"):
        ps = [sp.Popen([str(d / exe), str(s["nodes"])], stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.DEVNULL, text=True) for s in su]
        import threading
        out = {}
        th = [threading.Thread(target=lambda i=i, s=s, p=p: out.__setitem__(i, p.communicate("\n".join(s["lines"]) + "\n")[0].splitlines())) for i, (s, p) in enumerate(zip(su, ps))]
        [t.start() for t in th]; [t.join() for t in th]
        got = [out[i] for i in range(len(su))]
        assert all(len(g) == len(s["expected"]) for g, s in zip(got, su)), name
        if exe == "probe": first = got
        else: assert got == first, "the two C versions disagree"
    for s, g in zip(su, first): s["expected"] = g
    (d / "suites.json").write_text(json.dumps(su) + "\n"); print(name, "reference written,", sum(map(len, first)), "searches; both C versions agree")
if __name__ == "__main__":
    for n in sys.argv[1:]: make(n)
