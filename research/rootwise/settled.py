"""Resolve captures at every collected board under both judges, in parallel.

    python -B research/rootwise/settled.py
"""

from concurrent.futures import ThreadPoolExecutor
import gzip
import subprocess

from classes import groups
from make import NET, OUT

FILE = OUT / "settled.txt.gz"


def run(fens):
    out = subprocess.run([OUT / "player.exe", NET, "settle"], input="\n".join(fens)+"\n", text=True,
                         capture_output=True, check=True, creationflags=0x4000).stdout.splitlines()
    assert len(out) == len(fens)
    return out


def main():
    trees = groups()
    fens = [r[3] for rows in trees for r in rows]
    size = len(fens)//60+1
    with ThreadPoolExecutor(3) as pool:
        lines = [s for part in pool.map(run, [fens[i:i+size] for i in range(0, len(fens), size)]) for s in part]
    flat = [r for rows in trees for r in rows]
    pairs = [(*map(int, s.split()[:2]), r[1], r[2]) for s, r in zip(lines, flat)]
    assert all(a == c for a, _, c, _ in pairs), "H must match the live search"
    # The FEN drops the halfmove clock, which Stockfish (not H) reads.
    gap = sorted(abs(b-d) for _, b, _, d in pairs)
    print(len(lines), "boards; S without the clock differs by", gap[len(gap)//2], "cp (median),", gap[len(gap)*99//100], "(99%)")
    with gzip.open(FILE, "wt") as f:
        f.write("\n".join(lines)+"\n")


if __name__ == "__main__":
    main()
