"""Reconstruct the exact P20 + P21 union with Python and Git."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/k) for k in ("streams", "filters")]
import restore_streams as quiet
import restore_filters as pawns
from restore_streams import PLAYER, WIDE, digest, inventory, load, parent, trio

RECORDS = HERE/"evidence"
HASH = "b9a9b252e1eb4225c0c5026f952f52e6c904537157d16029c616d6abc523b345"
ARM = "p1-P20-P21"
read = trio.read
PARTS = ((quiet, "joint", "heracles/engine/movegen.c"), (pawns, "split", "heracles/mac/m68k_hot.S"))


def patches(p):
    for module, key, _ in PARTS:
        assert key in read(module, "selection")["qualified"][p]
        assert read(module, "protocol")["parent"] == parent.HASH
        yield trio.verified(module, p+"-"+key+".patch")


def sources(p):
    base = read(parent, p+"-search")["sources"]
    combined = dict(base)
    for module, key, name in PARTS:
        row = read(module, p+"-"+key)["sources"]
        assert row == dict(base, **{name: row[name]}) and row[name] != base[name]
        combined[name] = row[name]
    return combined


def install(p, src, reverse=False):
    for delta in list(patches(p))[::-1 if reverse else 1]:
        trio.apply(delta, src.parent)
    assert inventory(src) == sources(p)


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
    result = load(checked(p+".json"))
    jit = result["jit"]
    assert result["passes"] and load(checked(p+"-decision.json"))["passed"]
    assert jit["player"] == p and jit["arm"] == ARM
    change = checked(p+".patch")
    assert digest(change) == jit["patch"]
    assert change.read_bytes() == b"".join(f.read_bytes() for f in patches(p))
    src, flags = parent.extract(p, "search", root)
    trio.apply(change, root)
    assert flags == jit["mac_flags"] and inventory(src) == sources(p) == result["sources"]
    return src, flags


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 3:
        raise SystemExit("usage: restore_combined.py PLAYER NEW_DIRECTORY")
    src, flags = extract(sys.argv[1], Path(sys.argv[2]).resolve())
    print("Verified sources:", src)
    print("HERACLES_CFLAGS="+repr(" ".join(flags)))
