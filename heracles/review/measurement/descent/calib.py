"""D1b calibration heads: scale the neural output and/or lower the side-to-move constant.

Only buckets 3-7 (phase > 6) change, as in M4's 48 cp bias and gain edits.
  K90, K80 : W1 and B1 multiplied by .9 / .8 (neural output before material)
  T8, T16  : B1 lowered by 128 / 256 sixteenths = 8 / 16 cp for the side to move
  K90T8    : both

Use: python3 -B calib.py calib.json.gz
"""
import gzip
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from heads import RES, X01, check, load, static_changes  # noqa: E402

ARMS = {"K90": (.9, 0), "K80": (.8, 0), "T8": (1, 128), "T16": (1, 256), "K90T8": (.9, 128)}


def build():
    X = np.array(load(RES/"directions.json.gz")["arms"]["X"]["head"], dtype=np.int64)
    heads = {"X": X}
    for name, (gain, tempo) in ARMS.items():
        h = X.copy()
        h[3:] = np.rint(X[3:]*gain).astype(np.int64)
        h[3:, 0] -= tempo
        check(h)
        heads[name] = h
    return heads


def main(dest):
    assert not dest.exists()
    heads = build()
    rms, n = static_changes(heads)
    report = {k: dict(gain=ARMS[k][0], tempo_cp=ARMS[k][1]/16, static_rms_cp=round(rms[k], 3)) for k in ARMS}
    import hashlib
    meta = dict(report=report, static_sample=n,
                inputs={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in (RES/"directions.json.gz", X01/"nnue_data.h", Path(__file__))})
    with gzip.open(dest, "wt") as f:
        json.dump(dict(meta=meta, arms={k: {"head": h.tolist()} for k, h in heads.items()}), f)
    for k, v in report.items():
        print(k, v)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
