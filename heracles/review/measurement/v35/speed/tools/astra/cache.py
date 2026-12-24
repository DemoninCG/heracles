"""Compare the full evaluation cache after every search on two unmodified disks.

Run with the same Python as check.py. Optional arguments are two build
directories, each containing mac.dsk and the corresponding mac.elf.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import subprocess

from check import FAST, lab


def cache_layout(directory):
    # Retro68 relocates the mailbox (.data) and cache (.bss) together.
    symbols = {}
    elf = directory / "mac.elf"
    if not elf.exists():
        elf = directory / "heracles/build/cmake/Heracles.code.bin.gdb"
    lines = subprocess.check_output(["nm", "-Sn", elf], text=True)
    for line in lines.splitlines():
        parts = line.split()
        if len(parts) == 4 and parts[3] in ("g_mailbox", "g_eval_tt"):
            symbols[parts[3]] = (int(parts[0], 16), int(parts[1], 16))
    address, size = symbols["g_eval_tt"]
    if size != 524288:
        raise ValueError(f"Unexpected evaluation cache size: {size}")
    return address - symbols["g_mailbox"][0], size


class Disk(lab.HeraclesMacWorker):
    def __init__(self, directory, core="jit"):
        offset, self.size = cache_layout(directory)
        super().__init__(str(directory / "mac.dsk"), core=core)
        self.address = self.mb_addr + offset
        if self.address + self.size > 4194304:
            raise ValueError("Cache is outside the emulated 4 MiB")
        self.tables = []

    def search(self, *args, **kwargs):
        result = super().search(*args, **kwargs)
        self.tables.append(b"".join(self._peek_bytes(self.address + i, 4096)
                                    for i in range(0, self.size, 4096)))
        return result


def compare(args):
    a, b, groups = args
    total = used = 0
    with closing(Disk(a)) as reference, closing(Disk(b)) as candidate:
        for key, i, cap, lines, want in groups:
            for disk in (reference, candidate):
                disk.tables.clear()
                lab.drive(disk, cap, lines, want)
                if len(disk.tables) != len(want):
                    raise AssertionError((key, i, len(disk.tables)))
            for j, (left, right) in enumerate(zip(reference.tables, candidate.tables)):
                if left != right:
                    slot = next(k // 4 for k in range(len(left)) if left[k] != right[k])
                    raise AssertionError((key, i, j, "different cache slot", slot))
                if len(left) != reference.size:
                    raise AssertionError("short read")
                # Key = hash_hi | 1; an even nonzero key would indicate a bad address.
                keys = left[1::4]
                if any(k and not k & 1 for k in keys):
                    raise AssertionError((key, i, j, "invalid key"))
                used += len(keys) - keys.count(0)
                total += 1
    return total, used


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", nargs="?", type=Path, default=FAST / "out/astra-base")
    parser.add_argument("candidate", nargs="?", type=Path, default=FAST / "out/astra-combined")
    parser.add_argument("-j", type=int, choices=(1, 2, 3), default=3, help="Emulator pairs")
    args = parser.parse_args()
    groups = lab.groups(lab.MAIN + lab.SPECIAL)
    groups.sort(key=lambda g: -g[2] * len(g[4]))
    jobs = [(args.reference, args.candidate, groups[i::args.j]) for i in range(args.j)]
    with ThreadPoolExecutor(max_workers=args.j) as pool:
        results = list(pool.map(compare, jobs))
    total, used = map(sum, zip(*results))
    if not used:
        raise AssertionError("No live entries found")
    print(f"{total} search results and 512 KiB cache snapshots identical, {used} live entries in total")


if __name__ == "__main__":
    main()
