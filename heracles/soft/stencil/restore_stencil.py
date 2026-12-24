"""Extract one qualified P19 player with the Python standard library and Git."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"product"))
import restore_product as parent
from restore_product import PLAYER, WIDE, digest, inventory, load, trio

RECORDS = HERE/"evidence"
HASH = "0edfdc0c377c396104e9451b697126ce98c9e7df8cf1b0e59e6819559c2e6563"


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
    name = p+"-"+k
    r = load(checked(name+".json"))
    assert r["passes"] and load(checked(name+"-decision.json"))["passed"]
    assert r["jit"]["player"] == p and r["jit"]["arm"] == "p1-P19-"+k
    delta = checked(name+".patch")
    assert r["jit"]["patch"] == digest(delta)
    src, flags = parent.extract(p, root)
    trio.apply(delta, root)
    assert inventory(src) == r["sources"] and r["jit"]["mac_flags"] == flags
    return src, flags


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 4:
        raise SystemExit("usage: restore_stencil.py PLAYER KEY NEW_DIRECTORY")
    src, flags = extract(sys.argv[1], sys.argv[2], Path(sys.argv[3]).resolve())
    print("Verified sources:", src)
    print("HERACLES_CFLAGS="+repr(" ".join(flags)))
