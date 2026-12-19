"""Emit the large data and assembly blocks from the accepted D63 disk sources.

Run once on clean be3baf4 before the small manual ports (search, TT, boot).
No discovery imports or generated files are required to build the resulting tree.
"""
import json
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1]
sys.path[:0] = [str(HERE.parent), str(LAB / "trials")]
from build import digest, OUT
from integer import arrays, decode, lut
from joint_build import shuffle


def fe(text, d):
    cols = json.loads((HERE.parent / "pilot/joint/J.json").read_text())["columns"]
    assert sorted(cols) == list(range(48))
    a = arrays(text)
    # No AD weights or bends. Both views, all eight output buckets.
    moved = dict(NNUE_L0_COMP=shuffle(a["NNUE_L0_COMP"], a["NNUE_HUFF_BLCNT"], cols),
                 NNUE_B0=a["NNUE_B0"][cols],
                 NNUE_W1=a["NNUE_W1"].reshape(8, 2, 48)[:, :, cols].ravel())
    for key, row in moved.items():
        data = ",\n".join("    " + ", ".join(map(str, row[i:i+16])) for i in range(0, len(row), 16))
        text, count = re.subn(key + r"\[\d+\]\s*=\s*\{[^}]*\}",
                              f"{key}[{len(row)}] = {{\n{data}\n}}", text)
        assert count == 1
    b = arrays(text)
    assert b.keys() == a.keys()
    inv = np.argsort(cols)
    np.testing.assert_array_equal(decode(b)[:, inv], decode(a))
    np.testing.assert_array_equal(decode(b), decode(arrays(d)))
    np.testing.assert_array_equal(b["NNUE_B0"][inv], a["NNUE_B0"])
    np.testing.assert_array_equal(b["NNUE_B1"], a["NNUE_B1"])
    np.testing.assert_array_equal(lut(b).reshape(8, 2, 48, 128)[:, :, inv], lut(a).reshape(8, 2, 48, 128))
    return "/* Release FE; D32-J lane permutation, both perspectives. */\n" + text


def lines(text, a, b=None):
    return "".join(text.splitlines(keepends=True)[a-1:b])


def hot(s, d):
    # Only the deltas that compose with the release. Keep its eval cache,
    # en passant, history and halfmove logic. No separate guest LVA caller.
    assert len(s.splitlines()) == 2473 and len(d.splitlines()) == 4763
    q = lines(s, 1, 502) + lines(s, 630, 1211)
    q += "\t| D32-J: 24 lane-pair programs, shared by both views.\n"
    q += lines(d, 1435, 2455) + lines(s, 1265, 1512) + lines(d, 2755, 3684)
    # D16 puts the side XOR in the off-board twin of each origin.
    move = lines(d, 3685, 4379)
    move = re.sub(r"#ifdef TT_TRAIL\n.*?#endif\n", "", move, flags=re.S)
    move = re.sub(r"\tbcc.s\t.mm_hm_ok\n.*?.mm_hm_ok:\n", "", move, flags=re.S)
    move = re.sub(r"\.mm_legal:\n.*?\.mm_ep_done:\n", ".mm_legal:\n", move, flags=re.S)
    assert "record_ep_history" not in move and ".mm_hm_ok" not in move
    q += move + lines(d, 4380, 4394)
    see = lines(d, 4397, 4585)
    see = re.sub(r"#if !BALANCE_DEFER\n.*?#endif\n", "", see, flags=re.S)
    see = re.sub(r"#else\n.*?#endif\n", "", see, flags=re.S)
    see = re.sub(r"^#.*\n", "", see, flags=re.M)
    assert "moveq\t#6, %d6" in see and ".Lprices:" in see
    return q + see


def main(tree):
    prev, src = OUT / "S/heracles", OUT / "d63-D/heracles"
    manifest = src.parent / "manifest.json"
    assert digest(manifest) == "fa592ea7f99e926cca09f70a888f70d391f15c8e4d1658ed3301f3b2dbe0e38b"
    for f, h in json.loads(manifest.read_text())["source"].items():
        assert digest(src.parent / f) == h
    files = ["engine/nnue_data.h", "mac/m68k_hot.S", "engine/nnue.c", "engine/book_data.h",
             "engine/book.c", "engine/board.c"]
    for name in files:
        assert digest(tree/name) == digest(prev/name), name
    n, a, c, h, b, board = files
    get = lambda name: (src / name).read_text()
    old = lambda name: (prev / name).read_text()
    boot = lines(get(c), 803).replace("4u*EDGE_WORDS + 131072u", "4u*EDGE_WORDS")
    boot = boot.replace("    memset(root+EDGE_WORDS,0,131072u);\n", "")
    boot = boot.replace("#define EDGE_MASK 63\n#define EDGE_INVERSE 1\n", "")
    boot = boot.replace("#if EDGE_MASK\n", "").replace("\n#endif\n\nvoid init_edges", "\n\nvoid init_edges")
    boot = boot.replace("edge_bank = root;\n#endif", "edge_bank = root;")
    book = get(b).replace("legacy_book_tag(h32)", "b->hash_hi")
    tag = """/* Release draws each feature's tag immediately after its low key.
 * Xorshift is XOR-linear, so reconstruct the stored tags at unpack time. */
static uint16_t legacy_book_tag(uint32_t h)
{
    h ^= h << 13;
    h ^= h >> 17;
    h ^= h << 5;
    return (uint16_t)h;
}

"""
    book = book.replace("#ifdef BOOK_FOREST\n", "#ifdef BOOK_FOREST\n" + tag, 1)
    boardtext = old(board).replace("static int tables_ready", lines(get(board), 94, 97) + "static int tables_ready")
    boardtext = boardtext.replace("    eval_init_tables();", lines(get(board), 188, 215) + "    eval_init_tables();")
    out = {n: fe(old(n), get(n)), a: hot(old(a), get(a)), c: old(c) + boot,
           h: get(h), b: book, board: boardtext}
    for name, data in out.items():
        (tree / name).write_text(data.rstrip() + "\n")
        print(name, digest(tree / name))


if __name__ == "__main__":
    assert __debug__ and len(sys.argv) == 2
    main(Path(sys.argv[1]) / "heracles")
