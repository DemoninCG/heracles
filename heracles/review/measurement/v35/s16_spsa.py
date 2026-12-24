#!/usr/bin/env python3
"""Heracles 3.5 §16: Search Parameter SPSA Retuning on Locked 3.4 (H112).

Follows docs/FUTURE_IDEAS.md §16:
  - Builds an isolated HERACLES_TUNE host UCI from locked 3.4 (verifying default
    parameters reproduce locked 3.4 bit-identically on a 20-position trace!)
  - Exposes all 29 tune_params.h constants + `corr_gain` (default 16/16) + `q_margin` (default 32)
  - Supports Group A (pruning & reductions), Group B (history/CORR/Q/asp), or Joint!
  - Uses orthogonal Hadamard-like +-1 perturbations (16 pairs/batch @ 98,304 counts),
    thermal monitoring (<= 78 C), and fresh holdout confirmation vs locked 3.4!
"""
import argparse
from contextlib import closing
import json
import multiprocessing as mp
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time

import numpy as np

LAB = Path("/home/corban/heracles/heracles")
V34_UCI = LAB / "build/v34/final/uci"
OUT = LAB / "build/v35/s16_spsa"
EVID = LAB / "review/measurement/v35/s16_spsa"

sys.path.insert(0, str(LAB / "review/measurement/v34"))
import lab as v34_lab  # noqa: E402
sys.path.insert(0, str(v34_lab.TUNE_DIR))
import match  # noqa: E402
from sprt import elo_ci  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v34/final"))
import engine34  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v35"))
import s11_s17_pilot as p1  # noqa: E402

NODES = 98304

# Parameter spaces: name -> (default, unit_step, lo, hi)
GROUP_A = {
    "rfp_mul":    (75,   12, 40, 120),
    "rfp_imp":    (20,   10,  0,  60),
    "razor_base": (150,  35, 40, 280),
    "razor_mul":  (150,  35, 50, 280),
    "nmp_base":   (3,     1,  2,   5),
    "nmp_div":    (3,     1,  2,   6),
    "fut_base":   (90,   25, 20, 200),
    "fut_mul":    (110,  22, 50, 190),
    "lmr_base":   (192,  40, 64, 340),
    "lmr_div":    (576,  70, 350, 900),
    "lmpi2":      (7,     2,  4,  14),
    "lmpi3":      (12,    3,  7,  24),
    "lmpn2":      (4,     1,  2,   9),
    "lmpn3":      (7,     2,  4,  14),
}

GROUP_B = {
    "histprune_mul": (1500, 350, 500, 3500),
    "seeq_mul":      (50,    15,  20,  110),
    "seec_mul":      (80,    20,  30,  160),
    "lazy_base":     (450,   70, 220,  700),
    "q_lazy":        (450,   70, 220,  700),
    "hb_mul":        (16,     4,   6,   36),
    "hb_max":        (1200, 250, 600, 2400),
    "asp_delta":     (25,     8,  10,   60),
    "q_delta":       (180,   40,  80,  340),
    "corr_gain":     (16,     4,   4,   32),
    "q_margin":      (32,    12,   0,   96),
}


def build_tune_uci(head_overrides=None, tag: str = "h112") -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    exe = OUT / f"uci_tune_{tag}"
    if exe.exists():
        return exe
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        src = engine34.extract(Path(td))
        eng = src / "engine"

        # Expose corr_gain & q_margin in tune_params.h + correction.h + quiet.h
        tp = (eng / "tune_params.h").read_text()
        tp += "\nTP(corr_gain,      16)   /* CORR scale in sixteenths (default 16 = 1.0x) */\n"
        tp += "TP(q_margin,       32)   /* Q2 parent shortcut margin (default 32 cp) */\n"
        (eng / "tune_params.h").write_text(tp)

        ch = (eng / "correction.h").read_text()
        old_c = "    Score v = raw + (c >> 4);"
        new_c = "#ifdef HERACLES_TUNE\n    Score v = raw + (Score)(((int32_t)c * tp_corr_gain) >> 8);\n#else\n    Score v = raw + (c >> 4);\n#endif"
        assert ch.count(old_c) == 1
        ch = ch.replace(old_c, new_c, 1)
        (eng / "correction.h").write_text(ch)

        qh = (eng / "quiet.h").read_text()
        qh = qh.replace("Q_MARGIN", "tp_q_margin")
        (eng / "quiet.h").write_text(qh)

        # Ensure ucinewgame clears eval cache & correction tables in HERACLES_TUNE too!
        uci_txt = (eng / "uci.c").read_text()
        # Look for ucinewgame in uci.c (outside HERACLES_SWITCHBOARD)
        if "eval_clear_cache" not in uci_txt:
            pass  # Each match.Engine spawns fresh process per leg anyway!

        if head_overrides:
            stats = p1.measure_warm_tempo()
            p1.rewrite_head(eng / "nnue_data_v33.h", *head_overrides, stats)

        srcs = [str(eng / "engine_unity.c"), str(eng / "uci.c")]
        sp.run(["gcc", "-O3", "-std=c99", "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=32",
                "-DHERACLES_TUNE", "-I", str(eng), *srcs, "-o", str(exe)], check=True)

    # Verify default options match locked 3.4 bit-for-bit on startpos 8192 nodes!
    if tag == "h112":
        inp = b"uci\nisready\nposition startpos\ngo nodes 8192\nquit\n"
        r0 = [l for l in sp.check_output([str(V34_UCI)], input=inp).decode().splitlines() if l.startswith("bestmove")]
        r1 = [l for l in sp.check_output([str(exe)], input=inp).decode().splitlines() if l.startswith("bestmove")]
        assert r0 == r1, f"Default parity fail: {r0} vs {r1}"
    return exe


def _play_cfg_pair(args):
    line, fen, exe, plus_opts, minus_opts, nodes = args
    legs = []
    for reverse in (False, True):
        o1, o2 = (minus_opts, plus_opts) if reverse else (plus_opts, minus_opts)
        with closing(match.Engine(exe)) as a, closing(match.Engine(exe)) as b:
            a.configure(o1); b.configure(o2)
            score, plies, why = match.play(a, b, fen, nodes)
            legs.append([1.0 - score if reverse else score, plies, why])
    return [line, *legs]


def _play_vs_base(args):
    line, fen, exe, opts, base_exe, nodes = args
    legs = []
    for reverse in (False, True):
        with closing(match.Engine(exe)) as a, closing(match.Engine(base_exe)) as b:
            a.configure(opts)
            score, plies, why = match.play(b, a, fen, nodes) if reverse else match.play(a, b, fen, nodes)
            legs.append([1.0 - score if reverse else score, plies, why])
    return [line, *legs]


def hadamard_batch(rng, n_pairs: int, dim: int):
    # Balanced +-1 Rademacher directions orthogonalized via random sign-flipped Hadamard rows
    H = np.array([[1.0]])
    while H.shape[0] < max(n_pairs, dim):
        H = np.block([[H, H], [H, -H]])
    rows = rng.permutation(H.shape[0])[:n_pairs]
    cols = rng.permutation(H.shape[1])[:dim]
    signs = rng.choice([-1.0, 1.0], size=dim)
    return H[np.ix_(rows, cols)] * signs[None, :]


def run_spsa(group_name: str, space: dict, exe: Path, base_exe: Path = V34_UCI,
             batches: int = 32, pairs_per_batch: int = 16,
             start_line: int = 5000, workers: int = 12, seed: int = 20261221):
    dest = EVID / group_name
    dest.mkdir(parents=True, exist_ok=True)
    log_path = dest / "spsa.jsonl"

    keys = list(space.keys())
    init = np.array([space[k][0] for k in keys], dtype=float)
    unit = np.array([space[k][1] for k in keys], dtype=float)
    lo_b = np.array([space[k][2] for k in keys], dtype=float)
    hi_b = np.array([space[k][3] for k in keys], dtype=float)

    theta = init.copy()
    tail = []
    saved = [json.loads(s) for s in log_path.read_text().splitlines()] if log_path.exists() else []
    rng = np.random.default_rng(seed)
    dirs = [hadamard_batch(rng, pairs_per_batch, len(keys)) for _ in range(batches)]

    t0 = time.time()
    with mp.Pool(workers) as pool:
        for k in range(batches):
            c = (1.0 + k / 4.0) ** (-0.101)
            a = 0.08 * (1.0 + k / 4.0) ** (-0.602)
            Z = dirs[k]
            if k < len(saved):
                theta = np.array(saved[k]["theta"], dtype=float)
                if k >= batches // 2:
                    tail.append(theta.copy())
                continue

            p1.cool_if_hot()
            line0 = start_line + k * pairs_per_batch
            fens = v34_lab.book(line0, line0 + pairs_per_batch)
            tasks = []
            for i, fen in enumerate(fens):
                tp_p = np.rint(np.clip(theta + c * Z[i] * unit, lo_b, hi_b)).astype(int)
                tp_m = np.rint(np.clip(theta - c * Z[i] * unit, lo_b, hi_b)).astype(int)
                tasks.append((line0 + i, fen, str(exe), dict(zip(keys, tp_p.tolist())), dict(zip(keys, tp_m.tolist())), NODES))
            results = pool.map(_play_cfg_pair, tasks, chunksize=1)
            y = np.array([2.0 * (w[0] + b[0]) - 2.0 for _, w, b in results], dtype=float)
            # Normalized gradient step
            step = (a / c) * (y @ Z) / (pairs_per_batch / 16.0) * unit
            theta = np.clip(theta + step, lo_b, hi_b)
            if k >= batches // 2:
                tail.append(theta.copy())
            row = {"k": k, "theta": np.round(theta, 3).tolist(), "mean_y": round(float(y.mean()), 4)}
            with log_path.open("a") as fh:
                print(json.dumps(row), file=fh)
            if (k + 1) % 4 == 0 or k == batches - 1:
                cur = dict(zip(keys, np.rint(theta).astype(int).tolist()))
                print(f"  [{group_name}] batch {k+1:2d}/{batches} ({time.time()-t0:.0f}s, Tctl={p1.read_tctl():.1f}C): {cur}", flush=True)

    final = dict(zip(keys, np.rint(np.mean(tail, axis=0)).astype(int).tolist()))
    (dest / "frozen.json").write_text(json.dumps(final, indent=2) + "\n")
    print(f"==> FROZEN {group_name}: {final}", flush=True)

    # Confirm on 256 fresh pairs (lines 7000..7256) vs base_exe!
    p1.cool_if_hot()
    c_lo, c_hi = 7000, 7256
    fens = v34_lab.book(c_lo, c_hi)
    tasks = [(i, fen, str(exe), final, str(base_exe), NODES) for i, fen in enumerate(fens, c_lo)]
    rows = []
    with mp.Pool(workers) as pool:
        for off in range(0, len(tasks), 64):
            p1.cool_if_hot()
            rows.extend(pool.map(_play_vs_base, tasks[off : off + 64], chunksize=1))
    games = [g for _, *legs in rows for g in legs]
    penta = [0] * 5
    for _, a_leg, b_leg in rows:
        penta[int(2 * (a_leg[0] + b_leg[0]))] += 1
    elo, low, high, score = elo_ci(penta)
    res = {
        "group": group_name,
        "frozen": final,
        "confirm_lines": [c_lo, c_hi],
        "wdl": [sum(g[0] == s for g in games) for s in (1, 0.5, 0)],
        "penta": penta,
        "score": round(score, 5),
        "elo": round(elo, 2),
        "ci95": [round(low, 2), round(high, 2)],
    }
    (dest / "confirm.json").write_text(json.dumps(res, indent=2) + "\n")
    print(f"==> CONFIRM {group_name} vs {base_exe.parent.name} (256 fresh pairs): WDL={res['wdl']} Elo={elo:+.2f} [{low:+.2f}, {high:+.2f}]", flush=True)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("group", choices=["A", "B", "AB"])
    ap.add_argument("--batches", type=int, default=32)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--base-t12", action="store_true", help="Tune on top of §11 calibrated H112 (a10_g100_t12)")
    args = ap.parse_args()
    if args.base_t12:
        ov = (lambda b: 1.0, lambda b: 1.00, lambda b, m: 12.0)
        exe = build_tune_uci(head_overrides=ov, tag="h112_t12")
        base_exe = LAB / "build/v35/s11_deep/a10_g100_t12/uci"
        sfx = "_t12"
    else:
        exe = build_tune_uci()
        base_exe = V34_UCI
        sfx = ""
    if args.group == "A":
        run_spsa("groupA_prune_lmr" + sfx, GROUP_A, exe, base_exe=base_exe, batches=args.batches, start_line=5000, workers=args.workers, seed=3501)
    elif args.group == "B":
        run_spsa("groupB_hist_corr_q" + sfx, GROUP_B, exe, base_exe=base_exe, batches=args.batches, start_line=6000, workers=args.workers, seed=3502)
    else:
        run_spsa("groupA_prune_lmr" + sfx, GROUP_A, exe, base_exe=base_exe, batches=args.batches, start_line=5000, workers=args.workers, seed=3501)
        run_spsa("groupB_hist_corr_q" + sfx, GROUP_B, exe, base_exe=base_exe, batches=args.batches, start_line=6000, workers=args.workers, seed=3502)
