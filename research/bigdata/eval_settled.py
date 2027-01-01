"""Measure exact after_cap_sd and order_cap (qsearch-settled unseen-tree accuracy) for any .bignet
using play_big.exe settle on 1 thread (fast: ~2s for 32 trees / ~36k boards, or --all for all 160 trees).
"""
import argparse
import gzip
import subprocess
from pathlib import Path
import numpy as np

import eval_trees as et

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"
PLAY_BIG = BIG / "build/play_big.exe"


def load_fens(max_trees: int = 32):
    fens = []
    tree_idx = 0
    with gzip.open(ROOT / "research/rootwise/build/boards.txt.gz", "rt") as f:
        cur = 0
        for line in f:
            if line[0] in "r[":
                if cur > 0:
                    tree_idx += 1
                    cur = 0
                    if max_trees and tree_idx >= max_trees:
                        break
                continue
            fens.append(line.rstrip("\n").split("\t")[3])
            cur += 1
    return fens, tree_idx


def eval_bignet_settled(bignet_path: Path, max_trees: int = 32, exe_path: Path = PLAY_BIG):
    d = et.load_unseen_trees()
    fens, nt = load_fens(max_trees)
    N = len(fens)
    # Slice trees_data to first N boards (first nt trees)
    sub = {k: v[:N] for k, v in d.items() if k != "group_ends"}
    sub["group_ends"] = d["group_ends"][:nt]
    assert int(sub["group_ends"][-1]) == N

    out = subprocess.run(
        [str(exe_path), str(bignet_path), "settle"],
        input="\n".join(fens) + "\n",
        text=True, capture_output=True, check=True,
    ).stdout
    arr = np.array([ln.split() for ln in out.splitlines()], dtype=np.float64)
    h, m, hq, mq = arr.T
    assert np.allclose(h, sub["h36"], atol=1.0), "H3.6 mismatch in play_big settle!"

    sd_h, o_h, _ = et.score_predictions(h, sub, "sf19")
    sd_hq, o_hq, _ = et.score_predictions(hq, sub, "sf19_q")
    sd_m, o_m, sl_m = et.score_predictions(m, sub, "sf19")
    sd_mq, o_mq, sl_mq = et.score_predictions(mq, sub, "sf19_q")
    print(f"Trees={nt} (N={N}) | {bignet_path.name}")
    print(f"  H3.6 baseline : static_sd={sd_h:5.1f} ({o_h:5.2f}%) | after_cap_sd={sd_hq:5.1f} ({o_hq:5.2f}%)")
    print(f"  {bignet_path.stem:14s}: static_sd={sd_m:5.1f} ({o_m:5.2f}%, sl={sl_m:.2f}) | "
          f"after_cap_sd={sd_mq:5.1f} ({o_mq:5.2f}%, sl={sl_mq:.2f})")
    return sd_m, sd_mq, o_m, o_mq


def main():
    p = argparse.ArgumentParser()
    p.add_argument("bignet", type=Path)
    p.add_argument("--trees", type=int, default=32)
    p.add_argument("--exe", type=Path, default=PLAY_BIG)
    a = p.parse_args()
    eval_bignet_settled(a.bignet, a.trees, a.exe)


if __name__ == "__main__":
    main()
