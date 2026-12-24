"""Extract a qualified P11 variant with Python and Git."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"returns"))
from restore_exit import PLAYER, WIDE, apply, digest, inventory, load, ports

RECORDS = HERE/"evidence"
HASH = "af845c181eaaa1dcaf99a584f44e3c9692f1c0b6ada96bc1d2fd3316c44f8c90"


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
    report = load(checked(name+".json"))
    patch = checked(name+".patch")
    jit = report["jit"]
    assert report["passes"] and jit["player"] == p and jit["arm"] == "p1-P11-"+k
    assert load(checked(name+"-decision.json"))["passed"] and jit["patch"] == digest(patch)
    src, flags = ports.extract(p, "three", root)
    apply(patch, root)
    assert inventory(src) == report["sources"] and flags == jit["mac_flags"]
    return src, flags


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 4:
        raise SystemExit("usage: restore_virtual.py PLAYER KEY NEW_DIRECTORY")
    src, flags = extract(sys.argv[1], sys.argv[2], Path(sys.argv[3]).resolve())
    print("Verified sources:", src)
    print("HERACLES_CFLAGS="+repr(" ".join(flags)))
