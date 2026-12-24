"""Extract only a P22 player that passed both comparisons with P19."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"stencil"))
import restore_stencil as parent
from restore_stencil import PLAYER, WIDE, digest, inventory, load, trio

RECORDS = HERE/"evidence"
HASH = "a797215c2bc054da97058c81e6f89bc9ed75c798c040192a952be635ba85c99e"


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
    assert load(checked("protocol.json"))["parent"] == parent.HASH
    name = p+"-"+k
    result = load(checked(name+".json"))
    jit = result["jit"]
    assert result["passes"] and load(checked(name+"-decision.json"))["passed"]
    assert (jit["player"], jit["arm"]) == (p, "p1-P22-"+k)
    delta = checked(name+".patch")
    assert digest(delta) == jit["patch"]
    src, flags = parent.extract(p, "search", root)
    trio.apply(delta, root)
    assert inventory(src) == result["sources"] and flags == jit["mac_flags"]
    return src, flags


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 4:
        raise SystemExit("usage: restore_yields.py PLAYER KEY NEW_DIRECTORY")
    src, flags = extract(sys.argv[1], sys.argv[2], Path(sys.argv[3]).resolve())
    print("Verified sources:", src)
    print("HERACLES_CFLAGS="+repr(" ".join(flags)))
