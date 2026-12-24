#!/usr/bin/env python3
"""Heracles 3.5 §16 Group A + Group B Combined Confirmation & §17 q2_raw Stack Check.

Tests the exact frozen Group A (+21.74 Elo) + Group B (+19.70 Elo) SPSA parameters
combined (`groupAB_t12`) on 256 completely fresh pairs (lines 7300..7556 @ 98,304 counts):
  1. groupAB_t12 vs a10_g100_t12 (net SPSA gain over §11 calibrated H112!)
  2. groupAB_t12 vs groupA_t12   (does Group B add cleanly on top of Group A?)
  3. groupAB_t12 vs groupB_t12   (does Group A add cleanly on top of Group B?)
  4. groupAB_t12_q2raw vs groupAB_t12 (does §17 q2_raw still stack on top of tuned search?)
  5. groupAB_t12_t16 vs groupAB_t12   (does T=+16 cp edge out T=+12 cp on tuned search?)
"""
import argparse
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile

LAB = Path("/home/corban/heracles/heracles")
OUT = LAB / "build/v35/s16_ab"
EVID = LAB / "review/measurement/v35/s16_ab"
BASE_T12 = LAB / "build/v35/s11_deep/a10_g100_t12/uci"

sys.path.insert(0, str(LAB / "review/measurement/v34/final"))
import engine34  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v35"))
import s11_s17_pilot as p1  # noqa: E402
import s11_s17_stack as st  # noqa: E402


def build_hardcoded(name: str, params: dict, stats, target_t: float = 12.0, q2_raw: bool = False) -> Path:
    """Compile a clean non-HERACLES_TUNE UCI binary with exact hardcoded constants (matching 68k!)."""
    arm_dir = OUT / name
    exe = arm_dir / "uci"
    if exe.exists():
        return exe
    arm_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        src = engine34.extract(Path(td))
        eng = src / "engine"
        p1.rewrite_head(eng / "nnue_data_v33.h", lambda b: 1.0, lambda b: 1.00, lambda b, m: target_t, stats)
        if q2_raw:
            st.patch_q2_parent(eng, "raw")

        # Patch tune_params.h defaults & build WITH HERACLES_TUNE? Better: patch tune_params.h + correction.h + quiet.h
        # so the binary starts with the EXACT frozen defaults out of the box!
        tp = (eng / "tune_params.h").read_text()
        tp += "\nTP(corr_gain,      16)\nTP(q_margin,       32)\n"
        for k, v in params.items():
            import re
            pat = rf"TP\(\s*{k}\s*,\s*-?\d+\s*\)"
            assert re.search(pat, tp), f"Param {k} not found in tune_params.h"
            tp = re.sub(pat, f"TP({k}, {int(v)})", tp, count=1)
        (eng / "tune_params.h").write_text(tp)

        ch = (eng / "correction.h").read_text()
        old_c = "    Score v = raw + (c >> 4);"
        new_c = "#ifdef HERACLES_TUNE\n    Score v = raw + (Score)(((int32_t)c * tp_corr_gain) >> 8);\n#else\n    Score v = raw + (c >> 4);\n#endif"
        ch = ch.replace(old_c, new_c, 1)
        (eng / "correction.h").write_text(ch)

        qh = (eng / "quiet.h").read_text()
        qh = qh.replace("Q_MARGIN", "tp_q_margin")
        (eng / "quiet.h").write_text(qh)

        srcs = [str(eng / "engine_unity.c"), str(eng / "uci.c")]
        sp.run(["gcc", "-O3", "-std=c99", "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=32",
                "-DHERACLES_TUNE", "-I", str(eng), *srcs, "-o", str(exe)], check=True)
    out = sp.check_output([str(exe)], input=b"uci\nisready\nposition startpos\ngo nodes 4096\nquit\n").decode()
    assert "bestmove " in out
    return exe


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--pairs", type=int, default=256)
    ap.add_argument("--lo", type=int, default=7300)
    args = ap.parse_args()

    EVID.mkdir(parents=True, exist_ok=True)
    fa = json.loads((LAB / "review/measurement/v35/s16_spsa/groupA_prune_lmr_t12/frozen.json").read_text())
    fb = json.loads((LAB / "review/measurement/v35/s16_spsa/groupB_hist_corr_q_t12/frozen.json").read_text())
    fab = {**fa, **fb}

    stats = p1.measure_warm_tempo()
    u_a   = build_hardcoded("groupA_t12", fa, stats, target_t=12.0, q2_raw=False)
    u_b   = build_hardcoded("groupB_t12", fb, stats, target_t=12.0, q2_raw=False)
    u_ab  = build_hardcoded("groupAB_t12", fab, stats, target_t=12.0, q2_raw=False)
    u_abq = build_hardcoded("groupAB_t12_q2raw", fab, stats, target_t=12.0, q2_raw=True)
    u_ab16 = build_hardcoded("groupAB_t16", fab, stats, target_t=16.0, q2_raw=False)

    p1.EVID = EVID
    res = []
    for tag, test_e, base_e in [
        ("groupAB_vs_t12",       u_ab,   BASE_T12),
        ("groupAB_vs_groupA",    u_ab,   u_a),
        ("groupAB_vs_groupB",    u_ab,   u_b),
        ("groupAB_q2raw_vs_AB",  u_abq,  u_ab),
        ("groupAB_t16_vs_AB",    u_ab16, u_ab),
    ]:
        p1.V34_UCI = base_e
        res.append(p1.run_screen(tag, test_e, workers=args.workers, lo=args.lo, hi=args.lo + args.pairs))

    (EVID / "summary.json").write_text(json.dumps({"frozen_A": fa, "frozen_B": fb, "results": res}, indent=2) + "\n")
    print("\n" + "=" * 84)
    print(f"§16 GROUP A+B STACKING CONFIRMATION ({args.pairs} fresh pairs @ 98,304 counts)")
    print("=" * 84)
    for r in res:
        print(f"  {r['arm']:24s}: Elo {r['elo']:+6.2f} [{r['ci95'][0]:+6.2f}, {r['ci95'][1]:+6.2f}]  WDL={r['wdl']}")


if __name__ == "__main__":
    main()
