"""Signed probes of the eight M7 directions around any base head (for a second step).

Writes a race.py menu with name+ = base + (r/16) d_i and name- = base - (r/16) d_i,
where d_i = head(i+) - X from M7. The base is any arm of packages.json.gz.

Use: python3 -B around.py BASE RADIUS OUT.json
"""
import gzip
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
RES = HERE.parent/"resolution"
sys.path.insert(0, str(HERE.parents[2]/"trials"))
from integer import lut  # noqa: E402


def load(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def main(base_name, radius, dest):
    assert not dest.exists()
    menu = load(RES/"directions.json.gz")["arms"]
    names = load(RES/"forecast.json.gz")["names"]
    X = np.array(menu["X"]["head"], dtype=np.int64)
    base = np.array(load(HERE/"packages.json.gz")["arms"][base_name]["head"], dtype=np.int64)
    arms = {"X": {"head": base.tolist()}}
    for n in names:
        d = (np.array(menu[n+"+"]["head"]) - X) * (radius/16)
        for s, sign in (("+", 1), ("-", -1)):
            h = base + np.rint(sign*d).astype(np.int64)
            assert abs(h).max() <= 30000
            lut({"NNUE_W1": h[:, 1:].ravel(), "NNUE_B1": h[:, 0]})
            arms[n+s] = {"head": h.tolist()}
    dest.write_text(json.dumps(dict(base=base_name, radius=radius, arms=arms)))
    print("wrote", dest, len(arms)-1, "heads around", base_name, "at radius", radius)


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]), Path(sys.argv[3]))
