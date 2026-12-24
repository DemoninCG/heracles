#!/usr/bin/env python3
"""Heracles 3.5 §12: Competing-Moves Sibling Gap vs Pointwise Control on H112 (BIG20).

Extracts the 16,286 SF-d8+Pat-d4 labeled sibling pairs from build/v34/N1/warm.{txt,epd}
and 1,035 disjoint held-out check pairs from check.{txt,epd}, trains matched H112 models
from scratch on BIG20:
  - s12_pointwise_s1: BIG20 + 2N sibling children (pointwise MSE control)
  - s12_gap_s1:       BIG20 + N sibling pairs (score-gap regression)
  - s12_both_s1:      BIG20 + N sibling pairs (50/50 gap + pointwise)
Calibrates all to +12 cp warm tempo and screens on 256 fresh 98k pairs!
"""
import argparse
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import time

LAB = Path("/home/corban/heracles/heracles")
OUT = LAB / "build/v35/s12_competing"
EVID = LAB / "review/measurement/v35/s12_competing"
TRAINER = OUT / "train_s12"
N1_DIR = LAB / "build/v34/N1"
BASE_T12 = LAB / "build/v35/s11_deep/a10_g100_t12/uci"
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


def extract_pairs(txt_path: Path, epd_path: Path, out_path: Path) -> int:
    if out_path.exists():
        return len(out_path.read_text().splitlines()) // 2
    txt = txt_path.read_text().splitlines()
    epd = epd_path.read_text().splitlines()
    assert len(txt) == len(epd)
    rows = []
    i = 0
    while i < len(txt):
        tag = txt[i].split("|")[0]
        if tag.endswith(":2") and i + 1 < len(txt) and txt[i + 1].split("|")[0] == tag:
            rows.append(epd[i])
            rows.append(epd[i + 1])
            i += 2
        else:
            i += 1
    out_path.write_text("\n".join(rows) + "\n")
    return len(rows) // 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--pairs", type=int, default=256)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    EVID.mkdir(parents=True, exist_ok=True)
    tr_p = OUT / "train_pairs.epd"
    ch_p = OUT / "check_pairs.epd"
    ntr = extract_pairs(N1_DIR / "warm.txt", N1_DIR / "warm.epd", tr_p)
    nch = extract_pairs(N1_DIR / "check.txt", N1_DIR / "check.epd", ch_p)
    print(f"Prepared {ntr} train sibling pairs and {nch} held-out check sibling pairs", flush=True)

    ev.OUT = OUT
    p1.EVID = EVID
    ucis = {}
    for mode in ("pointwise", "gap"):
        name = f"s12_{mode}_s{args.seed}"
        mp = OUT / f"{name}.v35"
        log = EVID / f"{name}.train.log"
        if not mp.exists():
            p1.cool_if_hot()
            tmp = OUT / f"{name}.tmp.v35"
            env = dict(os.environ, OMP_NUM_THREADS=str(args.threads), OMP_DYNAMIC="FALSE")
            print(f"\n=== Training {name} (Tctl={p1.read_tctl():.1f}C) ===", flush=True)
            with log.open("w") as lf:
                sp.run([
                    str(TRAINER), *BIG20_ARGS, "--train-pairs", str(tr_p), "--check-pairs", str(ch_p),
                    "--mode", mode, "--pair-w", "1.0", "--pairs-batch", "512",
                    "--epochs", str(args.epochs), "--seed", str(args.seed), "--save", str(tmp),
                ], stdout=lf, stderr=sp.STDOUT, env=env, check=True)
            tmp.rename(mp)
            print("  " + " | ".join(log.read_text().splitlines()[-3:]), flush=True)
        ucis[mode] = ev.build_v35_uci(f"{name}_t12", mp, target_T=12.0)

    # Screen both vs a10_g100_t12 AND gap vs pointwise directly!
    res = {}
    p1.V34_UCI = BASE_T12
    res["pointwise_vs_h112"] = p1.run_screen("s12_pointwise_vs_h112", ucis["pointwise"], workers=args.workers, lo=9200, hi=9200 + args.pairs)
    res["gap_vs_h112"] = p1.run_screen("s12_gap_vs_h112", ucis["gap"], workers=args.workers, lo=9200, hi=9200 + args.pairs)
    p1.V34_UCI = ucis["pointwise"]
    res["gap_vs_pointwise"] = p1.run_screen("s12_gap_vs_pointwise", ucis["gap"], workers=args.workers, lo=9200, hi=9200 + args.pairs)
    (EVID / "summary.json").write_text(json.dumps(res, indent=2) + "\n")


if __name__ == "__main__":
    main()
