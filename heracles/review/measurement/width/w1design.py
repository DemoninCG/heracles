"""Assemble a W1 stage design from w1build.py manifests (plan.md fixes every value).

Use:
  python -B w1design.py screen  OUT.json            S16: 4 arms x {raw, k90t8}, lines [10000, 12000)
  python -B w1design.py confirm OUT.json ARM [ARM]  C98: k90t8, lines [12000, 16000)
  python -B w1design.py smoke   OUT.json            G4: C48_s2 as a stand-in arm, 2 lines, 1,024 counts
"""
import json
from pathlib import Path
import sys

ENGINES = Path("/home/corban/heracles-tune-data/width/engines")
PRICES = {"N40": -6.1, "W64": 12.2, "W64q": 12.2, "W80q": 24.3, "SMOKE": 0.0}   # plan.md "Prices"
SWITCHES = ["ALPHARED1", "CORR", "CONTH", "SE"]
CPUS = ",".join(str(i) for i in range(12))


def engine(name):
    m = json.loads((ENGINES/name/"manifest.json").read_text())
    return {k: m[k] for k in ("exe", "exe_sha256", "heads", "head_sha256", "head_sums", "model_sha256")}


def design(name, stage, nodes, lines, arms, cals, stand_in=None):
    engines = {"C48": {"1": engine("C48_s1"), "2": engine("C48_s2")}}
    for arm in arms:
        engines[arm] = {s: engine(stand_in or f"{arm}_s{s}") for s in ("1", "2")}
    return dict(name=name, stage=stage, nodes=nodes, lines=lines, arms=arms, calibrations=cals,
                switches=SWITCHES, prices={a: PRICES[a] for a in arms}, workers=12, cpus=CPUS,
                engines=engines)


if __name__ == "__main__":
    kind, out = sys.argv[1], Path(sys.argv[2])
    if kind == "screen":
        d = design("W1-S16", "screen", 16384, [10000, 12000], ["N40", "W64", "W64q", "W80q"], ["raw", "k90t8"])
    elif kind == "confirm":
        arms = sys.argv[3:]
        assert 1 <= len(arms) <= 2
        d = design("W1-C98", "confirm", 98304, [12000, 16000], arms, ["k90t8"])
    elif kind == "g4":   # G4: every arm and seed pairing, 1,024 counts, legal moves only
        d = design("W1-G4", "screen", 1024, [10000, 10004], ["N40", "W64", "W64q", "W80q"], ["raw", "k90t8"])
    elif kind == "smoke":
        d = design("W1-smoke", "screen", 1024, [10000, 10004], ["SMOKE"], ["raw", "k90t8"], stand_in="C48_s2")
        d["workers"] = 2
        d["cpus"] = ""
    else:
        raise SystemExit(__doc__)
    out.write_text(json.dumps(d, indent=1)+"\n")
    print(f"wrote {out}: {d['name']} arms {d['arms']} lines {d['lines']} nodes {d['nodes']}")
