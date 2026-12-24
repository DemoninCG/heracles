"""Combine pinned child source trees with just Git and the standard library."""
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/k) for k in ("contracts", "tiles")]
import restore_contracts as entry
import restore_tiles as tile
from restore_paths import PLAYER, WIDE, digest, inventory, load

RECORDS = HERE/"evidence"
HASH = "9d8a1da1f8d6c1143697d5dd072487f47fbd3014b26e4f4b5d15e6e90affea5f"


def verified(child, name):
    files = child.RECORDS/"hashes.json"
    assert digest(files) == child.HASH
    path = child.RECORDS/name
    assert digest(path) == load(files)[name]
    return path


def read(child, name):
    return load(verified(child, name+".json"))


def mode(p):
    return "mixed" if p == PLAYER else "lean-mixed"


def apply(delta, root):
    sp.run(["git", "apply", "--no-index", delta.resolve()], cwd=root, check=True,
           env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(root.resolve().parent)))


def join(p, root):
    """Check that both orders realize the exact union of the two manifests."""
    assert __debug__ and p in (PLAYER, WIDE)
    a, b = p+"-joint", p+"-"+mode(p)
    left, right = read(entry, a), read(tile, b)
    assert left["reference"] == right["reference"]
    assert left["passes"] and right["passes"]
    src, flags = tile.extract(p, mode(p), root)
    search = "heracles/engine/search.c"
    target = dict(right["sources"])
    target[search] = left["sources"][search]
    apply(verified(entry, a+".patch"), root)
    assert inventory(src) == target
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        other, mac = entry.extract(p, "joint", Path(tmp)/"src")
        assert flags == mac
        for path in target.keys()-left["sources"].keys():
            (other.parent/path).touch(exist_ok=False)
        apply(verified(tile, b+".patch"), other.parent)
        assert inventory(other) == target
    return src, flags


def extract(p, key, root, records=RECORDS):
    assert __debug__ and p in (PLAYER, WIDE)
    if records == RECORDS:
        assert digest(records/"hashes.json") == HASH
    hashes = load(records/"hashes.json")
    assert digest(records/"selection.json") == hashes["selection.json"]
    assert key in load(records/"selection.json")["qualified"][p]
    file = records/(p+"-"+key+".json")
    assert digest(file) == hashes[file.name]
    r = load(file)
    assert r["passes"] and r["jit"]["player"] == p and r["jit"]["arm"] == "p1-P7-"+key
    src, flags = join(p, root)
    if key != "pair":
        path = records/(p+"-"+key+".patch")
        assert digest(path) == hashes[path.name] == r["jit"]["patch"]
        apply(path, root)
    assert inventory(src) == r["sources"] and flags == r["jit"]["mac_flags"]
    return src, flags


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 4:
        raise SystemExit("usage: restore_compose.py PLAYER KEY NEW_DIRECTORY")
    src, flags = extract(sys.argv[1], sys.argv[2], Path(sys.argv[3]).resolve())
    print("Verified sources:", src)
    print("HERACLES_CFLAGS="+repr(" ".join(flags)))
