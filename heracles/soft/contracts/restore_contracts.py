"""Reconstruct an independently qualified P3 tree with just Git and Python."""
import os
from pathlib import Path
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"paths"))
from restore_paths import PLAYER, WIDE, digest, extract as previous, inventory, load

RECORDS = HERE/"evidence"
HASH = "bf826c90b65d2bc9231c809184c185c383a634a494dd243d23d66bcfb8521840"


def extract(player, key, root, records=RECORDS):
    assert __debug__ and player in (PLAYER, WIDE)
    if records == RECORDS:
        assert digest(records/"hashes.json") == HASH
    hashes = load(records/"hashes.json")
    assert digest(records/"selection.json") == hashes["selection.json"]
    assert key in load(records/"selection.json")["qualified"][player]
    name = player+"-"+key
    report = records/(name+".json")
    delta = records/(name+".patch")
    assert all(digest(p) == hashes[p.name] for p in (report, delta))
    data = load(report)
    jit = data["jit"]
    assert data["passes"] and jit["player"] == player and jit["arm"] == "p1-P3-"+key
    assert jit["patch"] == digest(delta)
    src, flags = previous(player, "local", root)
    sp.run(["git", "apply", "--no-index", delta.resolve()], cwd=root,
           env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(root.resolve().parent)), check=True)
    assert inventory(src) == data["sources"] and jit["mac_flags"] == flags
    return src, flags


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 4 or sys.argv[1] not in (PLAYER, WIDE):
        raise SystemExit("usage: restore_contracts.py PLAYER KEY NEW_DIRECTORY")
    src, flags = extract(sys.argv[1], sys.argv[2], Path(sys.argv[3]).resolve())
    print("Verified sources:", src)
    print("HERACLES_CFLAGS="+repr(" ".join(flags)))
