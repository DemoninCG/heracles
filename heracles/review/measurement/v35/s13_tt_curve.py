#!/usr/bin/env python3
"""Heracles 3.5 Step 2: High-Precision 1,024-Pair TT Sizing Curve (§13).

Plays 1.5 MiB (exact 3-bank zero-multiply 68k layout: 3 x 512 KiB = 98,304 buckets),
1.0 MiB (65,536 buckets), and 512 KiB (32,768 buckets) TT directly against 2.0 MiB TT
on our §11-calibrated H112 baseline (a10_g100_t12):
  - 1,024 fresh reversed pairs each at 98,304 counts/move (lines 10000..11024, CI ~ ±9.5 Elo)
  - Plus 256-pair 200,000-count spot-check for 1.0 MiB vs 2.0 MiB (lines 11100..11356)
    to catch deep-move / endgame TT pressure!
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

LAB = Path("/home/corban/heracles/heracles")
OUT = LAB / "build/v35/s13_tt_curve"
EVID = LAB / "review/measurement/v35/s13_tt_curve"
BASE_T12 = LAB / "build/v35/s11_deep/a10_g100_t12/uci"

sys.path.insert(0, str(LAB / "review/measurement/v34"))
import lab as v34_lab  # noqa: E402
sys.path.insert(0, str(v34_lab.TUNE_DIR))
import match  # noqa: E402
from sprt import elo_ci  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v34/final"))
import engine34  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v35"))
import s11_s17_pilot as p1  # noqa: E402


def build_tt_t12(tag: str, mode: str, stats) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    exe = OUT / f"uci_{tag}"
    if exe.exists():
        return exe
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        src = engine34.extract(Path(td))
        eng = src / "engine"
        p1.rewrite_head(eng / "nnue_data_v33.h", lambda b: 1.0, lambda b: 1.00, lambda b, m: 12.0, stats)

        if mode == "1.5mb":
            # Exact 3-bank 3 x 512 KiB = 98,304 buckets using 32-entry zero-multiply LUT!
            tt_c = (eng / "tt.c").read_text()
            old_init = """    while ((nb << 1) * (uint32_t)sizeof(TTBucket) <= bytes && nb < 0x1000000u) {
        nb <<= 1;
    }

    mem = malloc((size_t)nb * sizeof(TTBucket));"""
            new_init = """    nb = 98304u; /* Exact 3 x 32768 = 1.5 MiB */
    mem = malloc((size_t)nb * sizeof(TTBucket));"""
            assert tt_c.count(old_init) == 1
            tt_c = tt_c.replace(old_init, new_init, 1)

            lut_def = """static const uint32_t TT3_OFF[32] = {
    0, 32768, 65536, 0, 32768, 65536, 0, 32768,
    65536, 0, 32768, 65536, 0, 32768, 65536, 0,
    32768, 65536, 0, 32768, 65536, 0, 32768, 65536,
    0, 32768, 65536, 0, 32768, 65536, 0, 32768
};
#define TT_IDX(h) (TT3_OFF[((h) >> 15) & 31u] + ((h) & 32767u))
"""
            tt_c = tt_c.replace("TTEntry *tt_probe(", lut_def + "\nTTEntry *tt_probe(", 1)
            assert tt_c.count("b = &g_tt[hash & g_mask];") == 2
            tt_c = tt_c.replace("b = &g_tt[hash & g_mask];", "b = &g_tt[TT_IDX(hash)];")
            (eng / "tt.c").write_text(tt_c)
        else:
            tt_bytes = {"1.0mb": 1024 * 1024, "512kb": 512 * 1024}[mode]
            u = (eng / "uci.c").read_text()
            assert u.count("tt_init(2u * 1024u * 1024u);") == 1
            u = u.replace("tt_init(2u * 1024u * 1024u);", f"tt_init({tt_bytes}u);", 1)
            (eng / "uci.c").write_text(u)

        srcs = [str(eng / "engine_unity.c"), str(eng / "uci.c")]
        sp.run(["gcc", "-O3", "-std=c99", *p1.BASE_FLAGS, "-I", str(eng), *srcs, "-o", str(exe)], check=True)
    out = sp.check_output([str(exe)], input=b"uci\nisready\nposition startpos\ngo nodes 4096\nquit\n").decode()
    assert "bestmove " in out, f"Smoke fail for {tag}"
    return exe


def _play_pair_n(args):
    line, fen, test_exe, base_exe, nodes = args
    legs = []
    for reverse in (False, True):
        with closing(match.Engine(test_exe)) as a, closing(match.Engine(base_exe)) as b:
            score, plies, why = match.play(b, a, fen, nodes) if reverse else match.play(a, b, fen, nodes)
            legs.append([1.0 - score if reverse else score, plies, why])
    return [line, *legs]


def run_match(name: str, test_exe: Path, base_exe: Path, lo: int, hi: int, nodes: int, workers: int):
    dest = EVID / name
    dest.mkdir(parents=True, exist_ok=True)
    ledger = dest / "pairs.jsonl"
    done = {}
    if ledger.exists():
        for ln in ledger.read_text().splitlines():
            if ln.strip():
                row = json.loads(ln)
                done[row[0]] = row

    fens = v34_lab.book(lo, hi)
    todo = [(i, fen, str(test_exe), str(base_exe), nodes) for i, fen in enumerate(fens, lo) if i not in done]
    t0 = time.time()
    if todo:
        with mp.Pool(workers) as pool:
            for off in range(0, len(todo), 128):
                p1.cool_if_hot()
                batch = pool.map(_play_pair_n, todo[off : off + 128], chunksize=1)
                with ledger.open("a") as fh:
                    for row in batch:
                        done[row[0]] = row
                        print(json.dumps(row), file=fh)
                print(f"  {name:22s} {len(done):4d}/{hi-lo} pairs ({time.time()-t0:.0f}s, Tctl={p1.read_tctl():.1f}C)", flush=True)

    rows = [done[i] for i in range(lo, hi)]
    games = [g for _, *legs in rows for g in legs]
    penta = [0] * 5
    for _, a_leg, b_leg in rows:
        penta[int(2 * (a_leg[0] + b_leg[0]))] += 1
    elo, low, high, score = elo_ci(penta)
    res = {
        "arm": name, "nodes": nodes, "pairs": hi - lo, "lines": [lo, hi],
        "wdl": [sum(g[0] == s for g in games) for s in (1, 0.5, 0)],
        "penta": penta, "score": round(score, 5),
        "elo": round(elo, 2), "ci95": [round(low, 2), round(high, 2)],
    }
    (dest / "result.json").write_text(json.dumps(res, indent=2) + "\n")
    print(f"==> RESULT {name:22s} ({nodes} cnt, {hi-lo}p): WDL={res['wdl']} Elo={elo:+6.2f} [{low:+6.2f}, {high:+6.2f}]", flush=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--pairs", type=int, default=1024)
    args = ap.parse_args()

    EVID.mkdir(parents=True, exist_ok=True)
    stats = p1.measure_warm_tempo()
    u15 = build_tt_t12("tt_1536kb_t12", "1.5mb", stats)
    u10 = build_tt_t12("tt_1024kb_t12", "1.0mb", stats)
    u05 = build_tt_t12("tt_512kb_t12", "512kb", stats)

    results = []
    results.append(run_match("tt_1536kb_vs_2mb_98k", u15, BASE_T12, 10000, 10000 + args.pairs, 98304, args.workers))
    results.append(run_match("tt_1024kb_vs_2mb_98k", u10, BASE_T12, 10000, 10000 + args.pairs, 98304, args.workers))
    results.append(run_match("tt_512kb_vs_2mb_98k",  u05, BASE_T12, 10000, 10000 + args.pairs, 98304, args.workers))
    results.append(run_match("tt_1024kb_vs_2mb_200k", u10, BASE_T12, 11100, 11100 + 256, 200000, args.workers))

    (EVID / "summary.json").write_text(json.dumps(results, indent=2) + "\n")
    print("\n" + "=" * 84)
    print("§13 HIGH-PRECISION TT SIZING CURVE (vs 2.0 MiB TT on §11-calibrated H112)")
    print("=" * 84)
    for r in results:
        print(f"  {r['arm']:24s}: Elo {r['elo']:+6.2f} [{r['ci95'][0]:+6.2f}, {r['ci95'][1]:+6.2f}]  WDL={r['wdl']}")


if __name__ == "__main__":
    main()
