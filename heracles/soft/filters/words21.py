"""Independent two-pass encoding and relocation checks for the chosen cuts."""
import hashlib
import re

from traffic21 import START, END, PLAYER, b, control, old_image

BRANCH = dict(bra=0x60, bcc=0x64, bcs=0x65, bne=0x66, beq=0x67, bpl=0x6a, bmi=0x6b, bgt=0x6e, ble=0x6f)
DIRECT = {
    "tst.w %d4": 0x4a44, "tst.b %d3": 0x4a03, "move.b (%a2)+,%d6": 0x1c1a,
    "move.w %d6,%d2": 0x3406, "move.w %d0,%d2": 0x3400, "move.w %d2,%d1": 0x3202,
    "lsl.w #8,%d1": 0xe149, "or.w %d6,%d1": 0x8246, "move.w %d1,(%a0)+": 0x30c1,
    "cmp.w %d3,%d2": 0xb443, "add.b %d3,%d0": 0xd003, "add.b %d6,%d1": 0xd206,
    "subq.b #2,%d2": 0x5502, "subq.w #1,%d2": 0x5342, "addq.w #2,%d2": 0x5442,
    "move.b %d1,(%a0)+": 0x10c1, "move.b %d6,(%a0)+": 0x10c6,
}
IMM = {"sub.w": 0x0440, "add.w": 0x0640, "and.b": 0x0200, "or.w": 0x0040,
       "cmp.b": 0x0c00, "btst": 0x0800}


def encode(ops):
    words, labels, branches = [], {}, []
    for line in ops+[".mt_king:"]:
        if line.endswith(":"):
            assert line[:-1] not in labels
            labels[line[:-1]] = len(words)
        elif line in DIRECT:
            words.append(DIRECT[line])
        elif m := re.fullmatch(r"moveq #(-?\d+),%d(\d)", line):
            assert -128 <= int(m[1]) < 128
            words.append(0x7000 | int(m[2]) << 9 | (int(m[1]) & 255))
        elif m := re.fullmatch(r"(cmp.b|btst) %d(\d),%d(\d)", line):
            a, z = int(m[2]), int(m[3])
            words.append(0xb000 | z << 9 | a if m[1] == "cmp.b" else 0x0100 | a << 9 | z)
        elif m := re.fullmatch(r"(\S+) #(\d+),%d(\d)", line):
            words.extend([IMM[m[1]]+int(m[3]), int(m[2])])
        elif m := re.fullmatch(r"(move.b |tst.b |btst %d[02],)(-?\d+)?\(%a1,%d([26])\.w\)(,%d1)?", line):
            assert (m[1] == "move.b ") == bool(m[4])
            op = {"move.b ": 0x1231, "tst.b ": 0x4a31, "btst %d0,": 0x0131, "btst %d2,": 0x0531}[m[1]]
            words.extend([op, int(m[3]) << 12 | (int(m[2] or 0) & 255)])
        elif line.startswith("dbra %d7,"):
            branches.append((len(words), 2, line.split(",")[1]))
            words.extend([0x51cf, 0])
        else:
            op, label = line.split()
            name, suffix = op.split(".")
            n = {"s": 1, "w": 2}[suffix]
            branches.append((len(words), n, label))
            words.append(BRANCH[name] << 8)
            if n == 2:
                words.append(0)
    for pc, n, label in branches:
        delta = 2*(labels[label]-pc-1)
        assert delta and (n == 2 or -128 <= delta <= 127)
        words[pc+n-1] |= delta & (256**n-1)
        assert words[pc] not in (0x6216, 0x6286, 0x62b0, 0x6e20, 0x6e92)
    return b"".join(w.to_bytes(2, "big") for w in words)


def sha(code):
    return hashlib.sha256(code).hexdigest()


def expected(plan, key):
    old, q = old_image()
    sig = control(PLAYER)["oracle"]["kernels"]
    block = encode(plan["arms"][key]["ops"])
    assert sha(block) == plan["arms"][key]["code"]
    extra = len(block)-(END-START)
    assert extra == plan["arms"][key]["growth"] and extra <= 64
    assert old[42:46] == b"\x6b\x00"+(END-44).to_bytes(2, "big")
    body = old[:44]+(END+extra-44).to_bytes(2, "big")+old[46:START]+block+old[END:]
    assert q[6:8] == b"\x6f\x00"
    tail = q[:8]+(-len(body)-8).to_bytes(2, "big", signed=True)+q[10:]
    refs = [[a+extra, *v] for a, *v in sig["n1_gen"]["refs"]]
    return dict(sig, n1_gen=dict(size=len(body), refs=refs, code=sha(body)),
                movegen_tactical_q=dict(sig["movegen_tactical_q"], code=sha(tail)))


def linked(d, plan, key):
    required = expected(plan, key)
    found = {name: b.checks.normalized(d, name) for name in required}
    assert required == found, (required, found)
    return found
