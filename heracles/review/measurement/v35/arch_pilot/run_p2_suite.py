#!/usr/bin/env python3
"""Heracles 3.5 Priority 2 Neural Architecture Suite on BIG20 (20.73M positions).

Trains matched-dataset models with train_v35 (exact BIG20 95/5 split matching W112_s2),
quantizes each to exact 68k integer QA=128 + SWAR-LUT arithmetic, and screens at
98,304 counts/move (256 color-reversed pairs) against locked 3.4 (H112)!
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
OUT = LAB / "build/v35/arch_pilot"
EVID = LAB / "review/measurement/v35/arch_pilot"
Q = Path("/home/corban/heracles_review_work/qq")
DATA = Path("/home/corban/heracles-tune-data")

BIG20_ARGS = [
    "--data", str(Q / "base_E.epd"),
    "--extra", str(Q / "targeted_E.epd"),
    "--extra", str(Q / "main_E.epd"),
    "--extra", str(DATA / "sf/big_avg_part00.epd"),
    "--extra", str(DATA / "sf/big_avg_part01.epd"),
    "--extra", str(DATA / "sf/big_avg_part02.epd"),
]

sys.path.insert(0, str(LAB / "review/measurement/v35"))
import s11_s17_pilot as p1  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v35/arch_pilot"))
import eval_v35_uci as ev  # noqa: E402

# Candidate architectures (ordered by speed/upside; all fit §19 floppy + 4 MiB Mac Plus!)
ARCHS = {
    # §21: Multiply-free deep NNUE (SWAR-32 bipolar L2 + skip)
    "l2_4bip_skip_h64_s1": ["--arch", "l2", "--H", "64", "--L2", "4", "--l2-bkt", "1", "--seed", "1"],
    "l2_8bip_skip_h64_s1": ["--arch", "l2", "--H", "64", "--L2", "8", "--l2-bkt", "1", "--seed", "1"],
    "l2_4bip_skip_h80_s1": ["--arch", "l2", "--H", "80", "--L2", "4", "--l2-bkt", "1", "--seed", "1"],
    "l2_4bip_skip_h112_s1": ["--arch", "l2", "--H", "112", "--L2", "4", "--l2-bkt", "1", "--seed", "1"],
    # §20: Factorized King Buckets (full & rank+file deltas on BIG20!)
    "kb2_opp_h80_s1":      ["--arch", "kb", "--H", "80", "--K", "2", "--kb-mode", "1", "--delta-lr", "0.5", "--seed", "1"],
    "kb2_opp_h112_s1":     ["--arch", "kb", "--H", "112", "--K", "2", "--kb-mode", "1", "--delta-lr", "0.5", "--seed", "1"],
    "kb4_rf_h80_s1":       ["--arch", "kb", "--H", "80", "--K", "4", "--kb-mode", "0", "--rf-delta", "--delta-lr", "0.5", "--seed", "1"],
    "kb4_rf_h96_s1":       ["--arch", "kb", "--H", "96", "--K", "4", "--kb-mode", "0", "--rf-delta", "--delta-lr", "0.5", "--seed", "1"],
    "kb4_zo_rf_h80_s1":    ["--arch", "kb", "--H", "80", "--K", "4", "--kb-mode", "2", "--rf-delta", "--delta-lr", "0.5", "--seed", "1"],
    # §22: Cached Deep Pawn-King Residual Subnetwork (16.8% miss @ 16K!)
    "pk_deep_h80_s1":      ["--arch", "pk", "--H", "80", "--pk-H", "64", "--pk-L2", "8", "--seed", "1"],
    "pk_deep_h96_s1":      ["--arch", "pk", "--H", "96", "--pk-H", "64", "--pk-L2", "8", "--seed", "1"],
    "pk_deep_h112_s1":     ["--arch", "pk", "--H", "112", "--pk-H", "64", "--pk-L2", "8", "--seed", "1"],
    "pk_l2_4_h112_s1":     ["--arch", "pk", "--H", "112", "--pk-H", "64", "--pk-L2", "4", "--seed", "1"],
    "pk_shallow_h112_s1":  ["--arch", "pk", "--H", "112", "--pk-H", "64", "--pk-L2", "0", "--seed", "1"],
    "pk_shallow_h112_s2":  ["--arch", "pk", "--H", "112", "--pk-H", "64", "--pk-L2", "0", "--seed", "2"],
    "pk_shallow128_h112_s1": ["--arch", "pk", "--H", "112", "--pk-H", "128", "--pk-L2", "0", "--seed", "1"],
    "pk_big_h112_s1":      ["--arch", "pk", "--H", "112", "--pk-H", "96", "--pk-L2", "12", "--seed", "1"],
    "pk_xl_h112_s1":       ["--arch", "pk", "--H", "112", "--pk-H", "128", "--pk-L2", "16", "--seed", "1"],
    "pk_xl_h112_s2":       ["--arch", "pk", "--H", "112", "--pk-H", "128", "--pk-L2", "16", "--seed", "2"],
    # Matched seed 2 variants (run on top winners!)
    "l2_4bip_skip_h80_s2": ["--arch", "l2", "--H", "80", "--L2", "4", "--l2-bkt", "1", "--seed", "2"],
    "l2_8bip_skip_h64_s2": ["--arch", "l2", "--H", "64", "--L2", "8", "--l2-bkt", "1", "--seed", "2"],
    "kb2_opp_h80_s2":      ["--arch", "kb", "--H", "80", "--K", "2", "--kb-mode", "1", "--delta-lr", "0.5", "--seed", "2"],
    "kb4_rf_h80_s2":       ["--arch", "kb", "--H", "80", "--K", "4", "--kb-mode", "0", "--rf-delta", "--delta-lr", "0.5", "--seed", "2"],
    "pk_deep_h112_s2":     ["--arch", "pk", "--H", "112", "--pk-H", "64", "--pk-L2", "8", "--seed", "2"],
    "pk_l2_4_h112_s2":     ["--arch", "pk", "--H", "112", "--pk-H", "64", "--pk-L2", "4", "--seed", "2"],
    "pk_deep_h96_s2":      ["--arch", "pk", "--H", "96", "--pk-H", "64", "--pk-L2", "8", "--seed", "2"],
}


def train_one(name: str, epochs: int = 40, threads: int = 8) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    EVID.mkdir(parents=True, exist_ok=True)
    model_path = OUT / f"{name}.v35"
    log_path = EVID / f"{name}.train.log"
    if model_path.exists():
        print(f"  [cached] {name}: {model_path}", flush=True)
        return model_path

    p1.cool_if_hot()
    tmp_path = OUT / f"{name}.tmp.v35"
    cmd = [
        str(TRAINER), *BIG20_ARGS, *ARCHS[name],
        "--epochs", str(epochs), "--batch", "16384", "--wd", "5e-5",
        "--save", str(tmp_path),
    ]
    print(f"\n=== Training {name} ({epochs} epochs, {threads} threads, Tctl={p1.read_tctl():.1f}C) ===", flush=True)
    t0 = time.time()
    env = dict(os.environ, OMP_NUM_THREADS=str(threads), OMP_DYNAMIC="FALSE")
    with log_path.open("w") as lf:
        sp.run(cmd, stdout=lf, stderr=sp.STDOUT, env=env, check=True)
    tmp_path.rename(model_path)
    tail = log_path.read_text().splitlines()[-6:]
    print(f"  Finished {name} in {time.time()-t0:.1f}s (Tctl={p1.read_tctl():.1f}C):")
    for ln in tail:
        print("   ", ln, flush=True)
    return model_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--pairs", type=int, default=256)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--train-only", action="store_true")
    ap.add_argument("--base", default=str(p1.V34_UCI))
    ap.add_argument("--gpos", type=float, default=1.0)
    ap.add_argument("--alpha", type=float, default=1.0)
    ap.add_argument("--target-t", type=float, default=None)
    ap.add_argument("--suffix", default="")
    ap.add_argument("models", nargs="*", default=[
        "l2_4bip_skip_h80_s1",
        "l2_8bip_skip_h64_s1",
        "kb2_opp_h80_s1",
        "kb4_rf_h80_s1",
        "pk_deep_h112_s1",
    ])
    args = ap.parse_args()

    results = []
    p1.V34_UCI = Path(args.base)
    p1.EVID = EVID
    for name in args.models:
        mp_bin = train_one(name, epochs=args.epochs, threads=args.threads)
        if not args.train_only:
            tag = name + (f"_t{int(args.target_t)}" if args.target_t is not None else "") + args.suffix
            exe = ev.build_v35_uci(tag, mp_bin, g_pos=args.gpos, alpha_tmp=args.alpha, target_T=args.target_t)
            r = p1.run_screen(tag, exe, workers=args.workers, lo=4000, hi=4000 + args.pairs)
            results.append(r)

    if results:
        print("\n" + "=" * 84)
        print(f"PRIORITY 2 NEURAL ARCHITECTURE SCREEN ({args.pairs} pairs @ 98,304 counts vs locked 3.4 H112)")
        print("=" * 84)
        for r in sorted(results, key=lambda x: -x["elo"]):
            print(f"  {r['arm']:24s}: Elo {r['elo']:+6.2f} [{r['ci95'][0]:+6.2f}, {r['ci95'][1]:+6.2f}]  WDL={r['wdl']}")


if __name__ == "__main__":
    main()
