#!/usr/bin/env python3
"""Verify ports, including the linked 68000 kernels independently of the templates."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np

from history import HERE, FE, digest
from fidelity import ACTIVE, net
from layouts import application, arrays, assembly, engine, header, source
from reference import positions, special
import resources


def macro_bytes(elf, opposed, split):
    sections = subprocess.check_output(["readelf","-SW",elf], text=True).splitlines()
    code, = [s.split(".code00002 ")[1].split() for s in sections if " .code00002 " in s]
    start, offset, size = (int(x,16) for x in code[1:4])
    syms = subprocess.check_output(["nm","-Sn",elf], text=True).splitlines()
    symbol, = [s for s in syms if s.endswith(" T nnue_eval_m68k")]
    pc, length = (int(x,16) for x in symbol.split()[:2])
    assert start <= pc and pc+length <= start+size
    off = pc-start+offset
    body = elf.read_bytes()[off:off+length]
    if opposed:
        prologue = "48e7 3c30 206f 001c 246f 0020 226f 0024 43e9 0100 266f 0028 363c 0100 383c 0202 3a3c ff00"
        restore = "0c3c"
    else:
        prologue = "48e7 3830 206f 0018 246f 001c 226f 0020 266f 0024 363c 0200 383c 0204"
        restore = "0c1c"
    # Decode both repetitions, four unrolls per view, DBRA from #5.
    head = bytes.fromhex(prologue)
    width = 64 if split else 54
    macro = body[len(head)+2:len(head)+2+width]
    loop = bytes.fromhex("7405")+macro*4+bytes.fromhex("51ca")+(-2-4*width).to_bytes(2,"big",signed=True)
    assert body == head+loop+bytes.fromhex("204a")+loop+bytes.fromhex("200b 4cdf "+restore+" 4e75")
    return pc,macro


def updates(dst, checkpoint, opposed):
    exe = dst/"updates"
    subprocess.run(["gcc","-O3","-std=c99","-I",dst/"heracles/engine",HERE/"updates.c","-o",exe],
                   check=True)
    roots = positions()+[s for s in special() if s[0] not in "+?"]
    p = subprocess.run([exe],input=("\n".join(roots)+"\n").encode(),capture_output=True)
    if p.returncode:
        raise RuntimeError(p.stderr.decode())
    w,b,_,_ = net(checkpoint)
    inputs = np.rint(np.vstack((w,b))*128).astype(np.int64)
    inputs[sorted(set(range(768))-set(ACTIVE))] = 0
    expected = inputs[:,::2]*(-2 if opposed else 4)+65536*inputs[:,1::2]*(2 if opposed else 4)
    np.testing.assert_array_equal(np.frombuffer(p.stdout,"<u4"),expected.ravel().astype("u4"))
    fields = "roots rebuilt rejected ep castles promotions white_crossings black_crossings hits".split()
    return dict(zip(fields,map(int,p.stderr.split()),strict=True))


def zone(disk):
    # The resource probe's S arm uses the historical 2 MiB table. Redirect
    # only its input & output paths, never write the archived S workspace.
    saved = resources.OUT
    try:
        with tempfile.TemporaryDirectory() as d:
            resources.OUT = Path(d)
            sub = Path(d)/"S"
            sub.mkdir()
            (sub/"mac.dsk").symlink_to(disk)
            resources.audit("S")
            return json.loads((sub/"resources.json").read_text())
    finally:
        resources.OUT = saved


def check(kind, dst, checkpoint):
    opposed = kind in "XY"
    src = dst/"heracles"
    disk = src/"build/heracles_boot_800k.dsk"
    record = json.loads((HERE/"pilot"/f"{kind}.json").read_text())
    baseline = json.loads((HERE/"pilot/G.json").read_text())
    for suite in ("ordinary","bench"):
        assert record[suite]["host"] == baseline[suite]["host"]
    assert record["disk"] == digest(disk) and record["application"] == application(dst)
    for rel, field, expected in [
        ("mac/m68k_hot.S","asm",assembly(source("A","mac/m68k_hot.S").decode(),kind)),
        ("engine/nnue.c","nnue",engine(source("A","engine/nnue.c").decode(),opposed)),
        ("engine/nnue_data.h","network",header(checkpoint)),
        ("engine/search.c","search",source("A","engine/search.c").decode())]:
        assert record[field] == digest(src/rel) and (src/rel).read_text() == expected
    a = arrays((src/"engine/nnue_data.h").read_text())
    # Sum extrema per bucket: every signed contribution lies between zero
    # and the endpoint W1, including after integer rounding.
    w = a["NNUE_W1"].reshape(8,96)
    bound = max(abs(fn(w,0).sum(1)+a["NNUE_B1"]+8).max() for fn in (np.minimum,np.maximum))
    limit = int((bound+15)//16+11247)
    assert bound < 2**31 and limit < 28872
    elf = src/"build/cmake/Heracles.code.bin.gdb"
    pc,macro = macro_bytes(elf,opposed,kind not in "GR")
    exe = dst/"paircheck"
    subprocess.run(["gcc","-O3","-Wall","-Wextra","-std=c99",HERE/"paircheck.c","-o",exe],check=True)
    proof = subprocess.check_output([exe,"opposed" if opposed else "interleaved",macro.hex()],text=True)
    print(kind,proof.strip(),flush=True)
    info = dict(application=application(dst),elf=digest(elf),pc=pc,macro=macro.hex(),
                proof=proof.strip(),score_bound=limit,updates=updates(dst,checkpoint,opposed),
                observed=zone(disk))
    assert record["disk"] == digest(disk)
    return info


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind",choices=list("GRTUXY"))
    p.add_argument("build",type=Path)
    p.add_argument("result",type=Path)
    p.add_argument("--checkpoint",type=Path,default=FE)
    args = p.parse_args()
    if not __debug__:
        raise RuntimeError("enable assertions")
    result = check(args.kind,args.build.resolve(),args.checkpoint)
    with args.result.open("x") as f:
        json.dump(result,f,indent=2)
        f.write("\n")
