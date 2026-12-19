"""Build confirmation C's design from the F1 and F2 98k results (F1 Q4 + F2 decision 2/4).

A factor joins the package if its 98k 95% interval lies above zero:
  F1: any of THETA, SPC, DRAW, ALPHARED1, LMRDS, K90T8 (not NODES, not G8)
  F2: any of its eleven switches
Exit code 3 (and no design) if nothing qualifies.

Use: python -B make_C.py C.json
"""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
F1 = HERE.parent/"F1/F1-98k-result.json"
F2 = HERE.parent/"F2/F2-98k-result.json"
F1_ELIGIBLE = ("THETA", "SPC", "DRAW", "ALPHARED1", "LMRDS", "K90T8")


def main(dest):
    assert not dest.exists()
    picks, why = [], {}
    for path, eligible in ((F1, F1_ELIGIBLE), (F2, None)):
        res = json.loads(path.read_text())
        for f, e in res["effects"].items():
            if (eligible is None or f in eligible) and e["ci95"][0] > 0:
                if f not in picks:
                    picks.append(f)
                why.setdefault(f, []).append(f"{res['name']} {e['elo']:+.2f} [{e['ci95'][0]:+.2f}, {e['ci95'][1]:+.2f}]")
    print("package:", picks, json.dumps(why, indent=1))
    if not picks:
        sys.exit(3)
    base = json.loads((HERE.parent/"F2/F2-98k.json").read_text())   # F2 binary knows every switch
    design = dict(name="C", nodes=98304, factors=picks, why=why, lines=[24000, 27000],
                  max_pairs=3000, elo0=0.0, elo1=5.0, alpha=0.05, beta=0.05,
                  workers=12, cpus=base["cpus"], engine=base["engine"],
                  engine_sha256=base["engine_sha256"], head_checksums=base["head_checksums"],
                  theta_sha256=base["theta_sha256"], plan="../F2/plan.md (decision 4)")
    dest.write_text(json.dumps(design, indent=1)+"\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
