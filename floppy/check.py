#!/usr/bin/env python3
"""Check the minimal floppy against the ordinary one on the Max Plus emulator.

    python floppy/check.py

Run build.py first. Needs maxplus and the Macintosh Plus ROM (MAXPLUS_EXE, MAXPLUS_ROM).
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
from struct import unpack
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / "heracles/match"), str(ROOT / "heracles/review/measurement/v35/speed")]
import lab
from mac_driver import MAILBOX_MAGIC_HEX, HeraclesMacWorker

RELEASE = ROOT / "heracles/releases/3.6/Heracles-3.6.dsk"
TICKS, FRONT_WINDOW, APPL_ZONE = 0x16A, 0x9D6, 0x2AA


class Worker(HeraclesMacWorker):
    """Also waits for the slower start of the minimal disk, and knows the UI."""

    def _boot_and_find(self):
        for _ in range(200):
            self._cmd("RUN 60")
            found = self._cmd(f"FIND {MAILBOX_MAGIC_HEX}").split()[1]
            if found != "NONE":
                self.mb_addr = int(found, 16)
                self.tt_bytes = self.long(self.mb_addr + 0x38)
                if self.tt_bytes:
                    self.ready = self.long(TICKS)
                    self._cmd("RUN 120")
                    self._cmd("SAVE 0")
                    return
        raise RuntimeError(f"Heracles did not start from {self.disk_path}")

    def long(self, address):
        return unpack(">I", self._peek_bytes(address, 4))[0]

    def screen(self, path):
        path.unlink(missing_ok=True)
        self.snap_pbm(path)
        return path.read_bytes()

    def run(self, ticks):
        self._cmd(f"RUN {ticks}")

    def click(self, x, y):
        for command in (f"MOUSE {x} {y}", "RUN 6", "BUTTON 1", "RUN 6", "BUTTON 0", "RUN 40"):
            self._cmd(command)

    def command_key(self, code):
        for command in ("KEY 55 1", "RUN 4", f"KEY {code} 1", "RUN 4", f"KEY {code} 0", "RUN 4", "KEY 55 0", "RUN 40"):
            self._cmd(command)


def difference(a, b):
    """Bounding box of the pixels that differ between two screens."""
    a, b = a[-512 * 342 // 8:], b[-512 * 342 // 8:]
    rows = [i for i in range(342) if a[i * 64:][:64] != b[i * 64:][:64]]
    if rows:
        columns = [j for j in range(64) if any(a[i * 64 + j] != b[i * 64 + j] for i in rows)]
        return columns[0] * 8, rows[0], columns[-1] * 8 + 8, rows[-1] + 1


def square(name):
    return 48 + 32 * (ord(name[0]) - 97), 292 - 32 * int(name[1]) + 32 - 8


# The parts of the window that do not depend on the speed of the last search
BOARD, STATUS, BUTTONS = (0, 0, 296, 342), (296, 0, 512, 132), (296, 200, 512, 342)


def stable(screen):
    pixels = screen[-512 * 342 // 8:]
    return [b"".join(pixels[y * 64 + x0 // 8:y * 64 + x1 // 8] for y in range(y0, y1))
            for x0, y0, x1, y1 in (BOARD, STATUS, BUTTONS)]


def play(worker, folder, tag):
    """Use the mouse, the menus and the keyboard. Return a screen after each step."""
    screens = {}

    def step(name):
        worker._cmd("MOUSE 500 320")
        worker.run(10)
        screens[name] = worker.screen(folder / f"{tag}-{len(screens)}.pbm")

    step("start")
    for a, b in (("f2", "f3"), ("g2", "g4")):       # book reply, then Qh4 mate
        worker.click(*square(a))
        worker.click(*square(b))
        worker.run(600)
        step(a + b)
    for name, code in (("flip", 3), ("book mode", 11), ("ponder", 35), ("7", 26), ("6", 22), ("new game", 45)):
        worker.command_key(code)
        step("Command " + name)
    worker.command_key(35)                          # ponder off again
    worker.command_key(3)
    # Engine menu, held open, then Flip Board
    # The menu itself is slightly narrower: System 6 replaces the code in ROM that draws it.
    for command in ("MOUSE 98 9", "RUN 6", "BUTTON 1", "RUN 30", "MOUSE 98 46", "RUN 20", "BUTTON 0", "RUN 90"):
        worker._cmd(command)
    step("menu flip")
    worker.click(348, 284)                          # Book button
    step("button")
    worker.command_key(46)                          # Move Now, from the book or a search
    worker.run(900)
    step("Command move now")
    return screens


def quits(worker, folder):
    """Command-Q must eject the disk and restart into the ROM, which asks for a disk."""
    boots = worker.long(TICKS)
    worker.command_key(12)
    worker.run(1500)
    screen = worker.screen(folder / "quit.pbm")[-512 * 342 // 8:]
    # The icon in the middle blinks on a gray desktop. No window, no error code, clock restarted.
    gray = screen[100 * 64:100 * 64 + 8] in (b"\xaa" * 8, b"\x55" * 8)
    return gray and worker.long(FRONT_WINDOW) == 0xFFFFFFFF and worker.long(TICKS) < boots + 1500


def searches(disk, core, workers):
    """Repeat the 299 searches of the release. lab.drive() compares every result."""
    def group(job):
        key, i, nodes, lines, expected = job
        with closing(Worker(str(disk), core=core)) as worker:
            return (key, i), lab.drive(worker, nodes, lines, expected)

    jobs = sorted(lab.groups(lab.MAIN + lab.SPECIAL), key=lambda g: -g[2] * len(g[4]))
    with ThreadPoolExecutor(workers) as pool:
        return lab.summary(dict(pool.map(group, jobs)))[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--disk", type=Path, default=HERE / "Heracles-3.6-minimal.dsk")
    parser.add_argument("--reference", type=Path, default=RELEASE)
    parser.add_argument("--core", choices=("jit", "interp"), default="jit")
    parser.add_argument("-j", type=int, default=4)
    args = parser.parse_args()
    report = json.loads(args.disk.with_suffix(".json").read_text())
    failures = []

    def expect(name, ok, detail=""):
        print(("ok    " if ok else "FAIL  ") + name + (f": {detail}" if detail else ""), flush=True)
        if not ok:
            failures.append(name)

    with TemporaryDirectory() as folder:
        folder = Path(folder)
        with closing(Worker(str(args.reference), core=args.core)) as old, \
                closing(Worker(str(args.disk), core=args.core)) as new:
            free = [w.long(w.long(APPL_ZONE) + 12) for w in (old, new)]
            print(f"ready after {old.ready:,} and {new.ready:,} ticks without disk delays, "
                  f"{free[0]:,} and {free[1]:,} bytes free in memory")
            expect("transposition table", old.tt_bytes == new.tt_bytes == 1 << 20, f"{new.tt_bytes:,} bytes")

            # Code must still be what the disk held. Tables next to it are not all constant.
            s = report["symbols"]
            image = (HERE / "build/image.bin").read_bytes()
            memory = b"".join(new._peek_bytes(a, min(4096, s["CODE_END"] - a))
                              for a in range(s["IMAGE"], s["CODE_END"], 4096))
            expect("code in memory", memory == image[:len(memory)], f"{len(memory):,} bytes")

            before, after = play(old, folder, "old"), play(new, folder, "new")
            for name in before:
                a, b = stable(before[name]), stable(after[name])
                expect(f"screen, {name}", a == b, "" if a == b else str(difference(before[name], after[name])))
            expect("quit", quits(new, folder))

        for name, fen, depth, nodes in (
                ("start", lab.START, 4, 197281),
                ("Kiwipete", "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 3, 97862),
                ("endgame", "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", 3, 2812)):
            with closing(Worker(str(args.disk), core=args.core)) as worker:
                worker.set_fen(fen)
                found = worker.perft(depth)[0]
            expect(f"move generation, {name}", found == nodes, f"{found:,}")

    totals = [searches(disk, args.core, args.j) for disk in (args.reference, args.disk)]
    expect("release searches", totals[0]["nodes"] == totals[1]["nodes"],
           f"{totals[1]['searches']} exact, {totals[1]['ticks']:,} ticks, "
           f"{totals[1]['cps']} counts/s ({100 * (totals[0]['ticks'] / totals[1]['ticks'] - 1):+.2f}% speed)")
    if failures:
        raise SystemExit(f"{len(failures)} checks failed")
    print("All checks passed")


if __name__ == "__main__":
    main()
