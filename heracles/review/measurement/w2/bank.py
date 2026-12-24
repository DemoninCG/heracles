"""Verify every reachable D28 move-vector and fallback on the installed Plus disk."""
from collections import Counter
from contextlib import closing
import hashlib
import subprocess as sp
import sys

import numpy as np

from wide import OUT, digest, guarded, load, save
from v34.bench import guest


def moves(piece, black, f):
    for t in range(64):
        x, y = abs(f % 8-t % 8), t//8-f//8
        if piece == 1:
            forward = -y if black else y
            if not 8 <= f < 56:
                continue
            if (forward == 1 and x <= 1 or
                    forward == 2 and not x and f//8 == (6 if black else 1)):
                yield t
        elif t != f:
            d = abs(y)
            if {2: x*d == 2, 3: x == d, 4: not x*d, 5: x == d or not x*d, 6: max(x, d) == 1}[piece]:
                yield t


def sq88(sq):
    return sq+8*(sq//8)


def inspect(name):
    guarded()
    folder = OUT/name
    spec = load(folder/"net.json")
    size = spec["bank"]["bytes"]
    lanes = spec["H"]//2
    stride = 128 if spec["H"] == 128 else 256
    binary = folder/"heracles/build/cmake/Heracles.code.bin.gdb"
    symbols = {}
    for line in sp.check_output(["nm", binary], text=True).splitlines():
        f = line.split()
        if len(f) == 3:
            symbols[f[2]] = int(f[0], 16)
    with closing(guest.HeraclesMacWorker(str(folder/"mac.dsk"))) as w:
        def address(key):
            return w.mb_addr+symbols[key]-symbols["g_mailbox"]

        def words(start, n):
            assert 0 < start < start+n <= 4*1024**2
            buf = b"".join(w._peek_bytes(start+i, min(n-i, 1024)) for i in range(0, n, 1024))
            assert len(buf) == n
            return np.frombuffer(buf, dtype=">u4")

        base = address("g_nnue_w0")
        w0 = words(base, 768*lanes*4).reshape(12, 64, lanes)
        direct = words(address("edge_direct"), 16*stride*4)
        root = int(words(address("edge_bank"), 4)[0])
        assert bool(root) == bool(size)
        bank = words(root, size) if size else None
    counts = Counter()
    vectors = set()
    for i in range(12):
        pt, black = 1+i % 6, i >= 6
        pc = pt+8*black
        for f in range(64):
            index = pc*stride+sq88(f)
            assert direct[index] == base+(i*64+f)*lanes*4
            if not size:
                counts["direct"] += sum(1 for _ in moves(pt, black, f))
                continue
            row = int(bank[index])-root
            assert row % 4 == 0 and 4096 <= row//4 <= 14684-120
            for t in moves(pt, black, f):
                ptr = int(bank[row//4+sq88(t)])
                if ptr >= 2**31:
                    ptr -= 2**32
                if pt == 1 and not 8 <= t < 56:
                    assert ptr == 0
                    counts["promotion"] += 1
                    continue
                radius = max(abs(f//8-t//8), abs(f % 8-t % 8))
                if radius > spec["bank"]["reach"][pt-1]:
                    assert ptr == 0
                    counts["direct"] += 1
                    continue
                assert ptr and (ptr < 0) == (pt != 1 and t < f)
                offset = abs(ptr)-root
                assert 14684*4 <= offset <= size-4*lanes and offset % 4 == 0
                vectors.add(offset)
                a, b = (f, t) if ptr < 0 else (t, f)
                delta = np.subtract(w0[i, a], w0[i, b], dtype=np.uint32)
                assert np.array_equal(delta, bank[offset//4:offset//4+lanes])
                counts["reverse" if ptr < 0 else "forward"] += 1
    assert vectors == set(range(14684*4, size, 4*lanes))
    assert sum(counts.values()) == 7616 and counts["promotion"] == (44 if size else 0)
    record = dict(disk=digest(folder/"mac.dsk"), direct_rows=768, stored=len(vectors),
                  deltas=hashlib.sha256(bank[14684:].tobytes()).hexdigest() if size else None, paths=counts)
    save(folder/"bank.json", record)
    print(name, record, flush=True)


if __name__ == "__main__":
    for player in sys.argv[1:]:
        inspect(player)
