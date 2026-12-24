"""Check all installed copies, including GCC register assignments, and run the oracle."""
from contextlib import closing
import sys
import time

from workshop import HERE, PLAYER, WIDE, arm, checks, digest, edit, folder, init, lab, load, save
import picker
from run_picker import installer


def word(n):
    return (n & 65535).to_bytes(2, "big")


def expected(key, r, c, w, m, s, b=0):
    """Independent binary specification of the chosen inline loops.
    No symbol addresses or generated source. Branches checked byte-for-byte.
    """
    code = bytearray()
    labels = {}
    refs = []

    def put(*words):
        for x in words:
            code.extend(word(x))

    def branch(op, dest, short=True):
        put(op)
        refs.append((len(code), dest, short))
        if not short:
            put(0)

    def move(x, y, *extension):
        put(0x3000 | (y & 7) << 9 | (y & 56) << 3 | x, *extension)

    put(0x9040+c*512+r, 0xd040+r*512+r, 0xd0c0+m*512+r)
    if key == "dual":
        put(0xd0c0+s*512+r)
    put(0x5540+c)
    branch(0x6b00, "keep")
    if key == "dual":
        put(0x2048+b*512+s)
    else:
        put(0x41e8+s*512+m, -32768)
    move(24+s, r)
    put(0x7000+w*512)
    labels["loop"] = len(code)
    put(0xb058+r*512+s)
    branch(0x5dc8+c, "loop", False)
    branch(0x6c00, "done")
    move(40+s, r, -2)
    put(0x2008+w*512+s)
    branch(0x51c8+c, "loop", False)
    labels["done"] = len(code)
    put(0x4a80+w)
    branch(0x6600, "change")
    labels["keep"] = len(code)
    move(16+m, r)
    branch(0x6000, "exit")
    labels["change"] = len(code)
    put(0x2040+s*512+w)
    if key == "dual":
        put(0x9088+w*512+b)
        move(16+b, 40+s, -2)
        move(r, 16+b)
        move(48+m, r, w*4096+254)
        move(16+m, 48+m, w*4096+254)
    else:
        put(0x41e8+s*512+s, 32766)
        move(40+m, 40+s, -32768, -32768)
        move(r, 40+m, -32768)
        move(16+s, r)
        move(16+m, 16+s)
    move(r, 16+m)
    labels["exit"] = len(code)
    for base, dest, short in refs:
        off = labels[dest]-base
        assert -128 <= off <= 127 and off
        if short:
            code[base-1] = off & 255
        else:
            code[base:base+2] = word(off)
    return bytes(code)


def inline_sites(raw, key):
    def at(i):
        return int.from_bytes(raw[i:i+2], "big")
    for i in range(0, len(raw)-32, 2):
        if at(i) & 0xf1f8 != 0x9040:
            continue
        c, r = (at(i) >> 9) & 7, at(i) & 7
        m = (at(i+4) >> 9) & 7
        if at(i+2) != 0xd040+r*513 or at(i+4) != 0xd0c0+m*512+r:
            continue
        if key == "dual":
            s = (at(i+6) >> 9) & 7
            b = (at(i+12) >> 9) & 7
        else:
            s = (at(i+10) >> 9) & 7
            b = None
        w = (at(i+16) >> 9) & 7
        regs = [r, c, w, m, s]+([] if b is None else [b])
        code = expected(key, *regs)
        assert len(set(regs[:3])) == 3 and len(set(regs[3:])) == len(regs[3:]) and 7 not in regs[3:]
        assert raw.startswith(code, i), (i, regs, code.hex(), raw[i:i+len(code)].hex())
        yield dict(offset=i, regs=regs, code=code.hex())


def signatures(path, key):
    entry = picker.ENTRIES.get(key)
    if entry:
        addr, raw = lab.binary(path, entry)
        needle = word(0x4eb9)+addr.to_bytes(4, "big")
    results = {}
    for name, count in (("q_entry", 1), ("ab_entry", 3)):
        data = lab.binary(path, name)[1]
        if entry:
            assert data.count(needle) == count
            results[name] = dict(calls=count, kernel=raw.hex())
        else:
            results[name] = list(inline_sites(data, key))
            assert len(results[name]) == count, (name, results[name])
    return results


def verify(player, key):
    t0 = time.monotonic()
    root = folder(player, key)
    sig = signatures(root, key)
    source = HERE/"probe_picker.c"

    def test(src):
        installer(key)(src)
        checks.test_disk(src, "entries")
        edit(src/"engine/search.c", (checks.HERE/"entries.c").read_text(), source.read_text())

    disk = lab.build(player, arm(key+"-test"), test)
    path = folder(player, key+"-test")
    assert sig == signatures(path, key)
    result = path/"oracle.json"
    if result.exists():
        row = load(result)
        assert row["build"] == disk and row["signatures"] == sig and row["source"] == digest(source)
        return row
    counts = []
    with closing(lab.bench.guest.HeraclesMacWorker(str(path/"mac.dsk"), core="interp")) as w:
        for depth in range(1, 8):
            n, _, _ = w.perft(depth)
            assert n == 3*256-3, (key, depth, n)
            counts.append(n)
    row = dict(build=disk, signatures=sig, source=digest(source), counts=counts, seconds=time.monotonic()-t0)
    save(result, row)
    print(player, key, "interpreter", sum(counts), "picks", round(row["seconds"], 2), flush=True)
    return row


if __name__ == "__main__":
    init()
    for key in sys.argv[2:] or picker.ARMS:
        verify({"64": PLAYER, "112": WIDE}[sys.argv[1]], key)
