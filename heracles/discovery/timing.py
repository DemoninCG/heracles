#!/usr/bin/env python3
"""D03. Single-macro variants in disposable trees. Store traces, not disk images."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from history import HERE, ROOT
import build
from build import digest, HOME, OUT
from handoff import application, manifest, rebuild, verify
from reference import compare, GOLDEN


def rotate(text):
    start = text.index("\t.macro\tNE_PAIR_Q128\n")
    end = text.index("\t.endm", start)
    macro = text[start:end]
    before, high = macro.split("\tbmi.s\t.Lq_nohi_\\@\n")
    high, low = high.split("\tbra.s\t.Lq_nx_\\@\n.Lq_nohi_\\@:\n")
    low, advance = low.split(".Lq_nx_\\@:\n")
    return (text[:start]+before+"\tbpl.s\t.Lq_high_\\@\n"+low+
            "\tbra.s\t.Lq_nx_\\@\n.Lq_high_\\@:\n"+high+".Lq_nx_\\@:\n"+advance+text[end:])


def variant(name, kind):
    subprocess.run(["sha256sum", "-c", "--quiet", "heracles/trials/golden/sources.sha256"],
                   cwd=ROOT, check=True)
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as scratch:
        src = Path(scratch)
        for sub in ("engine", "mac"):
            shutil.copytree(HOME/sub, src/sub)
        asm = src/"mac/m68k_hot.S"
        old = asm.read_text()
        if kind == "rotate":
            asm.write_text(rotate(old))
        elif kind == "pad":
            marker = "\t.globl\tnnue_eval_m68k\n"
            assert old.count(marker) == 1
            asm.write_text(old.replace(marker, "\t.word\t0x4e71\n"+marker))
        # The build module copies sources from HOME. The recipe and all
        # verification inputs still come from the frozen handoff module.
        build.HOME = src
        try:
            rebuild(name, "SprintAD", True, [])
        finally:
            build.HOME = HOME
    if kind == "ref":
        verify(name, "SprintAD")


def linked(src):
    elf = src/"heracles/build/cmake/Heracles.code.bin.gdb"
    headers = subprocess.check_output(["readelf", "-SW", elf], text=True).splitlines()
    code, = [s.split(".code00002 ")[1].split() for s in headers if " .code00002 " in s]
    start, offset, size = (int(x, 16) for x in code[1:4])
    section = elf.read_bytes()[offset:offset+size]
    syms = subprocess.check_output(["nm", "-Sn", elf], text=True).splitlines()
    symbol, = [s for s in syms if s.endswith(" T nnue_eval_m68k")]
    pc, length = (int(x, 16) for x in symbol.split()[:2])
    pos = pc-start
    body = section[pos:pos+length]
    # Both unrolled loops must consist of identical copies of the checked
    # instructions, and six trips from MOVEQ #5 through the same DBRA.
    assert length == 482 and pos >= 0
    assert body[:30] == bytes.fromhex("48e7 3830 206f 0018 246f 001c 226f 0020 266f 0024 363c 01fc 383c 0200 7405")
    assert body[246:254] == bytes.fromhex("51ca ff26 204a 7405")
    assert body[-12:] == bytes.fromhex("51ca ff26 200b 4cdf 0c1c 4e75")
    macro = body[30:84]
    assert body[30:246] == body[254:-12] == macro*4
    return pc, section[:pos]+section[pos+length:], macro


def identity(name):
    src = OUT/name
    data = manifest(src)
    expected = json.loads((GOLDEN/"builds.json").read_text())["SprintAD"]
    assert data["uci"] == expected["uci"] and data["flags"] == expected["flags"]
    assert digest(src/"mac.dsk") == data["disk"] and (src/"mac.dsk").stat().st_size == 819200
    assert data["free"] >= 0
    for key, f in [("network", "nnue_data.h"), ("book", "book_data.h")]:
        assert digest(src/"heracles/engine"/f) == expected[key]
    pc, _, macro = linked(src)
    return dict(name=name, pc=pc, macro=macro.hex(), application=application(src),
                disk=data["disk"], free=data["free"], uci=data["uci"],
                elf=digest(src/"heracles/build/cmake/Heracles.code.bin.gdb"),
                asm=digest(src/"heracles/mac/m68k_hot.S"))


def validate(ref, candidate, pad):
    verify(ref, "SprintAD")
    pc, rest, old = linked(OUT/ref)
    newpc, newrest, new = linked(OUT/candidate)
    padpc, _, placebo = linked(OUT/pad)
    assert newpc == pc and newrest == rest and new != old
    assert padpc == pc+2 and placebo == old
    for name in [ref, candidate, pad]:
        print(identity(name))
    exe = OUT/candidate/"paircheck"
    subprocess.run(["gcc", "-std=c99", "-O3", "-Wall", "-Wextra", HERE/"paircheck.c",
                    "-o", exe], check=True)
    subprocess.run([exe, old.hex(), new.hex()], check=True)


def measure(name, target, interp):
    data = identity(name)
    data["core"] = "interp" if interp else "jit"
    suites = compare(name, "SprintAD", False, True, interp)
    assert len(suites) == 5
    data["ticks"] = {k: s["ticks"] for k, s in
                     zip(("ordinary", "64", "1024", "16384", "late"), suites)}
    assert identity(name) == {k: v for k, v in data.items() if k not in ("core", "ticks")}
    with target.open("x") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    actions = p.add_subparsers(dest="action", required=True)
    make = actions.add_parser("build")
    make.add_argument("name")
    make.add_argument("kind", choices=["ref", "rotate", "pad"])
    test = actions.add_parser("validate")
    test.add_argument("names", nargs=3, metavar="NAME")
    run = actions.add_parser("measure")
    run.add_argument("name")
    run.add_argument("file", type=Path)
    run.add_argument("--interp", action="store_true")
    args = p.parse_args()
    if not __debug__:
        raise RuntimeError("enable assertions")
    if args.action == "build":
        variant(args.name, args.kind)
    elif args.action == "validate":
        validate(*args.names)
    else:
        measure(args.name, args.file, args.interp)
