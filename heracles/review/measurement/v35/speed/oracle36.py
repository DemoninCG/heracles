"""Reference results for the 3.6 player: frozen 3.5 plus one edit, EGOFF (no endgame scaling after the network).

The reference is a host build of the untouched 3.5 archive with that edit only. It contains none of the
speed work, so it checks the speed work. Its traces must also equal those of the verified 3.6 build
build/v36/x36_egoff. Writes build/fast35/suites.json; the 3.5 results stay in suites35.json.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess as sp
import tarfile

import build

LAB, OUT = build.LAB, build.OUT
TARBALL = LAB / "build/v35/final/Heracles-3.5-source.tar.gz"
SHA = "e657e3b3bbbd9c88e86850b493b6bcd3ad48682892f8ad1573d091ec97898d34"
OLD = """        /* 3. Cold-path endgame scaling (phase <= 6 only) */
        if (b->phase <= 6) {"""
NEW = """        /* 3. 3.6: no HCE endgame scaling after the network (factorial EGOFF). */
        if (0) {"""


def traces(probe, suites):
    ps = [sp.Popen([str(probe), str(s["nodes"])], stdin=sp.PIPE, stdout=sp.PIPE, text=True) for s in suites]
    out = []
    for s, p in zip(suites, ps):
        out.append(p.communicate("\n".join(s["lines"]) + "\n")[0].splitlines())
        assert p.returncode == 0 and len(out[-1]) == len(s["expected"])
    return out


if __name__ == "__main__":
    old = OUT / "suites35.json"
    if not old.exists():
        shutil.copy2(OUT / "suites.json", old)
    suites = json.loads(old.read_text())
    assert hashlib.sha256(TARBALL.read_bytes()).hexdigest() == SHA
    ref = OUT / "ref36"
    shutil.rmtree(ref, ignore_errors=True)
    ref.mkdir()
    with tarfile.open(TARBALL) as tf:
        tf.extractall(ref, filter="data")
    src = ref / "heracles-3.5"
    # The unedited archive must give the 3.5 results.
    build.host(src, ref, [])
    assert traces(ref / "probe", suites) == [s["expected"] for s in suites], "3.5 archive does not reproduce suites35"
    ev = src / "engine/eval.c"
    text = ev.read_text()
    assert text.count(OLD) == 1
    ev.write_text(text.replace(OLD, NEW))
    build.host(src, ref, [])
    got = traces(ref / "probe", suites)
    assert got == traces(LAB / "build/v36/x36_egoff/probe", suites), "differs from the verified 3.6 build"
    changed = 0
    for s, g in zip(suites, got):
        changed += sum(a != b for a, b in zip(s["expected"], g))
        s["expected"] = g
    (OUT / "suites.json").write_text(json.dumps(suites) + "\n")
    print(f"reference written: {sum(len(g) for g in got)} searches, {changed} differ from 3.5, all equal x36_egoff")
