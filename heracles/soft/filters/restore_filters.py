"""Reconstruct one P21 qualifier from sealed sources. Only Python and Git are needed."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"stencil"))
import restore_stencil as parent
from restore_stencil import PLAYER, WIDE, digest, inventory, load, trio

RECORDS = HERE/"evidence"
HASH = "dd98c1cb2e0a283e802c6d273ad227a946f03bbf1b3c9d0efe62d681d01e754e"


def extract(p, k, root, records=RECORDS):
    assert __debug__ and p in (PLAYER, WIDE)
    if records == RECORDS:
        assert digest(records/"hashes.json") == HASH
    files = load(records/"hashes.json")

    def checked(name):
        path = records/name
        assert digest(path) == files[name]
        return path

    assert k in load(checked("selection.json"))["qualified"][p]
    protocol = load(checked("protocol.json"))
    assert protocol["parent"] == parent.HASH
    name = p+"-"+k
    result = load(checked(name+".json"))
    assert result["passes"] and load(checked(name+"-decision.json"))["passed"]
    jit = result["jit"]
    assert jit["player"] == p and jit["arm"] == "p1-P21-"+k
    delta = checked(name+".patch")
    assert jit["patch"] == digest(delta)
    src, flags = parent.extract(p, protocol["key"], root)
    trio.apply(delta, root)
    assert inventory(src) == result["sources"] and jit["mac_flags"] == flags
    return src, flags


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 4:
        raise SystemExit("usage: restore_filters.py PLAYER KEY NEW_DIRECTORY")
    src, flags = extract(sys.argv[1], sys.argv[2], Path(sys.argv[3]).resolve())
    print("Verified sources:", src)
    print("HERACLES_CFLAGS="+repr(" ".join(flags)))
