"""Independent entry checks with dirty registers and active fast-play slots."""
import sys

from pilot import HERE, PLAYER, WIDE, digest, edit, folder, init, load
from decide import EXTRA, extra, locked
from guest_lasso import compare, run
from join import installer


def instrument(src, key):
    installer(key)(src)
    with (src/"mac/m68k_hot.S").open("a") as f:
        f.write("\n"+(HERE/"abi.S").read_text())


def install_test(src, key):
    from guest_lasso import diagnostic
    diagnostic(src, lambda root: instrument(root, key))
    file = src/"engine/search.c"
    old = (HERE/"compare.c").read_text()
    text = """
extern int abi_search(Board *, HMove, Undo *, int);
extern int abi_fast(Board *, HMove, Undo *, int);
extern int abi_undo(Board *, const Undo *);
""" + old
    text = text.replace("mode == 0 ? ply", "mode != 2 ? ply").replace("if (!mode)", "if (mode != 2)")
    text = text.replace("if (mode == 1)", "if (mode != 0)")
    text = text.replace("m, &u, 1);", "m, &u, mode == 2 ? 1 : chk);")
    text = text.replace("m, &v, 1);", "m, &v, mode == 2 ? 1 : chk);")
    text = text.replace("mode ? 1 : depth", "mode == 2 ? 1 : depth")
    text = text.replace("a = make_move_fast(", "a = abi_fast(")
    text = text.replace("a = make_move_search(", "a = abi_search(")
    text = text.replace("        unmake_move(b, &u);", "        if (abi_undo(b, &u)) return 0;")
    assert all(text.count(x+"(") == 2 for x in ("abi_fast", "abi_search", "abi_undo"))
    edit(file, old, text)


def check(player, key):
    trial = run(player, key, installer(key))
    path = folder(player, key)
    output = path/"abi.json"
    if output.exists():
        row = load(output)
        assert row["wrapper"] == digest(HERE/"abi.S")
        assert row["signatures"] == trial["check"]["signatures"]
        return row
    # Only the diagnostic name changes. Compare against the actual timed disk.
    row = compare(player, key, installer(key), tag="-abi", setup=lambda src: install_test(src, key))
    row["wrapper"] = digest(HERE/"abi.S")
    row["extras"] = extra(player, key, {"check": row}, tag="-abi")
    assert list(row["extras"]) == EXTRA
    assert row["signatures"] == trial["check"]["signatures"]
    row["pairs"] = sum(s[2] for s in row["tests"])+sum(n & 0xffffff for n in row["extras"].values())
    assert row["pairs"] > 5613
    locked(output, row)
    print(player, key, row["pairs"], "canary pairs", flush=True)
    return row


if __name__ == "__main__":
    init()
    for key in sys.argv[2:]:
        check({"64": PLAYER, "112": WIDE}[sys.argv[1]], key)
