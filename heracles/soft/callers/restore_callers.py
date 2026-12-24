"""Restore a certified per-caller choice using the standard library and Git."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/n) for n in ("compose", "ports")]
import restore_compose as trio
import restore_ports as ports
from restore_compose import PLAYER, WIDE, digest, inventory, load, read

RECORDS = HERE/"evidence"
HASH = "503a3d3f4308f874565d0e8902cdaa345418c6aa4e5f20022dae6f240f2042c9"


def extract(p, key, root, records=RECORDS):
    assert __debug__ and p in (PLAYER, WIDE)
    if records == RECORDS:
        assert digest(records/"hashes.json") == HASH
    hashes = load(records/"hashes.json")
    def checked(file):
        path = records/file
        assert digest(path) == hashes[file]
        return path
    assert key in load(checked("selection.json"))["qualified"][p]
    name = p+"-"+key
    report = load(checked(name+".json"))
    delta = checked(name+".patch")
    jit = report["jit"]
    assert report["passes"] and jit["player"] == p and jit["arm"] == "p1-P9-"+key
    assert jit["patch"] == digest(delta)
    src, flags = trio.extract(p, "trio", root)
    trio.apply(delta, root)
    assert inventory(src) == report["sources"] and jit["mac_flags"] == flags
    return src, flags


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 4:
        raise SystemExit("usage: restore_callers.py PLAYER KEY NEW_DIRECTORY")
    src, flags = extract(sys.argv[1], sys.argv[2], Path(sys.argv[3]).resolve())
    print("Verified sources:", src)
    print("HERACLES_CFLAGS="+repr(" ".join(flags)))
