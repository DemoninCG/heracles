"""Extract the exact L1 or L1+L2 integration source with Git and stdlib."""
import os
from pathlib import Path
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"next"))
from restore_next import PLAYER, WIDE, digest, extract as original, inventory, load

RECORDS = HERE/"evidence"
HASH = "b34ee2b0bb180e9bd412b0c4a5468218c9807fb3fd1fbca43e952703df361095"
TARGETS = ("alloc", "repair", "alloc-shared", "joint-compact")


def extract(player, key, root, records=RECORDS):
    assert player in (PLAYER, WIDE) and key in TARGETS
    if records == RECORDS:
        assert digest(records/"hashes.json") == HASH
    hashes = load(records/"hashes.json")
    name = player+"-"+key
    data, delta = records/(name+".json"), records/(name+".patch")
    assert all(digest(p) == hashes[p.name] for p in (data, delta))
    report = load(data)
    jit = report["jit"]
    assert report["passes"] and jit["player"] == player and jit["arm"] == "p1-L1-"+key
    assert jit["patch"] == digest(delta)
    src, flags = original(player, "p1-joined", root)
    sp.run(["git", "apply", "--no-index", delta.resolve()], cwd=root,
           env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(root.resolve().parent)), check=True)
    assert inventory(src) == report["sources"] and flags == jit["mac_flags"]
    return src, flags


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 4 or sys.argv[1] not in (PLAYER, WIDE) or sys.argv[2] not in TARGETS:
        raise SystemExit("usage: restore_lasso.py PLAYER alloc|repair|alloc-shared|joint-compact EMPTY_DIRECTORY")
    src, flags = extract(sys.argv[1], sys.argv[2], Path(sys.argv[3]).resolve())
    print("Verified sources:", src)
    print("HERACLES_CFLAGS="+repr(" ".join(flags)))
