#!/usr/bin/env python3
"""Heracles 3.5 §11 Deep Follow-Up:
1. Map the (g_pos, alpha, mean_T) surface around the +39..+42 Elo winners on H112!
2. Cleanly isolate whether suppressing W_tmp variance (alpha=0.0 vs 0.5 vs 1.0)
   beats simple (g_pos, bias) calibration at the SAME optimal (g_pos, T)!
3. Run 512-pair fresh confirmation (lines 32700..33212, NEVER seen by 3.4!) on the winner!
"""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import subprocess as sp

LAB = Path("/home/corban/heracles/heracles")
OUT = LAB / "build/v35/s11_deep"
EVID = LAB / "review/measurement/v35/s11_deep"

sys.path.insert(0, str(LAB / "review/measurement/v35"))
import s11_s17_pilot as p1  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v34/final"))
import engine34  # noqa: E402

# Each spec: (alpha_fn, gpos_fn, target_T_fn)
# Remember: locked 3.4 ALREADY has K90T8 (0.90x on b>=3, 1.00x on b<3).
SPECS = {
    # Pure tempo sweep at alpha=1.0 (simple bias-only control at low tempo!) vs alpha=0.5 vs alpha=0.0
    "a10_g100_t12": (lambda b: 1.0, lambda b: 1.00, lambda b, m: 12.0),
    "a05_g100_t12": (lambda b: 0.5, lambda b: 1.00, lambda b, m: 12.0),
    "a00_g100_t06": (lambda b: 0.0, lambda b: 1.00, lambda b, m:  6.0),
    # Positional gain sweep at optimal low tempo T=12 (testing alpha=1.0 vs 0.5 vs 0.0!)
    "a10_g090_t12": (lambda b: 1.0, lambda b: 0.90, lambda b, m: 12.0),
    "a05_g090_t12": (lambda b: 0.5, lambda b: 0.90, lambda b, m: 12.0),
    "a00_g090_t12": (lambda b: 0.0, lambda b: 0.90, lambda b, m: 12.0),
    "a05_g085_t12": (lambda b: 0.5, lambda b: 0.85, lambda b, m: 12.0),
    "a05_g090_t08": (lambda b: 0.5, lambda b: 0.90, lambda b, m:  8.0),
    # Phase-aware tempo: keep higher tempo in pawn/late EG (b0=30, b1=16, b2..7=10) + g_pos=0.90
    "a05_g090_tph": (lambda b: 0.5, lambda b: 0.90, lambda b, m: 28.0 if b == 0 else (16.0 if b == 1 else 10.0)),
    # Separate g_pos for EG vs MG: b<3 already unscaled (1.0x), b>=3 already 0.90x -> try uniform 0.85x total (b<3: 0.85, b>=3: 0.94)
    "a05_guni85_t10": (lambda b: 0.5, lambda b: 0.85 if b < 3 else 0.944, lambda b, m: 10.0),
}


def build_spec(name: str, stats) -> Path:
    arm_dir = OUT / name
    uci_bin = arm_dir / "uci"
    if uci_bin.exists():
        return uci_bin
    arm_dir.mkdir(parents=True, exist_ok=True)
    a_fn, g_fn, t_fn = SPECS[name]
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        src = engine34.extract(Path(td))
        eng = src / "engine"
        b1_new = p1.rewrite_head(eng / "nnue_data_v33.h", a_fn, g_fn, t_fn, stats)
        srcs = [str(eng / "engine_unity.c"), str(eng / "uci.c")]
        sp.run(["gcc", "-O3", "-std=c99", *p1.BASE_FLAGS, "-I", str(eng), *srcs, "-o", str(uci_bin)], check=True)
        (arm_dir / "meta.json").write_text(json.dumps({"name": name, "b1": b1_new}, indent=2) + "\n")
    out = sp.check_output([str(uci_bin)], input=b"uci\nisready\nposition startpos\ngo nodes 2048\nquit\n").decode()
    assert "bestmove " in out
    return uci_bin


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--lo", type=int, default=3300)
    ap.add_argument("--hi", type=int, default=3556)  # 256 pairs on fresh lines 3300..3556!
    ap.add_argument("arms", nargs="*", default=list(SPECS.keys()))
    args = ap.parse_args()

    stats = p1.measure_warm_tempo()
    p1.EVID = EVID
    res = []
    for name in args.arms:
        exe = build_spec(name, stats)
        r = p1.run_screen(name, exe, workers=args.workers, lo=args.lo, hi=args.hi)
        res.append(r)

    print("\n" + "=" * 84)
    print(f"§11 DEEP CALIBRATION SUMMARY ({args.hi - args.lo} pairs @ 98,304 counts vs locked 3.4)")
    print("=" * 84)
    for r in sorted(res, key=lambda x: -x["elo"]):
        print(f"  {r['arm']:20s}: Elo {r['elo']:+6.2f} [{r['ci95'][0]:+6.2f}, {r['ci95'][1]:+6.2f}]  WDL={r['wdl']}  penta={r['penta']}")
    (EVID / "summary.json").write_text(json.dumps(res, indent=2) + "\n")


if __name__ == "__main__":
    main()
