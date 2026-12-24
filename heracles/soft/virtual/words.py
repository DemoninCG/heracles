"""Validate the linked P11 program independently of the source generator.

The parent digest pins instruction boundaries. Reuse the whole unmodified
late loop and tables; model the first loop's PC edges at their old offsets.
"""
import hashlib

from forward import PLAYER, WIDE, lab, ports, read
from oracle_ports import checks

LOOP = 88
EXIT = 346
TARGETS = (104, 112, 120, 124, 128, 136, 144, 148, 156, 182, 192, 194, 198,
           206, 214, 218, 224, 250, 256, 258, 268, 276, 284, 292, 298, 304,
           310, 320, 330, 338, 342)


def original(p):
    assert p in (PLAYER, WIDE)
    return read(ports, p+"-three-panel")["kernels"]


def parent(d, p):
    symbol = "original_see_ge"
    sig = checks.normalized(d, symbol)
    assert sig == original(p)["see_ge"]
    raw = bytearray(lab.binary(d, symbol)[1])
    for pc, *_ in sig["refs"]:
        raw[pc:pc+4] = bytes(4)
    assert hashlib.sha256(raw).hexdigest() == sig["code"]
    return raw.hex()


def expected(p, key, raw):
    assert key in ("peel", "virtual", "fault")
    tag = key != "peel"
    sig = original(p)["see_ge"]
    assert len(raw) == sig["size"] == 420
    assert hashlib.sha256(raw).hexdigest() == sig["code"]
    assert raw[LOOP:98].hex() == "3f051eb0500042305000"
    assert raw[332:340].hex() == "43ef0022b3cc670c"
    assert raw[EXIT:362].hex() == "7000300d60047001904d12280174b300"
    assert raw[362:384].hex() == "7400142f000111972000548fbfcc66f24cdf7cfc4e75"
    assert sig["refs"] == [[76, "DELTA_ATK", "R_68K_32", "80"],
                           [232, "DELTA_STEP", "R_68K_32", "80"]]
    image, pos, todo = bytearray(), {}, []

    def emit(words):
        image.extend(bytes.fromhex(words))

    def fix(op, length, target):
        assert length in (1, 2)
        todo.append((len(image), length, target))
        image.extend(op)

    def copy(pc):
        op = raw[pc:pc+2]
        if pc in TARGETS or pc in (32, 70):
            assert 0x60 <= op[0] <= 0x6f or op.hex() in ("51cb", "4dfa")
            size = 2 if not op[1] or op[0] in (0x51, 0x4d) else 1
            end = pc+(4 if size == 2 else 2)
            target = pc+2+int.from_bytes(raw[end-size:end], "big", signed=True)
            if pc in (310, 342):
                assert target == LOOP
                target = "commit"
            if tag and pc == 224:
                assert op[0] == 0x67 and target == 314
                fix(bytes.fromhex("67000000"), 2, target)
            else:
                fix(raw[pc:end], size, target)
            return end
        image.extend(op)
        return pc+2

    i = 0
    while i < EXIT:
        pos[i] = len(image)
        if i == 26 and tag:
            assert raw[i:i+2].hex() == "284f"
            i += 2
        elif i == LOOP and tag:
            emit("3845")  # MOVEA.W D5,A4
            i = 98
        elif i == 332:
            i = 340  # no depth check in the first round
        else:
            i = copy(i)
            if tag:
                # Match the pawn's *absolute* square before accepting it.
                if i == 154:
                    emit("ba4c")
                    fix(bytes.fromhex("67000000"), 2, "retry")
                elif i == 208:
                    emit("b44c")
                    fix(bytes.fromhex("6700"), 1, 194)
                elif i == 258 and key != "fault":
                    emit("b24c")
                    fix(bytes.fromhex("6700"), 1, 246)
                elif i == 300:
                    emit("ba4c")
                    fix(bytes.fromhex("6700"), 1, EXIT)
    pos[EXIT] = len(image)
    emit("70016002")
    pos[352] = len(image)
    emit("7000")
    if not tag:
        # MOVE.B (SP)+,0(A0,D2.W) has the A7 two-byte stride.
        emit("7400142f0001119f2000")
    emit("4cdf7cfc4e75")
    if tag:
        pos["retry"] = len(image)
        emit("3a0c284f7400142801743a42")
        fix(bytes.fromhex("60000000"), 2, "later")
    pos["commit"] = len(image)
    if tag:
        # (origin in A4) -> D1, capture SP in A4, log the old piece,
        # publish the clear. The next round starts with its own D5.
        emit("320c284f3f011eb0100042301000")
    pos["later"] = len(image)
    for field in (384, 388):
        pos[field] = len(image)+field-LOOP
    image.extend(raw[LOOP:])
    for pc, size, target in todo:
        disp = pos[target]-pc-2
        end = pc+(4 if size == 2 else 2)
        assert size == 2 or disp
        image[end-size:end] = disp.to_bytes(size, "big", signed=True)
    one, two = sig["refs"]
    refs = [[pos[76], *one[1:]], [pos[232], *two[1:]], [pos["later"]+232-LOOP, *two[1:]]]
    return dict(code=hashlib.sha256(image).hexdigest(), refs=refs, size=len(image))


def verify(p, key, parent_hex, kernels):
    want = expected(p, key, bytes.fromhex(parent_hex))
    assert kernels == dict(original(p), see_ge=want), (key, want, kernels["see_ge"])
    return want["size"]
