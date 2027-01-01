"""Non-overfitting 5-epoch warm-start from x1.net on full 3.67M SF19 static dataset (matching W0_static +13.6 Elo),
testing KB4P, sparse 3-bit L2(16), and 864 Visibility Threats directly vs shipped Heracles 3.6."""

from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_ladder as RL

TRAIN_EXE = HERE / "build/train_env.exe"
CAL_EXE = HERE / "build/check_tempo.exe"
INIT_NET = HERE / "models/x1_check.envnet"
DATA = HERE / "data/env_data.bin"
MODELS = HERE / "models"

SPECS = [
    ("W2a_KB4P_3M", "kb4p",    "linear", 5, 0.0006, 0.005, 0.50e-6,  9300),
    ("W3_L2_3M",    "plain",   "l2",     5, 0.0008, 0.005, 0.25e-6, 11660),
    ("W5a_T_3M",    "plain+t", "linear", 5, 0.0008, 0.005, 0.50e-6, 10000),
]


def main():
    paths = [str(MODELS / "W0_static.envnet")]
    for name, feat, head, ep, lr, wdd, sp, clk in SPECS:
        out = MODELS / f"{name}.envnet"
        log = MODELS / f"{name}.log"
        print(f"\n=== Warm-start 3.67M {name} ({feat}/{head}) ===", flush=True)
        cmd = [
            str(TRAIN_EXE), "--data", str(DATA), "--init", str(INIT_NET), "--save", str(out),
            "--feat", feat, "--head", head, "--H", "112",
            "--epochs", str(ep), "--batch", "8192", "--avg", "3",
            "--lr", str(lr), "--lrmin", "0.00002", "--wd", "0.0005", "--wd-delta", str(wdd),
            "--sparse", str(sp), "--qat-l1", "1", "--threads", "2", "--seed", "7",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=True)
        print(res.stdout, end="", flush=True)
        cal = subprocess.check_output([str(CAL_EXE), str(DATA), str(out), str(out)], text=True)
        print(cal, end="", flush=True)
        log.write_text(res.stdout + "\n" + cal, encoding="utf-8")
        paths.append(str(out))

    subprocess.run([sys.executable, "-B", str(HERE / "check_verdicts.py"), *paths], check=True)
    for name, _, _, _, _, _, _, clk in SPECS:
        mp = MODELS / f"{name}.envnet"
        RL.run_match(name, mp, 16384, "H", 16384, first=100, pairs=64, workers=2, tag_suffix="-vsH-eq16k")
        pbud = max(64, 64 * round((16384 * 8800.0 / clk) / 64.0))
        RL.run_match(name, mp, pbud, "H", 16384, first=100, pairs=64, workers=2, tag_suffix="-vsH-pr16k")


if __name__ == "__main__":
    main()
