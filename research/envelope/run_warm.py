"""Warm-start conventional ROM-floppy upgrades directly from Heracles 3.6's x1.net
and fine-tune on phase-balanced SF19 1000-node searched labels (plus static-SF19 control),
then verify on independent 4-ply verdicts and live 16k matches vs shipped Heracles 3.6."""

import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_ladder as RL

TRAIN_EXE = HERE / "build/train_env.exe"
CAL_EXE = HERE / "build/check_tempo.exe"
INIT_NET = HERE / "models/x1_check.envnet"
DATA_STATIC = HERE / "data/env_data.bin"
DATA_SEARCH = HERE / "data/env_searched.bin"
MODELS = HERE / "models"

SPECS = [
    # (name, data, feat, head, epochs, lr, wd_delta, sparse, clocks)
    ("W0_static",  DATA_STATIC, "plain",   "linear",  5, 0.0005, 0.005, 0.50e-6,  8800),
    ("W0_search",  DATA_SEARCH, "plain",   "linear", 15, 0.0006, 0.005, 0.50e-6,  8800),
    ("W2a_KB4P",   DATA_SEARCH, "kb4p",    "linear", 15, 0.0008, 0.010, 0.50e-6,  9300),
    ("W3_H112_L2", DATA_SEARCH, "plain",   "l2",     15, 0.0008, 0.005, 0.25e-6, 11660),
    ("W5a_H112_T", DATA_SEARCH, "plain+t", "linear", 15, 0.0008, 0.010, 0.50e-6, 10000),
    ("W2b_KB8",    DATA_SEARCH, "kb8",     "linear", 12, 0.0008, 0.040, 0.50e-6, 10250),
]


def main():
    paths = []
    for name, data, feat, head, ep, lr, wdd, sp, clk in SPECS:
        out = MODELS / f"{name}.envnet"
        log = MODELS / f"{name}.log"
        print(f"\n=== Warm-start {name} ({feat}/{head}, data={data.name}, ep={ep}) ===", flush=True)
        bs = 8192 if data == DATA_STATIC else 2048
        cmd = [
            str(TRAIN_EXE), "--data", str(data), "--init", str(INIT_NET), "--save", str(out),
            "--feat", feat, "--head", head, "--H", "112",
            "--epochs", str(ep), "--batch", str(bs), "--avg", "5",
            "--lr", str(lr), "--lrmin", "0.00002", "--wd", "0.0005", "--wd-delta", str(wdd),
            "--sparse", str(sp), "--qat-l1", "1", "--threads", "2", "--seed", "7",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=True)
        print(res.stdout, end="", flush=True)
        cal = subprocess.check_output([str(CAL_EXE), str(DATA_STATIC), str(out), str(out)], text=True)
        print(cal, end="", flush=True)
        log.write_text(res.stdout + "\n" + cal, encoding="utf-8")
        paths.append(str(out))

    print("\n=== 4-ply independent verdicts (warm-started models vs H3.6) ===", flush=True)
    subprocess.run([sys.executable, "-B", str(HERE / "check_verdicts.py"), *paths], check=True)

    print("\n=== Live 16k matches vs shipped Heracles 3.6 (64 pairs, equal counts) ===", flush=True)
    for name, _, _, _, _, _, _, _, clk in SPECS:
        mp = MODELS / f"{name}.envnet"
        RL.run_match(name, mp, 16384, "H", 16384, first=100, pairs=64, workers=2, tag_suffix="-vsH-eq16k")


if __name__ == "__main__":
    main()
