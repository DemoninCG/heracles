"""Recreate a qualified P8 port from the two declared parents, with Python + Git."""
import os
from pathlib import Path
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"regions"))
import restore_regions as stage
from restore_paths import PLAYER, WIDE, digest, inventory, load

RECORDS = HERE/"evidence"
HASH = "76da1b0a0867b7c3458ec20e5788b6255e8bcee5d7a20071b3f127e96e6d15da"


def extract(p, key, root, records=RECORDS):
    assert __debug__ and p in (PLAYER, WIDE)
    if records == RECORDS:
        assert digest(records/"hashes.json") == HASH
    hashes = load(records/"hashes.json")
    def checked(name):
        path = records/name
        assert digest(path) == hashes[name]
        return path
    assert key in load(checked("selection.json"))["qualified"][p]
    name = p+"-"+key
    trial = load(checked(name+".json"))
    report = trial["result"]
    jit = report["jit"]
    assert trial["passed"] and report["passes"] and jit["player"] == p and jit["arm"] == "p1-P8-"+key
    patch = checked(name+".patch")
    assert digest(patch) == jit["patch"]
    if p == PLAYER:
        src, mac = stage.parent(p, "local", root)
    else:
        src, mac = stage.extract(p, "lean", root)
    sp.run(["git", "apply", "--no-index", "--whitespace=nowarn", patch.resolve()], cwd=root,
           env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(root.resolve().parent)), check=True)
    assert inventory(src) == report["sources"] and mac == jit["mac_flags"]
    return src, mac


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 4:
        raise SystemExit("usage: restore_ports.py PLAYER KEY NEW_DIRECTORY")
    src, flags = extract(sys.argv[1], sys.argv[2], Path(sys.argv[3]).resolve())
    print("Verified sources:", src)
    print("HERACLES_CFLAGS="+repr(" ".join(flags)))
