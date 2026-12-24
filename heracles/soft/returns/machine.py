"""P10 translation validation, independent of the assembly rewriter.

For the two fixed P8 images, reconstruct the entire expected function as
words, plus its relocation list. Reject any stray edit, wrong displacement,
missing path or table change, even in code never reached in a test.
"""
import hashlib

from traffic import PLAYER, WIDE, lab, ports, read
from oracle_ports import checks

SYMBOL = "make_move_fast"
START = 1294
ANSWERS = {1324: 1, 1380: 0, 1444: 1}
LOCAL = (1296, 1304, 1310, 1322, 1334, 1340, 1364, 1372, 1374, 1388, 1392,
         1398, 1420, 1426, 1436, 1440)
OUTER = (224, 266, 312, 596, 608, 620, 640, 642, 646, 704, 760, 772, 778,
         798, 804, 818, 830, 836, 842, 856, 1128, 1220, 1230, 1290)
LONGER = (640, 778, 798)


def signature(p):
    assert p in (PLAYER, WIDE)
    return read(ports, p+"-three-panel")["kernels"][SYMBOL]


def parent(d, p, original=False):
    symbol = ("original_" if original else "")+SYMBOL
    sig = checks.normalized(d, symbol)
    assert sig == signature(p)
    image = bytearray(lab.binary(d, symbol)[1])
    for pos, *_ in sig["refs"]:
        image[pos:pos+4] = bytes(4)
    assert hashlib.sha256(image).hexdigest() == sig["code"]
    return image.hex()


def relocate(p, old, key):
    assert key in ("route", "clone", "guard", "both")
    shared, fold = key == "guard", key in ("route", "both")
    guards = key in ("guard", "both")
    sig = signature(p)
    assert len(old) == sig["size"] == 1464 and hashlib.sha256(old).hexdigest() == sig["code"]
    # Inspection of the pinned input establishes these instruction boundaries.
    # The length checks include all three exits and the inline piece-bit table.
    assert old[642:648].hex() == "6100028a6744"
    assert old[856:868].hex() == "610001b452804cdf3cfc4e75"
    assert old[610:622].hex() == "3004024088880c4080086714"
    assert old[820:844].hex() == "3204024188880c41800867140c410800670e0c4108086708"
    assert old[1348:1350].hex() == "2242"
    assert all(old[i:i+2].hex() == "2409" for i in (1378, 1442))
    for i, value in ANSWERS.items():
        assert old[i:i+4] == bytes((0x70, value, 0x4e, 0x75))
    image = bytearray()
    labels, jumps, refs = {}, [], []
    prior = {i: rest for i, *rest in sig["refs"]}

    def mark(scope, i):
        assert (scope, i) not in labels
        labels[scope, i] = len(image)

    def fix(op, size, target):
        jumps.append((len(image), size, target))
        image.extend(op)

    def copy(scope, i):
        if i in prior:
            refs.append([len(image), *prior[i]])
        image.extend(old[i:i+2])

    def relative(scope, i):
        word = old[i:i+2]
        table = word.hex() == "c23b"
        loop = word.hex() == "51cf"
        assert table or loop or 0x60 <= word[0] <= 0x6f, (i, word.hex())
        width = 1 if table or (not loop and word[1]) else 2
        end = i+(4 if table or width == 2 else 2)
        target = i+2+int.from_bytes(old[end-width:end], "big", signed=True)
        if target < 0:
            assert i == 704  # rollback jumps back into the unchanged undo prefix
            labels[scope, target] = target
        if i in LONGER and not shared:
            assert word[0] == 0x67 and width == 1
            fix(b"\x67\0\0\0", 2, (scope, target))
        else:
            fix(old[i:end], width, (scope, target))
        return end

    def scan(site):
        i = START
        while i < len(old):
            mark(site, i)
            if i in LOCAL:
                i = relative(site, i)
                continue
            if site and i in ANSWERS:
                v = ANSWERS[i]
                if not fold:
                    copy(site, i)
                    fix(b"\x60\0\0\0", 2, (0, site+4))
                elif site == 642:
                    fix(b"\x60\0\0\0", 2, (0, 648 if v else 716))
                else:
                    image.extend(bytes((0x70, v+1))+old[862:868])
                i += 4
                continue
            if not (site == 856 and fold and i in (1348, 1378, 1442)):
                copy(site, i)
            i += 2

    i = 0
    while i < START:
        mark(0, i)
        if guards and i == 610:
            # BTST #3,D4; BEQ.S after the twelve-byte exact test
            image.extend(bytes.fromhex("08040003670c"))
        if guards and i == 820:
            # MOVE.W D4,D1; ANDI.W #$808,D1; BEQ.S after 24 bytes
            image.extend(bytes.fromhex("3204024108086718"))
        if not shared and i in (642, 856):
            scan(i)
            i = (648 if i == 642 else 868) if fold else i+4
        elif i in OUTER:
            i = relative(0, i)
        else:
            copy(0, i)
            i += 2
    if shared:
        scan(0)
    for pc, size, target in jumps:
        end = pc+(4 if size == 2 or image[pc] == 0xc2 else 2)
        disp = labels[target]-(pc+2)
        assert size != 1 or disp != 0
        image[end-size:end] = disp.to_bytes(size, "big", signed=True)
    return dict(code=hashlib.sha256(image).hexdigest(), size=len(image), refs=refs)


def verify(p, key, parent_hex, kernels):
    expected = relocate(p, bytes.fromhex(parent_hex), key)
    assert kernels == dict(read(ports, p+"-three-panel")["kernels"], make_move_fast=expected), (p, key, expected)
    return expected["size"]


if __name__ == "__main__":
    import play_exit as run
    run.init()
    for key in run.ARMS:
        d = run.folder(PLAYER, key+"-test")
        old = parent(d, PLAYER, original=True)
        print(key, verify(PLAYER, key, old, run.witness(d, PLAYER)))
