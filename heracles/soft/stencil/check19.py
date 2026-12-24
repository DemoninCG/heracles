"""Check the emitted machine words, independent portable walk and generator ABI."""
from contextlib import closing
import hashlib
import re

from traffic19 import HERE, OUT, PLAYER, checks, fixed, lab, load
import lower19 as lower

START, END = 494, 680
CONTROL = load(checks.HERE/"evidence/entries.json")
SIG = CONTROL["signatures"]


def arm(k):
    return "p1-P19-"+k


def folder(p, k):
    return lab.directory(p, arm(k))


def challenge(src, plan, key):
    lower.generate(src, plan, key)
    checks.test_disk(src, "entries")
    mv = src/"engine/movegen.c"
    text = mv.read_text()
    portable = text[text.index("int movegen_tactical("):]
    portable = portable[:portable.index("#endif")].replace("int movegen_tactical(", "int portable_gen(")
    mv.write_text(text+"\n#ifdef __m68k__\n"+portable+"#endif\n")
    abi = (HERE.parent/"lasso/abi.S").read_text()
    with (src/"mac/m68k_hot.S").open("a") as f:
        f.write("""
	.text
	.align 2
	.globl dirty_gen
dirty_gen:
	movem.l %d2-%d7/%a2-%a6,-(%sp)
	movem.l .abi_pattern(%pc),%d2-%d7/%a2-%a4
	move.l 56(%sp),-(%sp)
	move.l 56(%sp),-(%sp)
	move.l 56(%sp),-(%sp)
	jsr n1_gen
	lea 12(%sp),%sp
"""+abi[abi.index(".abi_check:"):])
    file = src/"engine/search.c"
    lab.edit(file, "static unsigned counts[3];", (HERE/"oracle.c").read_text()+"\nstatic unsigned counts[3];")
    lab.edit(file, "int n = movegen_tactical(b, raw);", "int n = portable_gen(b, raw);")
    lab.edit(file, "if (n1_gen(b, out, 2) != n)", "if (dirty_gen(b, out, 2) != n)")
    lab.edit(file, "    memset(counts, 0, sizeof counts);",
             "    if (unused == 2 || unused == 3) return stencil_cases(unused-2);\n"
             "    memset(counts, 0, sizeof counts);")


# A tiny independent assembler for this cut. Neither instruction sizes
# nor branch displacements come from the cost model or the linked image.
FIXED = {
    "move.w %d6,%d2": "3406", "move.b (%a1,%d2.w),%d1": "12312000",
    "add.w %d6,%d2": "d446", "add.w %d3,%d2": "d443",
    "and.b %d4,%d1": "c204", "cmp.b %d5,%d1": "b205",
    "lsl.w #8,%d2": "e14a", "or.w %d0,%d2": "8440", "move.w %d2,(%a0)+": "30c2",
    "lea (%a1,%d6.w),%a4": "49f16000", "subq.w #2,%d7": "5547",
    "move.b (%a2)+,%d6": "1c1a", "move.w %d6,%d0": "3006", "or.w #0x8000,%d0": "00408000",
    "move.b (%a1,%d6.w),%d1": "12316000", "and.b #7,%d1": "02010007",
    **{f"cmp.b #{n},%d1": f"0c01000{n}" for n in (2, 3, 4)}
}
BRANCH = {"bra": 0x60, "beq": 0x67, "bne": 0x66, "bmi": 0x6b, "ble": 0x6f}


def encode(ops):
    code, labels, jumps = bytearray(), {}, []
    for ins in ops+[".mt_done:"]:
        if ins.endswith(":"):
            assert ins[:-1] not in labels
            labels[ins[:-1]] = len(code)
        elif ins in FIXED:
            code.extend(bytes.fromhex(FIXED[ins]))
        elif m := re.fullmatch(r"moveq #(-?\d+),%d(\d)", ins):
            code.extend((0x70+2*int(m[2]), int(m[1]) & 255))
        elif m := re.fullmatch(r"move.b (-?\d+)\(%a4\),%d1", ins):
            code.extend(b"\x12\x2c"+int(m[1]).to_bytes(2, "big", signed=True))
        elif ins.startswith("dbra %d7,"):
            jumps.append((len(code), 2, ins.split(",")[1]))
            code.extend(bytes.fromhex("51cf0000"))
        else:
            mode, dest = ins.split()
            op, width = mode.split(".")
            jumps.append((len(code), 1 if width == "s" else 2, dest))
            code.extend(bytes([BRANCH[op]])+bytes(1 if width == "s" else 3))
    for pos, n, name in jumps:
        rel = labels[name]-pos-2
        assert rel != 0 and not rel % 2
        i = pos+n
        code[i:i+n] = rel.to_bytes(n, "big", signed=True)
    return bytes(code)


def check_routes(plan, mode):
    """Interpret each compiled fragment over every possible first contact.

    Compare the exact read prefix too. Do not assign a later square any
    value after a blocker. The one elidable read is an off-board sentinel.
    """
    cases = reads = saved = 0
    fault = None
    opts = plan["plans"][mode]["choices"]
    for pt, steps in plan["walks"].items():
        for i, step in enumerate(steps):
            mask = opts[f"{pt}:{i}"]
            body = encode(lower.fragment(int(pt), i, step, mask))
            words = [int.from_bytes(body[j:j+2], "big") for j in range(0, len(body), 2)]
            for origin in (16*y+x for y in range(8) for x in range(8)):
                ray = []
                cur = origin
                while True:
                    cur += step
                    assert -64 <= cur < 192
                    ray.append(cur)
                    if pt in ("2", "6") or not (0 <= cur < 128 and cur % 16 < 8):
                        break
                for j, target in enumerate(ray):
                    usable = 0 <= target < 128 and target % 16 < 8
                    pieces = (*range(1, 7), *range(9, 15)) if usable else (128,)
                    if usable and len(ray) == 1:
                        pieces += (0,)
                    for piece in pieces:
                        for them in (0, 8):
                            want = [0x8000 | target << 8 | origin] if 0 < piece < 128 and piece & 8 == them else []
                            got, visited = execute(words, origin, them, ray[:j+1], piece)
                            assert got == want
                            if visited != j+1:
                                assert visited == j == 7 and piece == 128
                                saved += 1
                            if want and j == 6 and not fault:
                                # Force an early stop after six reads. A valid
                                # seventh contact must refute this truncation.
                                assert not execute(words, origin, them, ray[:j+1], piece, 6)[0]
                                fault = dict(origin=origin, target=target, move=want[0], piece=piece, step=step)
                            cases += 1
                            reads += visited
    assert fault and bool(saved) == (mode != "direct")
    return dict(cases=cases, reads=reads, omitted=saved, six_fails=fault)


def execute(words, origin, them, expected, piece, limit=None):
    ip = touched = 0
    d2 = d3 = flags = d1 = None
    output = []
    while ip < len(words):
        word = words[ip]
        ip += 1
        byte = (word+128) % 256-128
        if word >> 8 == 0x74:
            d2 = flags = byte
        elif word >> 8 == 0x76:
            d3 = flags = byte
        elif word == 0x3406:
            d2 = flags = origin
        elif word in (0xd446, 0xd443):
            d2 += origin if word == 0xd446 else d3
            flags = d2
        elif word in (0x1231, 0x122c):
            if touched == limit:
                break
            idx = words[ip]
            ip += 1
            if word == 0x1231:
                assert idx == 0x2000
                address = d2
            else:
                address = origin+(idx+32768) % 65536-32768
            assert address == expected[touched]
            touched += 1
            d1 = piece if touched == len(expected) else 0
            flags = d1-256 if d1 >= 128 else d1
        elif word == 0xc204:
            d1 = flags = d1 & 8
        elif word == 0xb205:
            flags = d1-them
        elif word == 0xe14a:
            d2 = (d2 << 8) & 65535
        elif word == 0x8440:
            d2 |= 0x8000 | origin
        elif word == 0x30c2:
            output.append(d2)
        else:
            assert byte and not byte % 2
            if {0x60: True, 0x66: flags != 0, 0x67: flags == 0,
                0x6b: flags < 0, 0x6f: flags <= 0}[word >> 8]:
                ip += byte//2
                assert 0 <= ip <= len(words)
    return output, touched


def expected(plan, mode, original, q):
    assert hashlib.sha256(original).hexdigest() == SIG["n1_gen"]["code"]
    assert len(original) == 712 and original[START:START+4].hex() == "47fafe08"
    assert hashlib.sha256(q).hexdigest() == SIG["movegen_tactical_q"]["code"]
    change = plan["plans"][mode]
    walks = {int(p): steps for p, steps in plan["walks"].items()}
    emitted = encode(lower.region(walks, mode, change["choices"]))
    growth = len(emitted)-(END-START)
    assert growth == change["growth"]
    raw = original[:START]+emitted+original[END:]
    assert q[6:8] == b"\x6f\x00" and int.from_bytes(q[8:10], "big", signed=True) == -720
    tail = q[:8]+(-len(raw)-8).to_bytes(2, "big", signed=True)+q[10:]
    return dict(SIG, n1_gen=dict(size=len(raw), refs=[[704+growth, "n1_score", "R_68K_PC16", "0"]],
                               code=hashlib.sha256(raw).hexdigest()),
                movegen_tactical_q=dict(SIG["movegen_tactical_q"], code=hashlib.sha256(tail).hexdigest()))


def original(d):
    result = []
    for name in ("n1_gen", "movegen_tactical_q"):
        assert checks.normalized(d, name) == SIG[name]
        raw = bytearray(lab.binary(d, name)[1])
        for i, _, *fields in SIG[name]["refs"]:
            if not fields or fields[0] != "R_68K_PC16":
                raw[i:i+4] = bytes(4)
        result.append(raw.hex())
    return result


def linked(d, plan, key):
    found = {name: checks.normalized(d, name) for name in SIG}
    want = expected(plan, key, *map(bytes.fromhex, plan["original"]))
    assert found == want, (found, want)
    return found


def oracle(p, key, plan):
    t = folder(p, key+"-test")
    built = lab.build(p, arm(key+"-test"), lambda src: challenge(src, plan, key))
    sig = linked(t, plan, key)
    path = t/"oracle.json"
    if not path.exists():
        with closing(lab.bench.guest.HeraclesMacWorker(str(t/"mac.dsk"), core="interp")) as w:
            cases = {}
            for fen in checks.CASES:
                w.set_fen(fen)
                n = w.perft(1)[0]
                cases[fen] = [(n >> j) & 1023 for j in (0, 10, 20)]
                assert cases[fen] == CONTROL["cases"][fen], (fen, n)
            synthetic = [w.perft(i)[0] for i in (2, 3)]
            assert synthetic == [1280, 1280], synthetic
        print(p, key, "portable / interpreter", synthetic, flush=True)
        lab.save(path, dict(build=built, kernels=sig, cases=cases, synthetic=synthetic))
    return fixed(path, dict(build=built, kernels=sig, cases=CONTROL["cases"], synthetic=[1280, 1280]))
