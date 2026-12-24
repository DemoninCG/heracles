"""Extract one qualified P10 tree from pinned sources using Python and Git."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/k) for k in ("ports", "compose")]
from restore_compose import PLAYER, WIDE, apply, digest, inventory, load
import restore_ports as ports

RECORDS = HERE/"evidence"
HASH = "def6c5f91194b0d82a229fba8b57af409ef028e8377c8e0188fd24d43c124413"


def extract(p, k, root, records=RECORDS):
    assert __debug__ and p in (PLAYER, WIDE)
    if records == RECORDS:
        assert digest(records/"hashes.json") == HASH
    hashes = load(records/"hashes.json")
    def checked(name):
        file = records/name
        assert digest(file) == hashes[name]
        return file
    assert k in load(checked("selection.json"))["qualified"][p]
    name = p+"-"+k
    patch = checked(name+".patch")
    full = load(checked(name+".json"))
    jit = full["jit"]
    assert full["passes"] and jit["arm"] == "p1-P10-"+k and jit["player"] == p
    assert load(checked(name+"-decision.json"))["passed"] and digest(patch) == jit["patch"]
    src, flags = ports.extract(p, "three", root)
    apply(patch, root)
    assert inventory(src) == full["sources"] and flags == jit["mac_flags"]
    return src, flags


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 4:
        raise SystemExit("usage: restore_exit.py PLAYER KEY NEW_DIRECTORY")
    src, flags = extract(sys.argv[1], sys.argv[2], Path(sys.argv[3]).resolve())
    print("Verified sources:", src)
    print("HERACLES_CFLAGS="+repr(" ".join(flags)))
