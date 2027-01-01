"""Build the tunable RC32+E player.

    python -B research/search37/make.py            # profile-guided, about a minute
    python -B research/search37/make.py --c4       # build/c4.exe: the frozen player's source and network, before settings.json
    python -B research/search37/make.py --trace    # also build/trace.exe, for siblings.py
    python -B research/search37/make.py --check    # also build/check.exe, which rebuilds every key and score
"""

import gzip
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ENGINE, SIMPLE, OUT = ROOT / "heracles/engine", ROOT / "research/simple", HERE / "build"
EXE = OUT / "engine.exe"
FLAGS = ["-std=gnu11", "-O3", "-march=native", "-fwrapv", "-w", "-DHERACLES_V33", "-DC3=3", "-static", "-Wl,--stack,33554432"]


def network(header):
    """Compiler flags that put another nnue_data_v33.h in the place of the shipped one."""
    if not header:
        return ['-DNETWORK="nnue.c"']
    folder = OUT / f"net-{Path(header).name.split('.')[0]}"
    folder.mkdir(exist_ok=True)
    (folder / "nnue_data_v33.h").write_bytes(Path(header).read_bytes())
    (folder / "nnue_other.c").write_bytes((ENGINE / "nnue.c").read_bytes())       # it looks beside itself first
    return ['-DNETWORK="nnue_other.c"', "-I", folder]


def gcc(exe, *more, header=None):
    subprocess.run(["gcc", *FLAGS, *more, *network(header), "-I", OUT, "-I", SIMPLE, "-I", ENGINE, HERE / "engine.c", "-o", exe], check=True)


def prepare():
    OUT.mkdir(exist_ok=True)
    text = (ENGINE / "eval.c").read_text(encoding="utf8")
    for old, new in (("#define EVAL_TT_MASK (EVAL_TT_SIZE - 1u)", "static uint32_t g_eval_mask = 65535u;\n#define EVAL_TT_MASK g_eval_mask"),
                     ("        Score sc = nnue_eval_board(b);", "        ++g_misses;\n        Score sc = static_score(b);")):
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    (OUT / "eval_masked.inc").write_text("static unsigned g_misses;\n"+text, encoding="utf8")


def exercise(exe):
    """Typical work for the profile: a few archived games."""
    p = subprocess.Popen([exe, "16384"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
    p.stdout.readline()
    with gzip.open(ROOT / "research/referee/starts.jsonl.gz", "rt") as f:
        starts = {r["id"]: r["fen"] for r in map(json.loads, f)}
    with gzip.open(ROOT / "research/bigdata/matches/RC32E_PR976_65k.jsonl.gz", "rt") as f:
        rows = [json.loads(s) for s in f][100:106]
    for r in rows:
        line = []
        p.stdin.write("new\n")
        p.stdin.flush()
        p.stdout.readline()
        for t in r["games"][0][2]:
            p.stdin.write(starts[r["id"]]+("\t"+" ".join(line) if line else "")+"\n")
            p.stdin.flush()
            p.stdout.readline()
            line.append(t[0])
    p.stdin.write("quit\n")
    p.stdin.flush()
    p.wait()


def build(exe=EXE, header=None, *more):
    """header: a different nnue_data_v33.h, for network variants."""
    # Relative names throughout: gcc mangles a profile path that contains a drive letter.
    work = OUT / f"pgo-{exe.stem}"
    work.mkdir(exist_ok=True)
    for old in work.glob("engine.gcda"):
        old.unlink()
    include = [*more, *network(header), "-I", OUT, "-I", SIMPLE, "-I", ENGINE]

    def step(*flags):
        subprocess.run(["gcc", *FLAGS[:-2], *flags, *include, "-c", HERE / "engine.c", "-o", "engine.o"], check=True, cwd=work)
    step("-fprofile-generate", "-fprofile-update=single")
    subprocess.run(["gcc", *FLAGS[-2:], "-fprofile-generate", "engine.o", "-o", "first.exe"], check=True, cwd=work)
    exercise(work / "first.exe")
    assert (work / "engine.gcda").exists(), "no profile was written"
    step("-fprofile-use", "-fprofile-partial-training")
    subprocess.run(["gcc", *FLAGS[-2:], "engine.o", "-o", exe], check=True, cwd=work)
    print("built", exe.relative_to(ROOT))


if __name__ == "__main__":
    prepare()
    if "--trace" in sys.argv:
        gcc(OUT / "trace.exe", "-DTRACE")
        print("built trace.exe")
    if "--check" in sys.argv:
        gcc(OUT / "check.exe", "-DCHECK_KEYS")
        print("built check.exe")
    if "--c4" in sys.argv:
        build(OUT / "c4.exe", HERE / "c4/X2_WISE_P17_G2.nnue_data_v33.h")
        sys.exit()
    names = [a[7:] for a in sys.argv if a.startswith("--name=")]     # leave engine.exe alone while a match uses it
    build(OUT / f"{names[0]}.exe" if names else EXE)
