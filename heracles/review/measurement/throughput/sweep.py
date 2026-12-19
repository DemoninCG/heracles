"""Run the T1 sweep and soak (plan.md), one configuration at a time.

Use: python -B sweep.py RUNS_DIR      (launch detached; takes about 75 minutes)
"""
from datetime import datetime
import json
from pathlib import Path
import subprocess as sp
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from report import choose, eligible, summarize  # noqa: E402

PY = sys.executable
SPREAD = {1: "any:1", 2: "0,6", 4: "0,6,2,8", 6: "0,2,4,6,8,10",
          12: ",".join(map(str, range(12)))}
CONFIGS = (  # name, profile, CPU ceiling %, workers
    ("B1q60", "balanced", 60, 1),
    ("B2", "balanced", 200, 2),
    ("P4", "power-saver", 400, 4),
    ("P6", "power-saver", 600, 6),
    ("B4", "balanced", 400, 4),
    ("P12", "power-saver", 1200, 12),
    ("B6", "balanced", 600, 6),
)
SECONDS, GAP, SOAK = 360, 45, 1200


def profile():
    return sp.check_output(["powerprofilesctl", "get"], text=True).strip()


def launch(folder, name, power, quota, workers, seconds, stage):
    cmd = [PY, "-B", str(HERE/"mguard.py"), str(quota), str(folder/f"{name}.tsv"),
           PY, "-B", str(HERE/"bench.py"), str(folder/f"{name}.jsonl"), str(seconds),
           stage, SPREAD[workers]]
    if power == "power-saver":
        cmd = ["powerprofilesctl", "launch", "-p", "power-saver",
               "-r", "Heracles throughput test", "--", *cmd]
    before = profile()
    if before != "balanced":
        raise SystemExit(f"profile is {before!r} before {name}; expected balanced")
    rec = dict(name=name, profile=power, quota=quota, workers=workers, seconds=seconds,
               stage=stage, began=datetime.now().astimezone().isoformat(timespec="seconds"),
               mono0=time.monotonic())
    with (folder/f"{name}.log").open("w") as log:
        rec["rc"] = sp.run(cmd, stdout=log, stderr=sp.STDOUT, stdin=sp.DEVNULL).returncode
    rec["mono1"] = time.monotonic()
    rec["after"] = profile()
    rec["ran"] = rec["rc"] == 0 and (folder/f"{name}.jsonl").exists()
    return rec


def main(folder):
    folder.mkdir(parents=True, exist_ok=True)
    state = dict(plan="plan.md", configs=[], soak=[])

    def save():
        (folder/"sweep.json").write_text(json.dumps(state, indent=1)+"\n")

    for i, (name, power, quota, workers) in enumerate(CONFIGS):
        if name == "B6":
            b4 = [c for c in state["configs"] if c["name"] == "B4" and c["ran"]]
            s = b4 and summarize(folder, "B4")
            if not (s and eligible(s) and s["temp_tail"] <= 75.0):
                state["configs"].append(dict(name=name, ran=False, skipped="B4 not cool enough (plan.md)"))
                save()
                continue
        if i:
            time.sleep(GAP)
        state["configs"].append(launch(folder, name, power, quota, workers, SECONDS, "mid"))
        save()
        print(name, "rc", state["configs"][-1]["rc"], flush=True)
    pick = choose([summarize(folder, c["name"]) for c in state["configs"] if c["ran"]])
    state["selected"] = pick and pick["name"]
    save()
    if pick:
        _, power, quota, workers = next(c for c in CONFIGS if c[0] == pick["name"])
        time.sleep(GAP)
        state["soak"].append(launch(folder, pick["name"]+"-soak", power, quota, workers, SOAK, "deep"))
        save()
    print("done; selected", state["selected"], flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]).resolve())
