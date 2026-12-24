"""Reproduce the Heracles floppy checks with the sibling chessmaster drivers.

Run with ../chessmaster/.venv/bin/python -B from the repository root.
"""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
LAB = ROOT / "heracles"
SPEED = LAB / "review/measurement/v35/speed"
DRIVERS = ROOT.parent / "chessmaster/eval/scripts"
sys.path[:0] = [str(DRIVERS), str(DRIVERS / "anchor_rr_chess/cm2000macii_plugin")]
import cm2000mac_machine as plus
import cm2000macii_machine as mini_ii
import macii_session as mame_ii

PERFT = [
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", 8902),
    ("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 97862),
    ("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", 2812),
]


def boot(target, work, disk, ram, bios):
    if target == "mame-ii":
        # The II bridge omits the Plus driver's -noautosave. Force a cold boot
        # even if the host MAME config normally resumes a previous session.
        launcher = work / "mame-cold"
        launcher.write_text('#!/bin/sh\nexec /usr/bin/mame "$@" -noautosave '
                            f'-state_directory "$PWD/sta" -diff_directory "$PWD/diff" -bios {bios}\n')
        launcher.chmod(0o700)
        return mame_ii.Session(str(work), str(disk), ram=f"{ram}M", mame=str(launcher))
    if target == "mini-ii":
        return mini_ii.MacIIMachine("ii", str(work), disks=[str(disk)])
    plus.INSTANCE_ROOT = str(work)
    binary = "/usr/bin/mame" if target == "mame-plus" else ROOT.parent / "minivmac-work/bin/mame-minivmac"
    return plus.MacMachine("plus", image=str(disk), mame_bin=str(binary), extra_args=["-ramsize", "4M"])


def play(session):
    def click(x, y):
        if isinstance(session, mame_ii.Session):
            px, py = mame_ii.goto(session, x, y, tries=30)
            if max(abs(x - px), abs(y - py)) > 2:
                raise RuntimeError(f"Pointer missed ({x}, {y}): ({px}, {py})")
            for command in ("BUTTON 1", "RUN 8", "BUTTON 0", "RUN 40"):
                session.cmd(command)
        else:
            session.click(x, y)

    for second, x, y in (("g4", 234, 196), ("a3", 42, 228)):
        if second == "a3":
            click(334, 232)  # New Game
            session.cmd("RUN 130")
            session.cmd("SNAP")
        click(202, 260)  # f2-f3
        click(202, 228)
        session.cmd("RUN 500")
        if second == "g4":
            session.cmd("SNAP")
        click(x, 260)
        click(x, y)
        session.cmd("RUN 530")
        session.cmd("SNAP")


def check_screens(work):
    # Compare board, game status and last move. Depth, score and speed can vary.
    for index, tag in ((2, "mate"), (4, "timed")):
        path, = work.glob(f"**/snap/*/{index:04d}.png")
        reference = ROOT / "research_notes/mac_compatibility/screens" / f"mame-plus-{tag}.png"
        actual = Image.open(path).convert("RGB")
        expected = Image.open(reference).convert("RGB")
        for rect in ((22, 48, 284, 310), (296, 97, 475, 132)):
            if actual.crop(rect).tobytes() != expected.crop(rect).tobytes():
                raise ValueError(f"{tag} screenshot differs from reference: inspect {path}")
        print(f"{tag}: board and reply match")


def check_engine(session, mb):
    def write(offset, data):
        for i, byte in enumerate(data):
            if session.cmd(f"POKE {mb + offset + i:x} {byte:x}") != "OK":
                raise RuntimeError("Mailbox write failed")

    def action(command, fen=None, depth=0, cap=0):
        if fen:
            write(68, fen.encode("ascii") + b"\0")
        write(20, struct.pack(">4I", depth, 0, 0, cap))
        write(12, struct.pack(">I", command))
        session.cmd("RUN 5")
        for _ in range(240):
            if session.cmd(f"PEEK {mb + 15:x} 1") == "PEEK 00":
                break
            session.cmd("RUN 60" if command in (3, 5) else "RUN 6")
        out = bytes.fromhex(session.cmd(f"PEEK {mb:x} 68").split()[1])
        if struct.unpack_from(">II", out, 12) != (0, 2):
            raise RuntimeError(f"Mailbox command {command} failed or timed out: {out.hex()}")
        move = out[60:68].split(b"\0")[0].decode("ascii")
        return [move, *struct.unpack_from(">i3I", out, 40)]

    for fen, expected in PERFT:
        action(1, fen)
        result = action(5, depth=3)
        print("perft", result[3:], "expected", expected)
        if result[3] != expected:
            raise ValueError(f"Perft mismatch: {fen}")
    suites = json.loads((SPEED / "results/suites-x1.json").read_bytes())
    ordinary = next(s for s in suites if s["key"] == "ordinary")
    refs = json.loads((SPEED / "results/swift_jit_bench.json").read_bytes())["rows"]
    counts = ticks = 0
    for i in (12, 0, 18, 27):
        action(4)  # new game clears search history and transposition table
        action(1, ordinary["lines"][i])
        result = action(3, cap=102400)
        expected = refs[f"ordinary/{i}"][0]
        print("ordinary", i, result, "Max Plus", expected)
        if result[:4] != expected[:4]:
            raise ValueError(f"Search mismatch: ordinary/{i}")
        counts += result[3]
        ticks += result[4]
    print(f"{counts} counts in {ticks} ticks, {60 * counts / ticks:.2f} counts/s")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=("mame-plus", "mini-plus", "mame-ii", "mini-ii"))
    parser.add_argument("--ram", type=int, choices=(1, 2, 4, 8), help="MiB on MAME II only (default 8)")
    parser.add_argument("--rev-a", action="store_true", help="use the earlier ROM on MAME II")
    parser.add_argument("--only", choices=("play", "engine"), help="default: both")
    args = parser.parse_args()
    if (args.ram or args.rev_a) and args.target != "mame-ii":
        parser.error("--ram and --rev-a are only supported on mame-ii")
    ram = args.ram or (8 if args.target.endswith("-ii") else 4)
    os.environ.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", CM_RTE_STRICT="1",
                      CM_KEEP_INSTANCE="1", MVM_MULT="1.0")
    work = Path(tempfile.mkdtemp(prefix="heracles-mac-")).resolve()
    print("Private disk copy and screenshots:", work, flush=True)
    os.chdir(work)
    disk = work / "mac.dsk"
    shutil.copyfile(LAB / "build/fast35/final33/mac.dsk", disk)
    manifest = json.loads((SPEED / "final33/evidence/engine.json").read_bytes())
    if hashlib.sha256(disk.read_bytes()).hexdigest() != manifest["disk"]:
        raise ValueError("Disk differs from candidate manifest")
    with closing(boot(args.target, work, disk, ram, "original" if args.rev_a else "default")) as session:
        session.cmd("RUN 5100")
        session.cmd("SNAP")
        dump = work / "ram"
        session.cmd(f"DUMP 0 {ram << 20} {dump}")
        data = dump.read_bytes()
        dump.unlink()
        mb = data.find(b"HRC1MAIL\0\0\0\1")
        if mb < 0:
            session.cmd("RUN 2400")
            session.cmd("SNAP")
            raise SystemExit("No mailbox at boot. Inspect the two screenshots.")
        tt = struct.unpack_from(">I", data, mb + 56)[0]
        print(f"Mailbox {mb:#x}, TT {tt} bytes")
        if tt != 1 << 20:
            raise ValueError("Unexpected transposition table size")
        if args.only != "engine":
            play(session)
        if args.only != "play":
            check_engine(session, mb)
    if args.only != "engine":
        check_screens(work)


if __name__ == "__main__":
    main()
