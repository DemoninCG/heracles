"""Score .envnet models on the 1,151 independent Reckless+Viridithas 4-ply settled pairs from research/verdicts/."""

import json
import os
from pathlib import Path
import subprocess
import sys
import chess
import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ENGINE = REPO / "heracles/engine"
OUT = HERE / "build"
EXE = OUT / ("verdict_bench.exe" if os.name == "nt" else "verdict_bench")

sys.path.insert(0, str(REPO / "research/verdicts"))
from sample import cases, histories, key, path
from compare import estimates, fmt


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    cc = os.getenv("CC", "gcc")
    subprocess.run([
        cc, "-O3", "-march=native", "-std=gnu11", "-fwrapv",
        "-Wall", "-Wextra", "-Wno-unused-parameter", "-Wno-unused-function",
        "-I", str(HERE), "-I", str(ENGINE), "-DHERACLES_V33",
        str(HERE / "verdict_bench.c"), str(ENGINE / "board.c"), str(ENGINE / "movegen.c"),
        "-o", str(EXE), "-lm",
    ], check=True)


def evaluate(model_paths):
    if not EXE.exists():
        build()
    jobs = histories()
    text = "".join(chess.STARTING_FEN + "\t" + " ".join(line) + "\n" for line in jobs.values())
    p = subprocess.run([str(EXE), *[str(m) for m in model_paths]],
                       input=text, text=True, stdout=subprocess.PIPE, check=True)
    by_key = {k: np.array(json.loads(line)) for k, line in zip(jobs, p.stdout.splitlines(), strict=True)}

    scores = []
    for r, _, _, a, b in cases():
        pair = []
        for e in (a, b):
            k = key(r["past"] + path(e))
            sign = 1 - 2 * (len(path(e)) % 2)
            v = sign * by_key[k]  # (5, n_models)
            assert v[0, 0] == e["h"], (v[0, 0], e["h"])
            pair.append(v)
        scores.append(pair[0] - pair[1])
    delta = np.array(scores)  # (1330, 5, n_models)

    diff, clusters, cell, unchanged = estimates()
    a, b = diff["R12"], diff["V12"]
    use = (np.sign(a) == np.sign(b)) & (np.abs(a) >= 20) & (np.abs(b) >= 20)
    y = 50.0 * (1.0 + np.sign(a)[:, None, None] * np.sign(delta))

    names = ["H3.6", *[Path(m).stem for m in model_paths]]
    print(f"Independent Reckless+Viridithas agreed pairs: {int(use.sum())} / {len(use)} (SEE=True)")
    print(f"{'Model':18s}  {'Static':>6s} {'1-ply':>6s} {'2-ply':>6s} {'3-ply':>6s} {'4-ply':>6s}  {'4-ply vs H3.6 [95%]':>24s}")
    for j, name in enumerate(names):
        acc = y[use, :, j].mean(axis=0)
        marg = y[use, 4, j] - y[use, 4, 0]
        diff_str = "—" if j == 0 else fmt(marg, clusters[use])
        print(f"{name:18s}  {acc[0]:6.2f} {acc[1]:6.2f} {acc[2]:6.2f} {acc[3]:6.2f} {acc[4]:6.2f}  {diff_str:>24s}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--build":
        build()
        sys.argv.pop(1)
    evaluate(sys.argv[1:])
