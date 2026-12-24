"""Replay D32 from linked words; derive the complete installed N1 loop bytes."""
from collections import Counter
import struct

from anchors import conditions, flags


def body(pair):
    """Rename every physical operand, preserving *all* branch displacements."""
    block = [0x4cd8, 0x000f]  # MOVEM.L (A0)+,D0-D3
    words = struct.unpack(">35H", pair)
    assert words[0] == 0x2018
    for r in range(4):
        block.extend([0x909a+(r << 9), 0xd09e+(r << 9), 0x28c0+r])
        tail = list(words)
        for i in (4, 22, 32, 42):
            assert tail[i//2] == 0xb043
            tail[i//2] = 0xb044+(r << 9)  # CMP.W D4,Dr
        for i in (16, 20, 40):           # TST.W and SWAP
            assert tail[i//2] in (0x4a40, 0x4840)
            tail[i//2] += r
        for i in (28, 38, 48, 66):       # indexed EA extension words
            assert tail[i//2-1] == 0xd6f1 and tail[i//2] in (0, 2, 3)
            tail[i//2] += r << 12
        assert tail[-1] == 0xd2c4
        tail[-1] = 0xd2c5                 # ADDA.W D5,A1
        block += tail[1:]
    trip = struct.pack(">150H", *block)*2
    # D6=6, seven batches, DBRA relative to its own extension word, RTS.
    return bytes.fromhex("7c06")+trip+struct.pack(">HhH", 0x51ce, -len(trip)-2, 0x4e75)


def run(words, lo, hi):
    """Trace accesses, including branches that suppress a zero term."""
    data = ((hi << 16)+lo) & 0xffffffff
    pc, path, reads = 0, [], []
    while pc < 70:
        path.append(pc)
        assert len(path) < 24 and pc % 2 == 0
        op = words[pc//2]
        pc += 2
        if op == 0x2018:
            c = conditions(flags(data, 0, 32))
        elif op == 0x4840:
            data = (data >> 16) | ((data & 65535) << 16)
            c = conditions(flags(data, 0, 32))
        elif op == 0xb043 or op == 0x4a40:
            c = conditions(flags(data, 508 if op == 0xb043 else 0))
        elif op >> 12 == 6:
            cond = {0: None, 3: "ls", 10: "pl", 14: "gt", 15: "le"}[(op >> 8) & 15]
            if cond is None or c[cond]:
                pc += ((op & 255) ^ 128)-128
        elif op in (0xd6e9, 0xd6f1):
            disp = words[pc//2]
            pc += 2
            index = ((data & 65535) ^ 32768)-32768 if op == 0xd6f1 else 0
            reads.append(disp+index)
        else:
            assert op == 0xd2c4 and pc == 70
    assert pc == 70 and path[-1] == 68
    assert all(0 <= i <= 510 and i % 2 == 0 for i in reads)
    # The installed output is identically zero at indices 0 and 2.
    expected = [min(508, x)+lane*2 for lane, x in enumerate((lo, hi)) if x > 0]
    assert [i for i in reads if i > 2] == expected, (lo, hi, reads)
    return tuple(path)


def paths(pair):
    words = struct.unpack(">35H", pair)
    # Sweep each lane at full precision against the other lane's classes.
    # Include high=0 with a borrowed unit, both sides of each clamp and
    # both signed extremes within the archived 8191-unit bound.
    cuts = (-32764, -4, 0, 4, 504, 508, 512, 32764)
    traces = Counter()
    for x in range(-32764, 32765, 4):
        for y in cuts:
            traces[run(words, x, y)] += 1
            traces[run(words, y, x)] += 1
    return dict(tests=sum(traces.values()), paths=[list(s) for s in sorted(traces)])


if __name__ == "__main__":
    from lab_next import OUT, WIDE, binary, directory, init, load, save
    init()
    pair = bytes.fromhex(load(OUT/"census.json")[WIDE]["code"]["pair"])
    assert binary(directory(WIDE, "batch"), "n1_sync")[1].endswith(body(pair))
    save(OUT/"reader.json", paths(pair))
