"""Apply a verified P2a delta on top of the exact Lasso integration tree."""
import os
from pathlib import Path
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"lasso"))
from restore_lasso import PLAYER, WIDE, digest, extract as original, inventory, load

RECORDS = HERE/"evidence"
HASH = "683e72d762d32729962a95e2187ec3451f7c99aaa1e60ecc8b29647bbd4891e0"
TARGETS = ("dual", "local")


def extract(player, target, root, records=RECORDS):
    assert __debug__ and player in (PLAYER, WIDE) and target in TARGETS
    if records == RECORDS:
        assert digest(records/"hashes.json") == HASH
    hashes = load(records/"hashes.json")
    name = player+"-"+target
    data, delta = records/(name+".json"), records/(name+".patch")
    assert all(digest(p) == hashes[p.name] for p in (data, delta))
    report = load(data)
    jit = report["jit"]
    assert report["passes"] and jit["player"] == player and jit["arm"] == "p1-P2-"+target
    assert jit["patch"] == digest(delta)
    src, flags = original(player, "joint-compact", root)
    sp.run(["git", "apply", "--no-index", delta.resolve()], cwd=root,
           env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(root.resolve().parent)), check=True)
    assert inventory(src) == report["sources"] and flags == jit["mac_flags"]
    return src, flags


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 4 or sys.argv[1] not in (PLAYER, WIDE) or sys.argv[2] not in TARGETS:
        raise SystemExit("usage: restore_paths.py PLAYER dual|local NEW_DIRECTORY")
    src, flags = extract(sys.argv[1], sys.argv[2], Path(sys.argv[3]).resolve())
    print("Verified sources:", src)
    print("HERACLES_CFLAGS="+repr(" ".join(flags)))
