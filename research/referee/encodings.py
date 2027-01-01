"""Did the assembler leave anything on the table? Scan the linked 3.6 program.

    python -B research/referee/encodings.py [ELF]

Disassembles every function and lists instructions that have a shorter or
faster 68000 encoding with exactly the same effect, by the file they come
from. Linear sweep: tables inside code can decode as instructions, so counts
are upper bounds.
"""

from collections import Counter, defaultdict
from pathlib import Path
import re
import struct
import sys

from capstone import CS_ARCH_M68K, CS_MODE_BIG_ENDIAN, CS_MODE_M68K_000, Cs

ROOT = Path(__file__).resolve().parents[2]


def elf(path):
    d = path.read_bytes()
    assert d[:6] == b"\x7fELF\x01\x02", "32-bit big-endian ELF expected"
    shoff, = struct.unpack(">I", d[32:36])
    size, count, names = struct.unpack(">HHH", d[46:52])
    sec = [struct.unpack(">10I", d[shoff+i*size:shoff+i*size+40]) for i in range(count)]
    text = [(i, s) for i, s in enumerate(sec) if s[1] == 1 and s[2] & 4]
    symbols = []
    for s in sec:
        if s[1] != 2:
            continue
        strings = sec[s[6]]
        for at in range(s[4], s[4]+s[5], 16):
            name, value, length, info, _, where = struct.unpack(">IIIBBH", d[at:at+16])
            end = d.index(b"\0", strings[4]+name)
            symbols.append((value, length, info & 15, where, d[strings[4]+name:end].decode("latin1")))
    return d, text, symbols


def sources():
    """Which source file defines each label."""
    out = {}
    for name in ("core68k.S", "m68k_hot.S", "ab_entry.S"):
        for m in re.finditer(r"^\s*\.globl\s+(\w+)|^(\w+):", (ROOT / "heracles/mac" / name).read_text(encoding="utf8"), re.M):
            out.setdefault(m[1] or m[2], name)
    return out


def better(i, at):
    op, s = i.mnemonic, i.op_str.replace("$", "0x")
    imm = re.match(r"#(-?(?:0x)?[0-9a-f]+), (d[0-7]|a[0-7])$", s)
    value = int(imm[1], 0) if imm else None
    if value is not None and value >= 1 << 31:
        value -= 1 << 32
    if op == "move.l" and imm and imm[2][0] == "d" and -128 <= value <= 127:
        return "move.l #small -> moveq", 8
    if op in ("addi.w", "addi.l", "subi.w", "subi.l", "add.w", "add.l", "sub.w", "sub.l") and imm and 1 <= abs(value) <= 8:
        return "add/sub #small -> addq/subq", 4 if op.endswith("w") else 8
    if op == "clr.l" and re.fullmatch(r"d[0-7]", s):
        return "clr.l Dn -> moveq #0", 2
    if op in ("asl.w", "lsl.w") and re.match(r"#(0x)?1, d", s):
        return "shift left by 1 -> add", 4
    if op in ("asl.l", "lsl.l") and re.match(r"#(0x)?1, d", s):
        return "shift left by 1 -> add", 2
    if op in ("asl.w", "lsl.w") and re.match(r"#(0x)?2, d", s):
        return "shift left by 2 -> two adds", 2
    if op.startswith("cmpi") and re.match(r"#(0x)?0, d", s):
        return "cmpi #0 -> tst", 4
    if re.fullmatch(r"b(ra|sr|hi|ls|cc|cs|ne|eq|vc|vs|pl|mi|ge|lt|gt|le)(\.w)?", op) and i.size == 4:
        disp = struct.unpack(">h", i.bytes[2:4])[0]
        # A short branch reaches -128..127 and cannot be zero; forward targets move 2 bytes closer.
        reach = disp-2 if disp > 0 else disp
        if -128 <= reach <= 126 and reach not in (0, -1) and op[:3] not in ("bra", "bsr"):
            return "long conditional branch in short range", 4
        if -128 <= reach <= 126 and reach not in (0, -1):
            return "long bra/bsr in short range (size only)", 0
    if op in ("jsr", "jmp") and i.size == 6:
        target = int(re.search(r"0x([0-9a-f]+)", s)[1], 16)
        if abs(target-at-2) < 32768:
            return "absolute jsr/jmp -> bsr/bra", 2
    return None


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "heracles/build/cmake/Heracles.code.bin.gdb"
    d, text, symbols = elf(path)
    source = sources()
    md = Cs(CS_ARCH_M68K, CS_MODE_BIG_ENDIAN | CS_MODE_M68K_000)
    size, found, where, total = Counter(), defaultdict(Counter), defaultdict(list), Counter()
    clocks = Counter()
    for index, s in text:
        base, data = s[3], d[s[4]:s[4]+s[5]]
        marks = sorted({(v, n) for v, _, _, w, n in symbols if w == index and not n.startswith(".")})
        starts = [v for v, _ in marks]
        for k, (at, name) in enumerate(marks):
            end = starts[k+1] if k+1 < len(starts) else base+len(data)
            if end <= at:
                continue
            file = source.get(name, "C compiler and libraries")
            size[file] += end-at
            p = at
            while p < end:
                i = next(md.disasm(data[p-base:end-base][:10], p, 1), None)
                if i is None:
                    p += 2
                    continue
                total[file] += 1
                hit = better(i, p)
                if hit:
                    found[file][hit[0]] += 1
                    clocks[file] += hit[1]
                    where[hit[0]].append(f"{name}+{p-at:#x}: {i.mnemonic} {i.op_str}")
                p += i.size
    print(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path)
    for file, n in size.most_common():
        print(f"\n{file}: {n:,} bytes, {total[file]:,} instructions, {sum(found[file].values())} with a better encoding")
        for what, c in found[file].most_common():
            print(f"  {c:5d}  {what}")
    print()
    for what, rows in where.items():
        hot = [r for r in rows if source.get(r.split("+")[0]) in ("core68k.S", "m68k_hot.S")]
        for r in hot[:5]:
            print(f"{what}: {r}")


if __name__ == "__main__":
    main()
