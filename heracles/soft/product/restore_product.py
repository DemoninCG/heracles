"""Extract an independently qualified P13a source union."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/k) for k in ("callers", "returns", "virtual")]
import restore_callers as callers
import restore_exit as exits
import restore_virtual as virtual
from restore_callers import PLAYER, WIDE, digest, inventory, load, ports, read, trio

RECORDS = HERE/"evidence"
HASH = "0753488fbf7475dad4fef3091752d056e8b5831992ddb8aff8762567ba0932c6"


def siblings(p):
    return ((exits, p+"-route"), (virtual, p+"-virtual"))


def merge(p, root, reverse=False):
    src, flags = callers.extract(p, "77", root)
    for module, name in siblings(p)[::-1 if reverse else 1]:
        assert name[len(p)+1:] in read(module, "selection")["qualified"][p]
        trio.apply(trio.verified(module, name+".patch"), root)
    return src, flags


def extract(p, root, records=RECORDS):
    assert __debug__ and p in (PLAYER, WIDE)
    if records == RECORDS:
        assert digest(records/"hashes.json") == HASH
    files = load(records/"hashes.json")
    def checked(name):
        path = records/name
        assert digest(path) == files[name]
        return path
    assert p in load(checked("selection.json"))["qualified"]
    full = load(checked(p+".json"))
    assert full["passes"] and load(checked(p+"-decision.json"))["passed"]
    assert full["jit"]["player"] == p and full["jit"]["arm"] == "p1-P13-rv"
    assert full["jit"]["patch"] == digest(checked(p+".patch"))
    src, flags = merge(p, root)
    assert full["sources"] == inventory(src) and flags == full["jit"]["mac_flags"]
    return src, flags


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 3:
        raise SystemExit("usage: restore_product.py PLAYER NEW_DIRECTORY")
    src, flags = extract(sys.argv[1], Path(sys.argv[2]).resolve())
    print("Verified sources:", src)
    print("HERACLES_CFLAGS="+repr(" ".join(flags)))
