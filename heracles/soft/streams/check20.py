"""Verify inline fragments under GCC's register assignment, then check the complete generator."""
from contextlib import closing
import re
import subprocess as sp
import sys

from scout20 import (HERE, OUT, KEY, PLAYER, WIDE, b, digest, fixed, gates, lab, load,
                     parent, prev, read, save)
import grow20


def arm(k):
    return "p1-P20-"+k


def folder(p, k):
    return lab.directory(p, arm(k))


def init():
    b.weave.guarded()
    lab.OUT = lab.disks.OUT = gates.OUT = OUT
    lab.sources = lambda p, k, root: parent.extract(p, KEY, root)
    lab.init()
    for p in (PLAYER, WIDE):
        path = lab.directory(p, "control")
        path.mkdir(exist_ok=True)
        fixed(path/"screen.json", read(parent, p+"-"+KEY+"-panel")["panel"])


def transform(plan, key):
    def apply(src):
        assert grow20.generate(src, plan, key) == plan["files"][key]
    return apply


def challenge(plan, key):
    def apply(src):
        path = src/"engine"/plan["sites"][0]["file"]
        old = path.read_text()
        name, = {s["function"] for s in plan["sites"]}
        assert name == "movegen_quiet"
        start = old.index("int "+name+"(")
        body = old[start:old.index("\n}", start)+2].replace(name+"(", "old_quiets(")
        transform(plan, key)(src)
        with path.open("a") as f:
            f.write("\n#ifdef __m68k__\n__attribute__((noinline, noclone))\n"+body+"\n#endif\n")
        b.checks.test_disk(src, "entries")
        # Re-use P19's constructed boards. Here the oracle is the original
        # portable quiet generator and includes the unmodified pawn code.
        test = (prev.HERE/"oracle.c").read_text()
        test = test[test.index("static int stencil_cases"):]
        test = test.replace("portable_gen(", "old_quiets(").replace("dirty_gen(&b, actual+1, -1)",
                                                                    "dirty_quiets(&b, actual+1)")
        lab.edit(src/"engine/search.c", (b.checks.HERE/"entries.c").read_text(),
                 (HERE/"guest20.c").read_text().replace("static int compare20", test+"\nstatic int compare20"))
        abi = (prev.HERE.parent/"lasso/abi.S").read_text()
        # The hand-written make and tactical routines also preserve D2.
        # Both the original and generated C functions use the Retro68 C
        # contract instead. Keep the poison, skip that comparison only.
        tail = abi[abi.index(".abi_check:"):]
        tail = tail.replace("lea .abi_pattern(%pc),%a0", "lea .abi_pattern+4(%pc),%a0")
        tail = tail.replace("lea (%sp),%a1\n\tmoveq #8,%d1", "lea 4(%sp),%a1\n\tmoveq #7,%d1")
        assert ".abi_pattern+4" in tail and "moveq #7" in tail
        with (src/"mac/m68k_hot.S").open("a") as f:
            f.write("""
	.text
	.align 2
	.globl dirty_quiets
dirty_quiets:
	movem.l %d2-%d7/%a2-%a6,-(%sp)
	movem.l .abi_pattern(%pc),%d2-%d7/%a2-%a4
	move.l 52(%sp),-(%sp)
	move.l 52(%sp),-(%sp)
	jsr movegen_quiet
	addq.l #8,%sp
"""+tail)
    return apply


def check_bytes(raw, site, mode):
    """Read only register fields from the linked words. Rebuild every other bit."""
    regs = {}
    image = bytearray()
    assert len(raw) % 2 == 0

    def word(off=0):
        i = len(image)+off
        return int.from_bytes(raw[i:i+2], "big")

    def reg(name, shift=0, off=0):
        n = word(off) >> shift & 7
        if name in regs:
            assert regs[name] == n
        else:
            assert n not in [x for r, x in regs.items() if r[0] == name[0]]
            assert name[0] == "d" or n != 7
            regs[name] = n
        return n

    def put(*nums):
        for x in nums:
            image.extend((x & 65535).to_bytes(2, "big"))

    def emit(live):
        if mode == "walk":
            if live:
                temp = reg("dt", 9)
                put(0x3000+512*temp+regs["dy"])
            else:
                temp = regs["dy"]
            put(0xd040+513*temp)
            put(0x3030+512*temp+reg("at"), temp << 12)
            put(0x8040+512*temp+regs["dx"])
            put(0x30c0+512*reg("ao", 9)+temp)
        else:
            assert site["wire"]["rule"] == ["y", "x"]
            for r in ("dy", "dx"):
                put(0x10c0+512*reg("ao", 9)+reg(r))

    if mode == "leaf":
        emit(False)
    elif site["kind"] == "leap":
        put(0x41f0+512*reg("ab", 9)+reg("as"), reg("dx", 12, 2) << 12)
        for step in site["tables"][site["table"]]:
            put(0x4a28+regs["ab"], step, 0x6600+(14 if mode == "walk" else 8))
            put(0x7000+512*reg("dy", 9)+(step & 255))
            put(0xd040+512*regs["dy"]+regs["dx"])
            emit(False)
    else:
        put(0x1018+512*reg("ds", 9)+reg("ad"))
        put(0x4880+regs["ds"])
        put(0x3000+512*reg("dy", 9)+reg("dx"))
        def probe():
            put(0xd040+512*regs["dy"]+regs["ds"])
            put(0x4a30+reg("as"), regs["dy"] << 12)
        probe()
        put(0x6600+(20 if mode == "walk" else 12))
        start = len(image)
        emit(True)
        probe()
        put(0x6700+((start-len(image)-2) & 255))
        put(0x51c8+reg("dn"), -len(image)-2)
    assert image == raw, (regs, image.hex(), raw.hex())
    return regs


def windows(d, plan, key):
    name, = {s["function"] for s in plan["sites"]}
    base, raw = lab.binary(d, name)
    elf = d/"heracles/build/cmake/Heracles.code.bin.gdb"
    labels = {}
    for line in sp.check_output(["nm", "-n", elf], text=True).splitlines():
        if m := re.fullmatch(r"([0-9a-f]+) [tT] p20_(\d+)_(\d+)_(begin|end)", line):
            pair = labels.setdefault((int(m[2]), m[3]), {})
            assert m[4] not in pair
            pair[m[4]] = int(m[1], 16)-base
    assert {i for i, _ in labels} == set(plan["arms"][key]), labels
    result = []
    for (i, _), window in sorted(labels.items(), key=lambda v: v[1]["begin"]):
        a, z = window["begin"], window["end"]
        assert 0 <= a < z <= len(raw) and not a % 2
        assert not result or a >= result[-1]["end"]
        regs = check_bytes(raw[a:z], plan["sites"][i], key)
        result.append(dict(index=i, **window, regs=regs, code=raw[a:z].hex()))
    return dict(windows=result, size=len(raw))


def signature(d, plan):
    """Check all bytes of the C function including relocated calls and data references."""
    name, = {s["function"] for s in plan["sites"]}
    result = b.checks.normalized(d, name)
    elf = d/"heracles/build/cmake/Heracles.code.bin.gdb"
    syms = {int(f[0], 16): f[3] for line in sp.check_output(["nm", "-Sn", elf], text=True).splitlines()
            if len(f := line.split()) == 4 and f[2] in ("d", "D", "r", "R")}
    raw = lab.binary(d, name)[1]
    tables = {s["tab"] for s in plan["sites"]} | {t for s in plan["sites"] for t in s["tables"]}
    for ref in result["refs"]:
        i = ref[0]
        if ref[1] == ".data":
            target = syms[int.from_bytes(raw[i:i+4], "big")]
            assert target in tables
            ref[1:] = [target]
        else:
            assert ref[1:] == ["is_square_attacked"]
    return result


def exercise(d):
    results = {}
    with closing(lab.bench.guest.HeraclesMacWorker(str(d/"mac.dsk"), core="interp")) as w:
        union = 0
        for fen in b.checks.CASES:
            w.set_fen(fen)
            n = w.perft(1)[0]
            lists, flags = n & 4095, n >> 12
            assert lists > 1, (fen, n)
            results[fen] = [lists, flags]
            union |= flags
        assert union == 31, results
        synthetic = [w.perft(i)[0] for i in (2, 3)]
        assert synthetic == [1280, 1280], synthetic
    return dict(cases=results, synthetic=synthetic)


def oracle(p, plan, key):
    d = folder(p, key+"-cabi")
    build = lab.build(p, arm(key+"-cabi"), challenge(plan, key))
    linked = windows(d, plan, key)
    path = d/"oracle.json"
    if not path.exists():
        tests = exercise(d)
        save(path, dict(build=build, linked=linked, tests=tests))
    record = load(path)
    assert record == dict(build=build, linked=linked, tests=record["tests"])
    print(p, key, len(linked["windows"]), "linked instances", record["tests"], flush=True)
    return record


if __name__ == "__main__":
    init()
    plan = load(OUT/"plan.json")
    for key in sys.argv[1:]:
        oracle(PLAYER, plan, key)
