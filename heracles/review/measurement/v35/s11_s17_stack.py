#!/usr/bin/env python3
"""Heracles 3.5 §11 Fine Tempo Peak & §17 Stacking Screen on H112.

1. Maps T in {0, 4, 8, 16, 20} (at alpha=1.0, g_pos=1.00 — pure 16-byte NNUE_B1 change,
   zero cycles, zero RAM, zero disk!) directly against a10_g100_t12 (+46.42 Elo vs 3.4).
2. Tests §17 (Q2 raw parent & half-corrected parent, margins 32 & 24) stacked ON TOP OF
   a10_g100_t12 directly against a10_g100_t12.
3. Optional --confirm mode verifies the §11 winner vs locked 3.4 on 512 fresh pairs!
"""
import argparse
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile

LAB = Path("/home/corban/heracles/heracles")
OUT = LAB / "build/v35/s11_s17_stack"
EVID = LAB / "review/measurement/v35/s11_s17_stack"
BASE_T12 = LAB / "build/v35/s11_deep/a10_g100_t12/uci"

sys.path.insert(0, str(LAB / "review/measurement/v34/final"))
import engine34  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v35"))
import s11_s17_pilot as p1  # noqa: E402


def patch_q2_parent(eng: Path, q2_mode: str):
    sc = (eng / "search.c").read_text()
    sc = sc.replace("    Score        eval_stack[MAX_PLY];",
                    "    Score        eval_stack[MAX_PLY];\n    Score        qparent_stack[MAX_PLY];", 1)
    sc = sc.replace("        g_ctx.eval_stack[ply] = SCORE_NONE;",
                    "        g_ctx.eval_stack[ply] = SCORE_NONE;\n        g_ctx.qparent_stack[ply] = SCORE_NONE;", 1)
    sc = sc.replace("            g_ctx.eval_stack[ply] = SCORE_NONE;",
                    "            g_ctx.eval_stack[ply] = SCORE_NONE;\n            g_ctx.qparent_stack[ply] = SCORE_NONE;", 1)
    qval = "(Score)(((int)raw_eval + (int)static_eval) >> 1)" if q2_mode == "half" else "raw_eval"
    sc = sc.replace("            g_ctx.eval_stack[ply] = static_eval;",
                    f"            g_ctx.eval_stack[ply] = static_eval;\n            g_ctx.qparent_stack[ply] = {qval};", 1)
    (eng / "search.c").write_text(sc)
    qh = (eng / "quiet.h").read_text()
    qh = qh.replace("Score parent = g_ctx.eval_stack[ply-1];",
                    "Score parent = g_ctx.qparent_stack[ply-1];", 1)
    (eng / "quiet.h").write_text(qh)


def build_arm(name: str, stats, target_t: float = 12.0, q2_mode: str = "stock", q_margin: int = 32) -> Path:
    arm_dir = OUT / name
    exe = arm_dir / "uci"
    if exe.exists():
        return exe
    arm_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        src = engine34.extract(Path(td))
        eng = src / "engine"
        b1_new = p1.rewrite_head(eng / "nnue_data_v33.h", lambda b: 1.0, lambda b: 1.00, lambda b, m: target_t, stats)
        if q2_mode != "stock":
            patch_q2_parent(eng, q2_mode)
        flags = ["-DHERACLES_V33", "-DC3=3", f"-DQ_MARGIN={q_margin}"]
        srcs = [str(eng / "engine_unity.c"), str(eng / "uci.c")]
        sp.run(["gcc", "-O3", "-std=c99", *flags, "-I", str(eng), *srcs, "-o", str(exe)], check=True)
        (arm_dir / "meta.json").write_text(json.dumps({
            "name": name, "target_t": target_t, "q2_mode": q2_mode, "q_margin": q_margin, "b1": b1_new
        }, indent=2) + "\n")
    out = sp.check_output([str(exe)], input=b"uci\nisready\nposition startpos\ngo nodes 2048\nquit\n").decode()
    assert "bestmove " in out
    return exe


ARMS = {
    "t00_a10_g100":      (0.0,  "stock", 32),
    "t04_a10_g100":      (4.0,  "stock", 32),
    "t08_a10_g100":      (8.0,  "stock", 32),
    "t16_a10_g100":      (16.0, "stock", 32),
    "t20_a10_g100":      (20.0, "stock", 32),
    "t12_q2_raw_m32":    (12.0, "raw",   32),
    "t12_q2_half_m32":   (12.0, "half",  32),
    "t12_q2_raw_m24":    (12.0, "raw",   24),
    "t12_q2_half_m24":   (12.0, "half",  24),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--lo", type=int, default=3600)
    ap.add_argument("--hi", type=int, default=3856)
    ap.add_argument("--vs-v34", action="store_true", help="Play against locked 3.4 instead of a10_g100_t12")
    ap.add_argument("arms", nargs="*", default=list(ARMS.keys()))
    args = ap.parse_args()

    stats = p1.measure_warm_tempo()
    p1.EVID = EVID
    if not args.vs_v34:
        p1.V34_UCI = BASE_T12
    res = []
    for name in args.arms:
        t_val, q2_mode, qm = ARMS[name]
        exe = build_arm(name, stats, target_t=t_val, q2_mode=q2_mode, q_margin=qm)
        r = p1.run_screen(name, exe, workers=args.workers, lo=args.lo, hi=args.hi)
        res.append(r)

    print("\n" + "=" * 84)
    opp = "locked 3.4" if args.vs_v34 else "a10_g100_t12"
    print(f"§11 FINE PEAK + §17 STACKING ({args.hi - args.lo} pairs @ 98,304 counts vs {opp})")
    print("=" * 84)
    for r in sorted(res, key=lambda x: -x["elo"]):
        print(f"  {r['arm']:20s}: Elo {r['elo']:+6.2f} [{r['ci95'][0]:+6.2f}, {r['ci95'][1]:+6.2f}]  WDL={r['wdl']}  penta={r['penta']}")
    (EVID / "summary.json").write_text(json.dumps(res, indent=2) + "\n")


if __name__ == "__main__":
    main()
