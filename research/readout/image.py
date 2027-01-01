"""Build a disposable ROM-only disk with a complete learned readout."""

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from model import HERE, OUT, ROOT, packed, read

FLOPPY = ROOT / "floppy"
sys.path.insert(0, str(FLOPPY))
spec = importlib.util.spec_from_file_location("minimal", FLOPPY / "build.py")
minimal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(minimal)
real_link = minimal.link
real_relocate = minimal.relocate
RELEASE_ELF = minimal.RELEASE / "Heracles-3.6.elf"
ORIGINAL = minimal.RELEASE / "Heracles-3.6.dsk"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def assemble(folder, custom, installer=None):
    assembler = os.getenv("M68K_AS") or shutil.which("m68k-elf-as") or shutil.which("m68k-linux-gnu-as")
    if not assembler:
        candidate = ROOT / "research/live/build/m68k-as.exe"
        if sha(candidate.read_bytes()) != "49fb7f41a35986daea8ea732740e881459cc29ed0f052a5cb6998f1bd6e8f113":
            raise ValueError("Set M68K_AS to a GNU 68000 assembler")
        assembler = candidate
    objects = []
    for name in ("boot", "start"):
        src = (FLOPPY / f"{name}.S").read_text()
        if name == "start" and custom:
            at = "\tmove.l\t%sp,CurStackBase:w"
            assert src.count(at) == 1
            src = src.replace(at, at + "\n" + (installer or (HERE / "install.inc").read_text()))
        target = folder / f"{name}.o"
        subprocess.run([assembler, "-m68000", "-o", target, "-"], input=src, text=True, check=True)
        objects.append(minimal.Elf(target.read_bytes()))
    return objects


def make(model, out):
    out.mkdir(exist_ok=True, parents=True)
    objects = assemble(out, model is not None)
    extra = {}

    def capture(*args):
        result = real_link(*args)
        lookup = result[2]
        for symbol in ["NNUE_B1", "nnue_init", "g_nnue_lut", "g_nnue_heads", "g_nnue_b1",
                       "edge_bank", "capture_bank"]:
            extra[symbol] = lookup(symbol)
        return result

    minimal.BUILD = out
    minimal.assemble = lambda: objects
    minimal.link = capture
    minimal.relocate = lambda elf, base, symbols: real_relocate(elf, base, symbols | extra)
    raw, info = minimal.build(RELEASE_ELF, ORIGINAL, ORIGINAL)
    disk = bytearray(raw)
    if model is not None:
        bias, table, folds = packed(*read(model))
        start = (info["used_bytes"]+1) & ~1
        end = start + len(bias) + len(table)
        blocks = (end+511)//512
        if blocks*512 > minimal.DISK_SIZE or info["heap_start"] >= 0x1F0000:
            raise ValueError("Readout or boot staging does not fit")
        disk[start:end] = bias + table
        boot = real_relocate(objects[0], 0, info["symbols"] | {"DISK_BYTES":blocks*512})
        assert len(boot) == info["loader"]
        disk[:len(boot)] = boot
        info.update(used_bytes=end, used_blocks=blocks, free_bytes=len(disk)-blocks*512,
                    table_start=start, folds=folds, model=sha(model.read_bytes()))
    else:
        assert raw == (FLOPPY / "Heracles-3.6-minimal.dsk").read_bytes()
    info.update(extra=extra, disk_sha256=sha(disk))
    assert len(disk) == minimal.DISK_SIZE
    (out/"guest.dsk").write_bytes(disk)
    (out/"guest.json").write_text(json.dumps(info, indent=2) + "\n")
    return {k:info[k] for k in ("used_bytes","free_bytes","heap_start","disk_sha256")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", help="Name under build/")
    parser.add_argument("--model", type=Path)
    args = parser.parse_args()
    if Path(args.name).name != args.name:
        parser.error("Pass one directory name")
    print(make(args.model, OUT / args.name))
