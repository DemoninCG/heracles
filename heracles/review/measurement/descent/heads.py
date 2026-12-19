"""D1 packages: combine the eight M7 readout directions using M8's frozen grades.

Each M7 direction is an integer change to X01's readout (8 phase buckets x
[bias, 48 side-to-move weights, 48 other weights]) whose two signs are exact
mirrors up to rounding. M8's frozen `cold.blend` forecast gave one grade gap
per direction (positive prefers +). No game result is used here.

  S (signs)    : step_i = sign(gap_i)
  G (gradient) : step_i = gap_i / RMS(gap)      (same squared norm as S)

A package of radius r adds round((r/16) * sum_i step_i * d_i) to X, where
d_i = head(i+) - X is the 16 cp step. A is the mirror image of G.

Use: python3 -B heads.py packages.json.gz menu.json
"""
import gzip
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
RES = HERE.parent/"resolution"
sys.path.insert(0, str(HERE.parents[2]/"trials"))
from integer import arrays, decode, encode, lut  # noqa: E402

X01 = Path("/home/corban/heracles-exact/heracles/build/exact/X01/heracles/engine")
ARMS = {"G4": ("G", 4), "G8": ("G", 8), "G16": ("G", 16), "S8": ("S", 8), "A8": ("A", 8)}


def load(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def build():
    menu = load(RES/"directions.json.gz")["arms"]
    book = load(RES/"forecast.json.gz")
    names = book["names"]
    gap = np.array(book["methods"]["cold.blend"]["gap"])
    se = np.array(book["methods"]["cold.blend"]["se"])
    X = np.array(menu["X"]["head"], dtype=np.int64)
    d = np.array([np.array(menu[n+"+"]["head"]) - X for n in names])
    mirror = np.abs(d + np.array([np.array(menu[n+"-"]["head"]) - X for n in names])).max()
    assert mirror <= 4, mirror
    steps = {"S": np.sign(gap), "G": gap/np.sqrt((gap**2).mean())}
    steps["A"] = -steps["G"]
    heads = {"X": X}
    for arm, (kind, r) in ARMS.items():
        delta = np.tensordot(steps[kind], d, axes=1) * (r/16)
        heads[arm] = X + np.rint(delta).astype(np.int64)
    return names, gap, se, steps, heads


def check(head):
    a = {"NNUE_W1": head[:, 1:].ravel(), "NNUE_B1": head[:, 0]}
    assert abs(head).max() <= 30000
    return lut(a)


def static_changes(heads):
    """Raw static score (cp, side to move) at M7 forecast roots above phase six."""
    a = arrays((X01/"nnue_data.h").read_text())
    w = decode(a)
    rows = load(RES/"panel.json.gz")["forecast"]
    import chess
    fens = []
    for r in rows:
        b = chess.Board()
        for m in r[2].split():
            b.push_uci(m)
        fens.append(b.fen())
    tables = {k: check(h) for k, h in heads.items()}
    out = {k: [] for k in heads}
    for fen in fens:
        k, mat, q = encode(fen, w, a["NNUE_B0"])
        if k < 3:  # buckets 0-2 (phase <= 6) are unchanged by every direction
            continue
        for name, h in heads.items():
            t = tables[name]
            out[name].append(mat + ((h[k, 0] + t[k, np.arange(96), q].sum()) >> 4))
    base = np.array(out["X"])
    return {k: float(np.sqrt(((np.array(v) - base)**2).mean())) for k, v in out.items() if k != "X"}, len(base)


def main(dest, menu_path):
    assert not dest.exists() and not menu_path.exists()
    names, gap, se, steps, heads = build()
    rms, n = static_changes(heads)
    report = {k: dict(kind=ARMS[k][0], radius=ARMS[k][1], static_rms_cp=round(rms[k], 3),
                      param_rms=float(np.sqrt(((heads[k]-heads["X"])**2).mean())))
              for k in ARMS}
    meta = dict(names=names, gap=gap.tolist(), se=se.tolist(),
                steps={k: v.tolist() for k, v in steps.items()},
                static_sample=n, report=report,
                inputs={p.name: __import__("hashlib").sha256(p.read_bytes()).hexdigest()
                        for p in (RES/"directions.json.gz", RES/"forecast.json.gz",
                                  X01/"nnue_data.h", Path(__file__))})
    with gzip.open(dest, "wt") as f:
        json.dump(dict(meta=meta, arms={k: {"head": h.tolist()} for k, h in heads.items()}), f)
    # race.py menu: every package as name+ against unchanged X as name-.
    race = {"X": {"head": heads["X"].tolist()}}
    for k in ARMS:
        race[k+"+"] = {"head": heads[k].tolist()}
        race[k+"-"] = {"head": heads["X"].tolist()}
    menu_path.write_text(json.dumps(dict(arms=race)))
    for k, v in report.items():
        print(k, v)
    print("steps G:", dict(zip(names, np.round(steps["G"], 3))))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
