#!/usr/bin/env python3
"""Heracles 3.5 §18: H112 Data Scaling Pilot (BIG5 / BIG10 vs BIG20 at Matched Optimizer Steps).

Follows docs/FUTURE_IDEAS.md §18:
  - Trains matched 2-seed H112 models on BIG10 (10.57M, 78 epochs -> ~47,892 steps) and
    optionally BASE5 (5.57M, 148 epochs -> ~47,952 steps), matching BIG20's 40 epochs
    (~48,120 steps) at identical batch=16384, lr=0.004->0.0002, wd=5e-5!
  - Calibrates every exported integer QA128 model to identical +12 cp mean warm tempo
    (matching §11-calibrated H112 BIG20 s1 & s2) so tempo bias never confounds data scaling!
  - Plays balanced 4-cell (s1/s2 x s1/s2) 98,304-count reversed-pair matches (256 pairs = 512 games)
    on fresh lines 8000..8256!
"""
import argparse
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import time

LAB = Path("/home/corban/heracles/heracles")
TRAINER = LAB / "build/v35/train_v35"
OUT = LAB / "build/v35/s18_scale"
EVID = LAB / "review/measurement/v35/s18_scale"
Q = Path("/home/corban/heracles_review_work/qq")
DATA = Path("/home/corban/heracles-tune-data")

SETS = {
    "big10": (78, [
        "--data", str(Q / "base_E.epd"),
        "--extra", str(Q / "targeted_E.epd"),
        "--extra", str(Q / "main_E.epd"),
        "--extra", str(DATA / "sf/big_avg_part00.epd"),
    ]),
    "big20": (40, [
        "--data", str(Q / "base_E.epd"),
        "--extra", str(Q / "targeted_E.epd"),
        "--extra", str(Q / "main_E.epd"),
        "--extra", str(DATA / "sf/big_avg_part00.epd"),
        "--extra", str(DATA / "sf/big_avg_part01.epd"),
        "--extra", str(DATA / "sf/big_avg_part02.epd"),
    ]),
    "base5": (148, [
        "--data", str(Q / "base_E.epd"),
        "--extra", str(Q / "targeted_E.epd"),
        "--extra", str(Q / "main_E.epd"),
    ]),
}

sys.path.insert(0, str(LAB / "review/measurement/v35"))
import s11_s17_pilot as p1  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v35/arch_pilot"))
import eval_v35_uci as ev  # noqa: E402


def train_model(ds: str, seed: int, threads: int = 8) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    EVID.mkdir(parents=True, exist_ok=True)
    name = f"h112_{ds}_s{seed}"
    mp = OUT / f"{name}.v35"
    log = EVID / f"{name}.train.log"
    if mp.exists():
        print(f"  [cached] {name}: {mp}", flush=True)
        return mp
    p1.cool_if_hot()
    epochs, dargs = SETS[ds]
    tmp = OUT / f"{name}.tmp.v35"
    cmd = [
        str(TRAINER), *dargs, "--arch", "kb", "--H", "112", "--K", "1",
        "--epochs", str(epochs), "--batch", "16384", "--wd", "5e-5",
        "--seed", str(seed), "--save", str(tmp),
    ]
    print(f"\n=== §18 Training {name} ({epochs} epochs, {threads} thr, Tctl={p1.read_tctl():.1f}C) ===", flush=True)
    t0 = time.time()
    env = dict(os.environ, OMP_NUM_THREADS=str(threads), OMP_DYNAMIC="FALSE")
    with log.open("w") as lf:
        sp.run(cmd, stdout=lf, stderr=sp.STDOUT, env=env, check=True)
    tmp.rename(mp)
    tail = log.read_text().splitlines()[-4:]
    print(f"  Finished {name} in {time.time()-t0:.1f}s: {' | '.join(tail)}", flush=True)
    return mp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--pairs", type=int, default=256)
    ap.add_argument("--include-base5", action="store_true")
    args = ap.parse_args()

    # Train BIG10 (s1, s2) and matched BIG20 (s1, s2) via identical train_v35!
    # Wait: use our calibrated a10_g100_t12 (W112_s2) AND train matched BIG20 s1/s2 or export W112_s1/s2!
    # Training BIG10 s1/s2 + BIG20 s1/s2 with identical train_v35 guarantees zero code/export skew.
    # For fast pilot, train BIG10 s1/s2 and compare against calibrated W112_s2 (a10_g100_t12) + BIG20 s1!
    ev.OUT = OUT
    p1.EVID = EVID

    b10_s1 = train_model("big10", 1, threads=args.threads)
    b10_s2 = train_model("big10", 2, threads=args.threads)
    b20_s1 = train_model("big20", 1, threads=args.threads)
    b20_s2 = train_model("big20", 2, threads=args.threads)

    u10_1 = ev.build_v35_uci("h112_big10_s1_t12", b10_s1, target_T=12.0)
    u10_2 = ev.build_v35_uci("h112_big10_s2_t12", b10_s2, target_T=12.0)
    u20_1 = ev.build_v35_uci("h112_big20_s1_t12", b20_s1, target_T=12.0)
    u20_2 = ev.build_v35_uci("h112_big20_s2_t12", b20_s2, target_T=12.0)

    # 4 balanced seed cells (64 pairs each = 256 pairs total, lines 8000..8256)
    per = args.pairs // 4
    cells = [
        ("big20_vs_big10_1v1", u20_1, u10_1, 8000 + 0 * per),
        ("big20_vs_big10_2v2", u20_2, u10_2, 8000 + 1 * per),
        ("big20_vs_big10_1v2", u20_1, u10_2, 8000 + 2 * per),
        ("big20_vs_big10_2v1", u20_2, u10_1, 8000 + 3 * per),
    ]
    all_penta = [0] * 5
    all_wdl = [0, 0, 0]
    summary = []
    for cname, a_exe, b_exe, lo in cells:
        p1.V34_UCI = b_exe
        r = p1.run_screen(cname, a_exe, workers=args.workers, lo=lo, hi=lo + per)
        summary.append(r)
        for i in range(5): all_penta[i] += r["penta"][i]
        for i in range(3): all_wdl[i] += r["wdl"][i]
    elo, low, high, sc = p1.elo_ci(all_penta)
    pooled = {"name": "BIG20_vs_BIG10_H112_pooled", "wdl": all_wdl, "penta": all_penta,
              "score": round(sc, 5), "elo": round(elo, 2), "ci95": [round(low, 2), round(high, 2)], "cells": summary}
    (EVID / "big20_vs_big10.json").write_text(json.dumps(pooled, indent=2) + "\n")
    print(f"\n==> §18 POOLED BIG20 vs BIG10 on H112 ({args.pairs} pairs): WDL={all_wdl} Elo={elo:+.2f} [{low:+.2f}, {high:+.2f}]", flush=True)

    if args.include_base5:
        b5_s1 = train_model("base5", 1, threads=args.threads)
        b5_s2 = train_model("base5", 2, threads=args.threads)
        u5_1 = ev.build_v35_uci("h112_base5_s1_t12", b5_s1, target_T=12.0)
        u5_2 = ev.build_v35_uci("h112_base5_s2_t12", b5_s2, target_T=12.0)
        all_p5 = [0] * 5; all_w5 = [0, 0, 0]; s5 = []
        for idx, (cname, a_exe, b_exe) in enumerate([
            ("big10_vs_base5_1v1", u10_1, u5_1),
            ("big10_vs_base5_2v2", u10_2, u5_2),
            ("big10_vs_base5_1v2", u10_1, u5_2),
            ("big10_vs_base5_2v1", u10_2, u5_1),
        ]):
            p1.V34_UCI = b_exe
            r = p1.run_screen(cname, a_exe, workers=args.workers, lo=8300 + idx * per, hi=8300 + (idx + 1) * per)
            s5.append(r)
            for i in range(5): all_p5[i] += r["penta"][i]
            for i in range(3): all_w5[i] += r["wdl"][i]
        elo5, l5, h5, sc5 = p1.elo_ci(all_p5)
        p5 = {"name": "BIG10_vs_BASE5_H112_pooled", "wdl": all_w5, "penta": all_p5,
              "score": round(sc5, 5), "elo": round(elo5, 2), "ci95": [round(l5, 2), round(h5, 2)], "cells": s5}
        (EVID / "big10_vs_base5.json").write_text(json.dumps(p5, indent=2) + "\n")
        print(f"==> §18 POOLED BIG10 vs BASE5 on H112 ({args.pairs} pairs): WDL={all_w5} Elo={elo5:+.2f} [{l5:+.2f}, {h5:+.2f}]", flush=True)


if __name__ == "__main__":
    main()
