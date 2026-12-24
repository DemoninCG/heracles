"""Exercise the private kernel directly, including CCR and post-capture lists."""
from contextlib import closing
import hashlib
import subprocess as sp

from pilot import HERE, OUT, PLAYER, arm, checks, digest, edit, folder, init, lab
from decide import locked
from join import installer
from tables import SQUARES

ADAPTER = """
\t.text
\t.align 2
\t.globl test_private
test_private:
\tmovem.l %d2-%d7/%a2-%a6,-(%sp)
\tmove.l 48(%sp),%a5
\tlea 64(%a5),%a3
\tlea 256(%a5),%a2
\tmove.w 54(%sp),%d6
\tmove.w 58(%sp),%d1
\tmove.l #0xbaad0033,%d2
\tbsr.w .l1_scan
\tseq %d1
\ttst.l %d0
\tseq %d7
\tcmp.b %d1,%d7
\tbne.s .scan_bad
\tcmp.l #0xbaad0033,%d2
\tbeq.s .scan_done
.scan_bad:
\tmoveq #-1,%d0
.scan_done:
\tmovem.l (%sp)+,%d2-%d7/%a2-%a6
\trts
"""


def install(src):
    installer("repair")(src)
    with (src/"mac/m68k_hot.S").open("a") as f:
        f.write(ADAPTER)
    checks.test_disk(src, "entries")
    edit(src/"engine/search.c", (checks.HERE/"entries.c").read_text(), (HERE/"scan.c").read_text())
    path = src/"mac/main_mac.c"
    path.write_text(path.read_text().replace("check_entries(", "check_lasso("))


def expected():
    steps = 0
    for s in SQUARES:
        for t in SQUARES:
            dr, df = abs(s//16-t//16), abs(s%16-t%16)
            if s != t and (not dr or not df or dr == df):
                steps += max(dr, df)-1
    return [2*64*64*6, 2*64*17, 4*steps]


def identity(d):
    """Match the direct test to the embedded scanner even after L2 moved it."""
    elf = d/"heracles/build/cmake/Heracles.code.bin.gdb"
    pc, body = lab.binary(d, "make_move_fast")
    start, = [int(r.split()[0], 16)-pc for r in sp.check_output(["nm", "-n", elf], text=True).splitlines()
              if r.endswith(" .l1_scan")]
    assert 0 < start < len(body)
    code = bytearray(body[start:])
    refs = []
    for ref in checks.normalized(d, "make_move_fast")["refs"]:
        if ref[0] >= start:
            i = ref[0]-start
            assert ref[2:] == ["R_68K_32", "80"]
            refs.append([i, *ref[1:]])
            code[i:i+4] = bytes(4)
    assert [r[1] for r in refs] == ["DELTA_ATK", "DELTA_STEP", "DELTA_ATK"]
    return dict(size=len(code), refs=refs, code=hashlib.sha256(code).hexdigest())


if __name__ == "__main__":
    init()
    data = lab.build(PLAYER, arm("scan"), install)
    d = folder(PLAYER, "scan")
    for symbol, key in (("make_move_fast", "repair"), ("is_square_attacked", "base")):
        assert checks.normalized(d, symbol) == checks.normalized(folder(PLAYER, key), symbol)
    with closing(lab.bench.guest.HeraclesMacWorker(str(d/"mac.dsk"), core="interp")) as w:
        counts = [w.perft(mode)[0] for mode in range(1, 4)]
    print("Single piece, full prefixes, blocked/resumed:", counts)
    assert counts == expected()
    locked(OUT/"scan.json", dict(build=data, source=digest(HERE/"scan.c"), counts=counts))
