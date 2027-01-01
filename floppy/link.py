"""Link a Retro68 build of Heracles to a fixed address, without its Mac runtime.

The normal application relocates itself: CODE 0 to 2 and RELA resources, the
Segment Loader, and Retro68's startup code. Here every address is known when
the disk is built. The engine, UI and data sections are copied from the ELF
unchanged except for the addresses that the ELF's own relocation tables name.
"""
from bisect import bisect_right
from struct import pack_into, unpack_from

R_68K_32, R_68K_16, R_68K_8, R_68K_PC16 = 1, 2, 3, 5
NOTYPE, FUNC = 0, 2


class Elf:
    def __init__(self, data):
        if data[:6] != b"\x7fELF\x01\x02" or unpack_from(">H", data, 18)[0] != 4:
            raise ValueError("Expected a big-endian 68000 ELF file")
        shoff, = unpack_from(">I", data, 32)
        size, count, strings = unpack_from(">HHH", data, 46)
        head = [unpack_from(">10I", data, shoff + i * size) for i in range(count)]
        text = lambda table, at: table[at:table.index(b"\0", at)].decode()
        body = [b"" if h[1] == 8 else data[h[4]:h[4] + h[5]] for h in head]
        self.names = [text(body[strings], h[0]) for h in head]
        self.addr = [h[3] for h in head]
        self.size = [h[5] for h in head]
        self.body = body
        table = next(i for i, h in enumerate(head) if h[1] == 2)
        self.symbols = []
        for at in range(0, len(body[table]), 16):
            name, value, length, info, _, section = unpack_from(">IIIBBH", body[table], at)
            self.symbols.append((text(body[head[table][6]], name), value, length, info & 15, section))

    def section(self, name):
        return self.names.index(name)

    def relocations(self, section):
        """(offset in section, type, target section, target ELF address)"""
        try:
            data = self.body[self.section(".rela" + self.names[section])]
        except ValueError:
            return
        for at in range(0, len(data), 12):
            offset, info, addend = unpack_from(">IIi", data, at)
            _, value, _, _, target = self.symbols[info >> 8]
            yield offset - self.addr[section], info & 255, target, value + addend

    def symbol(self, name):
        return next(s[1] for s in self.symbols if s[0] == name)


def relocate(elf, base, symbols):
    """Code of a small assembled object at base, with its undefined symbols filled in."""
    text = elf.section(".text")
    code = bytearray(elf.body[text])
    data = elf.body[elf.section(".rela.text")]
    for at in range(0, len(data), 12):
        offset, info, addend = unpack_from(">IIi", data, at)
        name, value, _, _, section = elf.symbols[info >> 8]
        value = (base + value if section == text else symbols[name]) + addend
        size, limit = {R_68K_32: (4, 1 << 32), R_68K_16: (2, 1 << 16), R_68K_8: (1, 1 << 7)}[info & 255]
        if not 0 <= value < limit:
            raise ValueError(f"{name} does not fit")
        code[offset:offset + size] = value.to_bytes(size, "big")
    return bytes(code)


def pc_targets(code, base):
    """Every address that a PC-relative operand could name.

    This tests each word as if it were an instruction, so data and operands
    add false targets. Those can only keep a function that nothing uses.
    """
    for at in range(0, len(code) - 3, 2):
        op, disp = unpack_from(">Hh", code, at)
        if op >> 12 == 6:
            short = op & 255
            yield base + at + 2 + (disp if short == 0 else short - 256 if short > 127 else short)
        elif op >> 12 == 5 and op & 0xF8 == 0xC8:
            yield base + at + 2 + disp
        if op & 0x3F in (0x3A, 0x3B):
            # An immediate or register list can precede the displacement.
            for skip in (2, 4, 6):
                if at + skip + 2 <= len(code):
                    d, = unpack_from(">h", code, at + skip)
                    if op & 0x3F == 0x3B:
                        d = (d & 255) - ((d & 128) << 1)
                    yield base + at + skip + d


def unused_functions(elf, sections, root):
    """Compiled functions that cannot be reached from root."""
    functions = sorted((value, size, name) for name, value, size, kind, section in elf.symbols
                       if kind == FUNC and size and section in sections)
    # Assembly entry points without a size stay with the code before them.
    starts = [f[0] for f in functions]

    def owner(address):
        i = bisect_right(starts, address) - 1
        if i >= 0 and address < starts[i] + functions[i][1]:
            return i

    refs, live = [set() for _ in functions], set()
    for section in sections:
        code = elf.body[section]
        edges = [(elf.addr[section] + o, a) for o, _, t, a in elf.relocations(section) if t in sections]
        for f, (start, size, _) in enumerate(functions):
            if elf.addr[section] <= start < elf.addr[section] + len(code):
                body = code[start - elf.addr[section]:][:size]
                edges.extend((start, a) for a in pc_targets(body, start))
        for source, target in edges:
            source, target = owner(source), owner(target)
            if target is not None:
                refs[source].add(target) if source is not None else live.add(target)
    for i in range(len(elf.names)):
        if elf.names[i] == ".data":
            live |= {owner(a) for _, _, t, a in elf.relocations(i) if t in sections}
    live = (live | {owner(elf.symbol(root))}) - {None}
    todo = list(live)
    while todo:
        new = refs[todo.pop()] - live
        live |= new
        todo += new
    return [f for i, f in enumerate(functions) if i not in live]


def link(data, base, header, trailer=0):
    """Return (image, bss size, address lookup, report).

    Layout: header bytes left free, C library, engine and UI, initialized
    data, trailer bytes left free. BSS follows the image.
    """
    elf = Elf(data)
    runtime, engine = elf.section(".code00001"), elf.section(".code00002")
    initialized, bss = elf.section(".data"), elf.section(".bss")

    # The compiler and C library helpers follow Retro68's own runtime.
    first = elf.symbol("__mulsi3")
    library = elf.body[runtime][first - elf.addr[runtime]:]
    for offset, _, _, address in elf.relocations(runtime):
        if offset >= first - elf.addr[runtime] and address < first:
            raise ValueError("The C library helpers refer to the Retro68 runtime")

    place, at = {}, base + header
    parts = []
    for section, start, body in ((runtime, first, library), (engine, elf.addr[engine], elf.body[engine]),
                                 (initialized, elf.addr[initialized], elf.body[initialized])):
        at += -at & 3
        place[section] = at - start
        parts.append((at, section, start, body))
        at += len(body)
    at += (-at & 3) + trailer
    end = at
    place[bss] = at - elf.addr[bss]

    image = bytearray(end - base)
    for at, _, _, body in parts:
        image[at - base:at - base + len(body)] = body

    count = 0
    for at, section, start, body in parts:
        for offset, kind, target, address in elf.relocations(section):
            offset += elf.addr[section] - start
            if not 0 <= offset < len(body):
                continue
            if target not in place or target == runtime and address < first:
                raise ValueError(f"{elf.names[section]}+{offset:#x} needs the Retro68 runtime")
            where, value = at + offset, address + place[target]
            if kind == R_68K_32:
                pack_into(">I", image, where - base, value)
            elif kind == R_68K_PC16:
                if place[target] != place[section]:
                    raise ValueError("PC-relative reference between sections")
            else:
                raise ValueError(f"Unknown relocation type {kind}")
            count += 1

    # Removing code would move the PC-relative branches around it. Zeros
    # cost almost nothing once compressed.
    dead = [(engine, *f) for f in unused_functions(elf, [engine], "main")]
    # So do tables that only the discarded runtime used.
    kept, discarded = set(), set()
    for section in (runtime, engine, initialized):
        for offset, _, target, address in elf.relocations(section):
            if target == initialized:
                keep = section != runtime or offset >= first - elf.addr[runtime]
                (kept if keep else discarded).add(address)
    for name, value, size, _, section in elf.symbols:
        inside = range(value, value + size)
        if section == initialized and any(a in inside for a in discarded) and not any(a in inside for a in kept):
            dead.append((initialized, value, size, name))
    for section, start, size, _ in dead:
        at = start + place[section] - base
        image[at:at + size] = bytes(size)

    def lookup(name):
        for symbol, value, _, _, section in elf.symbols:
            if symbol == name and section in place:
                return value + place[section]
        raise KeyError(name)

    # Constant strings have no symbols of their own.
    objects = sorted((s[1], s[1] + s[2]) for s in elf.symbols if s[4] == initialized and s[2])
    texts = [a + place[initialized] - base for a in kept if not any(x <= a < y for x, y in objects)]
    return image, elf.size[bss], lookup, {
        "relocations": count, "library": len(library), "engine": elf.size[engine], "texts": texts,
        "data": elf.size[initialized], "unused": [name for _, _, _, name in dead]}
