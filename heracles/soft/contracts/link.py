"""Compare production and no-book entries without depending on book layout."""
import hashlib
import subprocess as sp

from arena import checks, lab, sweep


def canonical(folder):
    elf = folder/"heracles/build/cmake/Heracles.code.bin.gdb"
    syms = [(int(f[0], 16), int(f[1], 16), f[3])
            for line in sp.check_output(["nm", "-Sn", elf], text=True).splitlines()
            if len(f := line.split()) == 4]
    ins, _ = sweep.dump(folder)
    results = {}
    for symbol in ("ab_entry", "q_entry", "p3_again"):
        if symbol == "p3_again" and not any(s == symbol for _, _, s in syms):
            continue
        base, raw = lab.binary(folder, symbol)
        image = bytearray(raw)
        refs = []
        for ref in checks.normalized(folder, symbol)["refs"]:
            i, key, *args = ref
            if args and args[0] == "R_68K_PC16":
                refs.append(ref)
                continue
            # normalized() has already checked the absolute value against
            # the relocation. Resolve section offsets to their sized object.
            if key in (".code00002", ".data", ".bss"):
                addr = int.from_bytes(raw[i:i+4], "big")
                targets = [(s, addr-pc) for pc, n, s in syms if pc <= addr < pc+n]
                if len(targets) == 1:
                    name, off = targets[0]
                    ref = [i, key, name, off]
            refs.append(ref)
            image[i:i+4] = bytes(4)
        # Same-section JSR (d16,PC) can be fully resolved by the assembler,
        # leaving no relocation. Only accept calls on decoded instruction
        # boundaries to a function's exact entry point.
        for pc, label, text in ins:
            if label != symbol or not text.startswith("jsr "):
                continue
            pos = pc-base
            if raw[pos:pos+2] != b"\x4e\xba":
                continue
            i = pos+2
            target = base+i+int.from_bytes(raw[i:i+2], "big", signed=True)
            name, = [s for p, n, s in syms if p == target and n]
            refs.append([i, "jsr.pc", name])
            image[i:i+2] = bytes(2)
        results[symbol] = dict(size=len(image), code=hashlib.sha256(image).hexdigest(), refs=refs)
    return results
