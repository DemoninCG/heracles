"""Exercise the linked kernels on a separate no-book interpreter disk."""
from contextlib import closing
import hashlib
import subprocess as sp
import sys

from lab_next import HERE, OUT, PLAYER, WIDE, bench, binary, build, digest, directory, edit, init, load, save


def test_disk(src, tag):
    # No changes to the production target or to the tables. The disk only
    # substitutes a test for perft; give it the opening book's space.
    book = src/"engine/book.c"
    edit(book, book.read_text(), """#include "book.h"
void book_seed(uint32_t seed) { (void)seed; }
void book_set_mode(int mode) { (void)mode; }
int book_get_mode(void) { return BOOK_MODE_OFF; }
HMove book_probe_mode(Board *b, int mode) { (void)b; (void)mode; return MV_NONE; }
HMove book_probe(Board *b) { (void)b; return MV_NONE; }
uint32_t book_entry_count(void) { return 0; }
""")
    p = src/"engine/search.c"
    p.write_text(p.read_text()+"\n"+(HERE/(tag+".c")).read_text())
    edit(src/"mac/main_mac.c", "        uint64_t nodes = perft(&g_board, (int)g_mailbox.arg_depth);",
         f"""        extern uint64_t check_{tag}(Board *, int);
        uint64_t nodes = check_{tag}(&g_board, (int)g_mailbox.arg_depth);""")


def normalized(folder, symbol):
    pc, raw = binary(folder, symbol)
    buf = bytearray(raw)
    elf = folder/"heracles/build/cmake/Heracles.code.bin.gdb"
    refs = []
    reloc = sp.check_output(["readelf", "-Wr", elf], text=True)
    for line in reloc.split("'.rela.code00002'")[1].split("\n\n")[0].splitlines()[2:]:
        addr, _, kind, value, key, sign, addend = line.split()
        i = int(addr, 16)-pc
        if 0 <= i < len(raw):
            assert sign == "+"
            target = int(value, 16)+int(addend, 16)
            if kind == "R_68K_PC16":
                assert int.from_bytes(raw[i:i+2], "big", signed=True) == target-pc-i
                # Keep relative offsets, which must also match byte for byte.
                refs.append([i, key, kind, addend])
            else:
                assert kind == "R_68K_32" and int.from_bytes(raw[i:i+4], "big") == target
                refs.append([i, key] if not int(addend, 16) else [i, key, kind, addend])
                buf[i:i+4] = bytes(4)
    return dict(size=len(buf), refs=refs, code=hashlib.sha256(buf).hexdigest())


def expected_tables(joined):
    if not joined:
        return {}
    pair, to = bytearray(), bytearray()
    for i in range(128):
        a, victim = divmod(i, 8)
        pair += (256*victim-8*(a % 8)).to_bytes(2, "big", signed=True)
        pair += (2*(512*a+victim)).to_bytes(2, "big")
        rank, file = divmod(i, 16)
        to += (16*(8*rank+file) if file < 8 else 0).to_bytes(2, "big")
    return {"n1_pair": pair, "n1_to": to}


def installed_state(folder, joined):
    """Verify the actual initialized arrays and the relocated history base."""
    elf = folder/"heracles/build/cmake/Heracles.code.bin.gdb"
    symbols = {f[3]: (int(f[0], 16), int(f[1], 16))
               for l in sp.check_output(["nm", "-Sn", elf], text=True).splitlines()
               if len(f := l.split()) == 4}
    cache = symbols["g_eval_tt"][1]
    assert cache == 256*1024
    tables = expected_tables(joined)
    result = dict(eval_bytes=cache)
    if tables:
        with closing(bench.guest.HeraclesMacWorker(str(folder/"mac.dsk"))) as w:
            w.new_game()
            base = w.mb_addr-symbols["g_mailbox"][0]
            for key, expected in tables.items():
                address, size = symbols[key]
                assert size == len(expected)
                raw = w._peek_bytes(base+address, size)
                assert raw == expected
                result[key] = hashlib.sha256(raw).hexdigest()
            # Count back from the end of SearchCtx through both buffers,
            # 18 bytes of root fields, three 64-word stacks and cap_hist.
            start, size = symbols["g_ctx"]
            offset = size-2*32768-18-3*128-16384
            ptr = int.from_bytes(w._peek_bytes(base+symbols["n1_history"][0], 4), "big")
            assert ptr == base+start+offset
            result["history_offset"] = offset
    return result


CASES = [
    "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "r2k3r/ppp1pppp/8/8/8/8/PPP1PPPP/R3K2R b - - 0 1",
    "r3k2r/1P6/8/3pP3/8/8/6p1/R2K3R w - d6 0 1",
]


def views(prefix=""):
    import neural
    blocks = load(OUT/"blocks.json")
    trial = blocks["menu"][blocks["choice"]]

    def install(src):
        neural.install(src, trial)
        test_disk(src, "views")

    disk = build(WIDE, prefix+"views32", install)
    folder = directory(WIDE, prefix+"views32")
    signatures = {s: normalized(folder, s) for s in ("n1_sync", "eval_position")}
    assert signatures == {s: normalized(directory(WIDE, "batch"), s) for s in signatures}
    results = {}
    with closing(bench.guest.HeraclesMacWorker(str(folder/"mac.dsk"), core="interp")) as w:
        for fen in CASES:
            w.set_fen(fen)
            n, _, _ = w.perft(2)
            assert n > 0, fen
            results[fen] = [n & 4095, (n >> 12) & 511, n >> 21]
            print(fen, results[fen], flush=True)
    totals = list(map(sum, zip(*results.values())))
    assert all(totals)
    if prefix:
        assert results == load(OUT/"views.json")["cases"]
    save(OUT/(prefix+"views.json"), dict(build=disk, source=digest(HERE/"views.c"),
                                        signatures=signatures, cases=results, totals=totals))


def entries():
    import generate

    def install(src):
        generate.install(src, load(OUT/"reduce.json"))
        test_disk(src, "entries")

    disk = build(PLAYER, "entries", install)
    folder = directory(PLAYER, "entries")
    # The Q tail jump and BSR to the scoring loop are relative branches.
    signatures = {s: normalized(folder, s) for s in ("n1_gen", "movegen_tactical_q", "n1_score")}
    assert signatures == {s: normalized(directory(PLAYER, "joined"), s) for s in signatures}
    results = {}
    with closing(bench.guest.HeraclesMacWorker(str(folder/"mac.dsk"), core="interp")) as w:
        for fen in CASES:
            w.set_fen(fen)
            n, _, _ = w.perft(1)
            assert n, fen
            results[fen] = [(n >> i) & 1023 for i in (0, 10, 20)]
    totals = list(map(sum, zip(*results.values())))
    assert all(totals)
    print("empty, single, multiple:", totals)
    save(OUT/"entries.json", dict(build=disk, source=digest(HERE/"entries.c"), signatures=signatures,
                                 cases=results, totals=totals))


def picks():
    import generate

    def install(src):
        generate.install(src, load(OUT/"reduce.json"), prototype=True)
        test_disk(src, "picks")
        with (src/"mac/m68k_hot.S").open("a") as f:
            f.write("""
	.text
	.align 2
	.globl n1_invoke
n1_invoke:
	movem.l %d2-%d7/%a2-%a6,-(%sp)
	move.l 48(%sp),%a1
	lea 64(%a1),%a1
	move.l 52(%sp),%a0
	move.l 56(%sp),%d0
	move.w 62(%sp),%d4
	jsr n1_score
	movem.l (%sp)+,%d2-%d7/%a2-%a6
	rts
""")

    disk = build(PLAYER, "picks", install)
    folder = directory(PLAYER, "picks")
    sig = normalized(folder, "n1_score")
    assert sig == normalized(directory(PLAYER, "grown"), "n1_score")
    with closing(bench.guest.HeraclesMacWorker(str(folder/"mac.dsk"), core="interp")) as w:
        n, _, _ = w.perft(1)
        assert n == 128+4*256, n
    save(OUT/"picks.json", dict(build=disk, source=digest(HERE/"picks.c"), signature=sig, lists=n))
    print(sig, n)


if __name__ == "__main__":
    init()
    if sys.argv[1:] == ["views"]:
        views()
    elif sys.argv[1:] == ["p1-views"]:
        views("p1-")
    elif sys.argv[1:] == ["entries"]:
        entries()
    elif sys.argv[1:] == ["picks"]:
        picks()
    else:
        raise SystemExit("usage: checks.py views | picks | entries | p1-views")
