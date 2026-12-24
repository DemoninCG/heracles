"""Differential interpreter before measuring a new make/attack join."""
from contextlib import closing
import re
import sys
import time

from pilot import (HERE, PLAYER, WIDE, arm, base, checks, digest, edit,
                   folder, gates, init, lab, load, save)

SYMBOLS = ("is_square_attacked", "unmake_move", "make_move_search", "make_move_fast")
CASES = [(s, 2) for s in checks.CASES] + [
    ("4k3/8/8/r4pPK/8/8/8/8 w - f6 0 1", 2),   # EP opens rook
    ("k7/2N5/8/5pP1/8/8/8/7K w - f6 0 1", 1),  # pre-existing knight check
    ("7k/8/5N2/8/8/8/8/K6R w - - 0 1", 1),      # pre-existing rook check
    ("4k3/8/8/8/4N3/8/8/4R2K w - - 0 1", 2),   # discovered attack
    ("4r1k1/8/8/8/8/8/4R3/4K3 w - - 0 1", 2),  # pin
    ("8/8/8/8/8/4k3/8/4K3 w - - 0 1", 2),      # king only/adjacent
    ("4k3/8/8/8/1b6/8/4r3/4K3 w - - 0 1", 2),  # double check
    ("3k4/8/8/8/8/8/1p6/R3K3 b - - 0 1", 2),   # black promotion captures
]


def copy_original(text):
    """Independent code for tests only. Include both entries of shared make."""
    old = "\n\t.text\n\t.align 2\n"
    for first, last in ((SYMBOLS[0], SYMBOLS[0]), (SYMBOLS[1], SYMBOLS[1]), (SYMBOLS[2], SYMBOLS[3])):
        start = text.index("\t.globl\t"+first+"\n")
        finish = text.index("\n", text.index("\t.size\t"+last+",", start))
        old += text[start:finish]+"\n"
    for s in SYMBOLS:
        old = re.sub(r"\b"+s+r"\b", "original_"+s, old)
    return re.sub(r"\.(isa_|mm_|um_|Lno_)", r".original_\1", old)


def diagnostic(src, install):
    hot = src/"mac/m68k_hot.S"
    old = copy_original(hot.read_text())
    install(src)
    with hot.open("a") as stream:
        stream.write(old)
    checks.test_disk(src, "entries")
    edit(src/"engine/search.c", (checks.HERE/"entries.c").read_text(), (HERE/"compare.c").read_text())
    p = src/"mac/main_mac.c"
    p.write_text(p.read_text().replace("check_entries(", "check_lasso("))


def check_copies(player, key, test):
    """Verify both sides of a differential test against the production disks."""
    current = {s: checks.normalized(test, s) for s in SYMBOLS}
    assert current == {s: checks.normalized(folder(player, key), s) for s in SYMBOLS}
    for s in SYMBOLS:
        orig = checks.normalized(test, "original_"+s)
        for ref in orig["refs"]:
            ref[1] = ref[1].removeprefix("original_")
        assert orig == checks.normalized(folder(player, "base"), s), s
    return current


def compare(player, key, install, *, tag="-test", setup=None):
    test = folder(player, key+tag)
    data = lab.build(player, arm(key+tag), setup or (lambda src: diagnostic(src, install)))
    current = check_copies(player, key, test)
    rows = []
    flags = 0
    with closing(lab.bench.guest.HeraclesMacWorker(str(test/"mac.dsk"), core="interp")) as w:
        for fen, depth in CASES:
            w.set_fen(fen)
            n, _, _ = w.perft(depth)
            assert n & 0xffffff, fen
            flags |= n >> 24
            rows.append([fen, depth, n & 0xffffff, n >> 24])
    assert flags == 255, flags
    print(player, key, "interpreter pairs", sum(x[2] for x in rows), flush=True)
    return dict(build=data, signatures=current, tests=rows, source=digest(HERE/"compare.c"))


def run(player, key, install):
    path = folder(player, key)
    start = time.monotonic()
    entry = lab.build(player, arm(key), install)
    _, panel = base(player)
    assert entry["uci"] == panel["build"]["uci"]
    summary = path/"measured.json"
    if summary.exists():
        record = load(summary)
        assert record["panel"]["build"] == entry
        assert record["check"]["source"] == digest(HERE/"compare.c")
        return record
    t1 = time.monotonic()
    verified = compare(player, key, install)
    t2 = time.monotonic()
    trial = lab.screen(player, arm(key), install)
    t3 = time.monotonic()
    diff = panel["ticks"]-trial["ticks"]
    record = dict(check=verified, panel=trial, saved=diff, advances=gates.wins(trial, panel),
                  seconds=dict(build=t1-start, diagnostic=t2-t1, screen=t3-t2))
    save(summary, record)
    print("saved ticks", diff, record["advances"], record["seconds"], flush=True)
    return record


if __name__ == "__main__":
    from join import installer
    init()
    player = {"64": PLAYER, "112": WIDE}[sys.argv[1]]
    for key in sys.argv[2:]:
        run(player, key, installer(key))
