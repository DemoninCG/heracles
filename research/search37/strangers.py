"""Fetch engines that are not Heracles, from their authors' own releases.

    python -I -B research/search37/strangers.py

Stockfish 19 is checked against the SHA-256 that GitHub publishes for it. Ethereal
12.00 (2020, a hand-written evaluation, no network) is older than those digests;
its hash is only recorded, so that every later run uses the same file. The other six
are near 3.6 on the CCRL 40/15 list; four are the very versions that the rating
project's gauntlet used (Topple there was 0.3.3, Monolith 1.0). They turned out to
need one to two million nodes a move to match 65,536 counts of Heracles, too slow for
large matches. The last three are strong modern engines that match it with few nodes.
"""

import hashlib
import io
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

HOME = Path(__file__).resolve().parent / "build/strangers"
SOURCES = {
    "stockfish-19": ("https://github.com/official-stockfish/Stockfish/releases/download/sf_19/stockfish-windows-x86-64-universal.zip",
                     "3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7"),
    "ethereal-12.00": ("https://github.com/AndyGrant/Ethereal/releases/download/V12.00/Ethereal12.00-x64-popcnt.exe", None),
    "zevra-2.5": ("https://github.com/sovaz1997/Zevra2/releases/download/v2.5/zevra_popcnt.exe", None),
    "wyldchess-1.51": ("https://github.com/Mk-Chan/WyldChess/releases/download/v1.51/WyldChess_v1.51_win64.zip", None),
    "blunder-8.5.5": ("https://github.com/deanmchris/blunder/releases/download/v8.5.5/blunder-8.5.5.zip", None),
    "loki-3.5.0": ("https://github.com/BimmerBass/Loki/releases/download/v3.5.0/Loki3.5.0-x64.exe", None),
    "topple-0.3.5": ("https://github.com/konsolas/ToppleChess/releases/download/v0.3.5/Topple_v0.3.5_nehalem.exe", None),
    "monolith-1.02": ("https://github.com/cimarronOST/Monolith/releases/download/v1.02/Monolith_1_x64_popcnt.exe", None),
    "clover-9.1": ("https://github.com/lucametehau/CloverEngine/releases/download/v9.1/Clover.9.1-avx2.exe",
                   "b82602dc70a0105cd4110920f69ec7c7c1fd67c7d99cf19174b4dbbd0ac9e394"),
    "igel-3.9.0": ("https://github.com/vshcherbyna/igel/releases/download/3.9.0/igel-x64_popcnt_avx2_3_9_0.zip",
                   "ac29136034a34faebd53269a214cabbfe94107fe3c1e6709b545a1ba8f5aed58"),
    "monolith-3": ("https://github.com/cimarronOST/Monolith/releases/download/v3/Monolith-windows-x86-64.exe",
                   "90553aa49034890692346d6789ed2fa650d79549faa688f026c7bc8b6561b789")}


def main():
    for name, (url, wanted) in SOURCES.items():
        folder = HOME / name
        exe = folder / f"{name}.exe"
        if not exe.exists():
            folder.mkdir(parents=True, exist_ok=True)
            assert not any(folder.iterdir()), folder
            with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=300) as r:
                data = r.read()
            got = hashlib.sha256(data).hexdigest()
            assert wanted in (None, got), (name, got)
            print(name, "download", got, "as published" if wanted else "(no published hash)")
            if url.endswith(".zip"):
                with ZipFile(io.BytesIO(data)) as z:
                    found = [i for i in z.infolist() if i.filename.lower().endswith(".exe")]
                    print([i.filename for i in found])
                    # several builds in one archive: the one for ordinary 64-bit processors with popcount
                    good = [i for i in found if not any(w in i.filename.lower() for w in ("bmi", "pext", "nopop", "old", "32", "386"))]
                    member = (good or found)[0]
                    data = z.read(member)
            exe.write_bytes(data)
        print(name, "program", hashlib.sha256(exe.read_bytes()).hexdigest(), exe.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
