"""Build and run a read-only observer on referee/inherit.py's three FULL shards.
From repo root: python -B research/independent/probe.py [--reuse]
"""
import os
from pathlib import Path
import re
import subprocess
import sys

os.environ["OPENBLAS_NUM_THREADS"] = os.environ["MKL_NUM_THREADS"] = "1"
import numpy as np

HERE = Path(__file__).resolve().parent
R, ROOT = HERE.parent, HERE.parents[1]
BIG, BUILD = R / "bigdata", HERE / "build"
sys.path.insert(0, str(R / "referee"))
from inherit import FULL

SHARDS = [R / f"referee/build/full{k}.bin" for k in range(3)]
OBS = np.dtype([(s, "<i4") for s in "h hp s sp f fp calls errors".split()] +
               [("j10", "<f4"), ("jt", "<f4"), ("d", "<i4", 48)])
SAMPLE = np.dtype([(s, "<i4") for s in "index best worst tests".split()] +
                  [(s, "<i4", 48) for s in "stand after shared reply".split()])


def observe(name="observe"):
    BUILD.mkdir(exist_ok=True)
    c = (BIG / "joint_family_play.py").read_text(encoding="utf8")
    perm = re.search(r"static const uint8_t H36_PERM\[112\].*?};", c, re.S)[0]
    (BUILD / "perm.h").write_text(perm + "\n")
    flags = ["-O3", "-march=native", "-fwrapv", "-ffast-math"]
    obj = BUILD / f"{name}.o"
    subprocess.run(["gcc", "-std=gnu11", *flags, "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
                    "-I", BUILD, "-I", ROOT / "heracles/engine", "-c", HERE / f"{name}.c", "-o", obj], check=True)
    exe = BUILD / f"{name}.exe"
    subprocess.run(["g++", "-std=c++20", *flags, "-static", "-Wl,--stack,33554432", obj,
                    "-I", R / "envelope", BIG / "joint_family_eval.cpp", BIG / "fam_v2_eval.cpp",
                    *(BIG / f"build/pb_{s}.o" for s in ("board", "movegen", "nnue")),
                    *sorted((R / "continuations/build").glob("sf_*.o")), "-lpthread", "-o", exe], check=True)
    outputs = ["obs.bin", "sample.bin"] if name == "observe" else ["replies.bin"]
    subprocess.run([exe, ROOT / "heracles/build/ceiling/dl/nn-1a298aa575a0.nnue",
                    *(BUILD / s for s in outputs), *SHARDS], cwd=ROOT, check=True)


def rms(x):
    return np.sqrt(np.mean(np.square(x, dtype=float)))


def load():
    x = np.concatenate([np.fromfile(p, FULL) for p in SHARDS])
    o = np.fromfile(BUILD / "obs.bin", OBS)
    z = np.fromfile(BUILD / "sample.bin", SAMPLE)
    assert len(x) == len(o) and np.array_equal(z["index"], np.arange(0, len(x), 8))
    return x, o, z


def report(x, o):
    # Reconstruct family.py's *two different* masks; its decomposition uses
    # the first. bigdata/export_joint_h36.py uses the second for calibration.
    ok = (x["kind"] == 1) & (np.abs(x["value"]) < 2000)
    use = (ok.sum(1) >= 4) & (np.abs(x["parent"]) < 1000)
    row, col = np.nonzero(ok & use[:, None])
    t, h = (x[s][row, col].astype(float) for s in ("value", "own"))
    d = o["d"][row, col].astype(float)
    n = np.bincount(row)
    def center(v):
        m = np.bincount(row, v) / np.maximum(n, 1)
        return m[n > 0], v - m[row]
    def within(v):
        return np.mean((np.bincount(row, v*v) / np.maximum(1, n-1))[n > 0])
    error = t - np.polyval(np.polyfit(h, t, 1), h)
    mean, diff = center(error)
    w = within(diff)
    s = mean.var() - (w/n[n > 0]).mean()
    print(f"family.py: {use.sum()} families, {len(t)} children; shared {s**.5:.2f} "
          f"within {w**.5:.2f} ICC {s/(s+w):.4f}")
    tc, dc, hc = (center(a)[1] for a in (t, d, h))
    for tag, a in (("constant", [dc*0]), ("H", [hc]), ("delta16_sp", [dc]), ("both", [dc, hc])):
        A = np.column_stack(a)
        print(tag, "within SD", round(within(tc-A@np.linalg.lstsq(A, tc, rcond=None)[0])**.5, 2))
    plain = x["kind"] == 1
    y = (x["value"] * plain).sum(1) / plain.sum(1)
    keep = (abs(y) < 1000) & (abs(x["parent_own"]) < 1000)
    print("calibration subset", keep.sum(), "min depth", x["depth"].min())
    print("No fit, all families, pass - 8 RMSE", round(rms(y-o["sp"]+8), 2))
    print(f'FAMH: {o["calls"].sum()}/{x["n"].sum()} legal quiets sent to SEE; '
          f'{o["calls"].mean():.3f}/family; {o["errors"].sum()} plain-status mismatches '
          f'in {np.count_nonzero(o["errors"])} families')
    # Fit intercepts/slopes only on shard 0. This diagnostic cannot undo any
    # prior fitting of the input models on the full dataset.
    first = np.arange(len(x)) < SHARDS[0].stat().st_size // FULL.itemsize
    train, test = first & keep, ~first & keep
    mine = (x["own"]*plain).sum(1) / plain.sum(1)
    for a, b in ((o["sp"], mine), (mine, y)):
        gain = b[train].std() / a[train].std()
        print("scale by moments (pass to H; H to S)", gain, b[train].mean()-gain*a[train].mean())
    print("level: fit/test", train.sum(), test.sum(), "(raw, affine, affine close |H|<150)")
    for name in ("h", "hp", "h hp", "f", "fp", "f fp", "h hp f fp", "s", "sp", "s sp", "j10", "jt",
                 "sp j10", "h hp jt", "jt j10"):
        a = np.column_stack([np.ones(len(y))] + [o[k] for k in name.split()])
        pred = a @ np.linalg.lstsq(a[train], y[train], rcond=None)[0]
        raw = rms((a[:, 1] - y)[test]) if a.shape[1] == 2 else np.nan
        err = pred - y
        print(f"{name:12s} {raw:6.2f} {rms(err[test]):6.2f} {rms(err[test & (abs(o['h']) < 150)]):6.2f}")
    print("ordinary teacher minus target mean, test", (o["s"]-y)[test].mean())
    print("pass - 8 test RMSE by phase bucket",
          [round(float(rms((y-o["sp"]+8)[test & (x["bkt"] == j)])), 2) for j in range(8)])
    for k in ("h", "s", "f"):
        print(k, "tempo mean/sd and by bkt:", end=" ")
        tempo = (o[k]-o[k+"p"]) / 2
        print(round(tempo[test].mean(), 1), round(tempo[test].std(), 1),
              [round(float(tempo[test & (x["bkt"] == j)].mean()), 1) for j in range(8)])


def game(x, o, z):
    idx = z["index"]
    x, o = x[idx], o[idx]
    # A row is a whole decision. All choices restricted to archived safe quiets.
    ok = x["kind"] == 1
    now, later = z["stand"], z["after"]
    pass_loss = o["sp"] - z["worst"]
    eligible = (z["shared"] != 30000) & ok
    shared = np.minimum(now, z["shared"])
    assert (shared >= later).all()
    print("one-capture game", len(x), ok.sum(), "children", z["tests"].sum(), "capture evaluations")
    # With the exact child stand and value of the eligible shared reply, what
    # gets missed? With only the eligibility bit and the pass loss, what moves?
    d = o["d"]
    for label, mask in (("all", pass_loss >= 0), ("pass loss <100", pass_loss < 100),
                        ("pass loss >=100", pass_loss >= 100)):
        def level(v):
            return (v*ok).sum(1)/ok.sum(1)
        def high(v):
            return np.where(ok, v, -1e8).max(1)
        print(label, int(mask.sum()), "families")
        def count(v):
            return int((v & mask[:, None] & ok).sum())
        big = now - later >= 100
        print("  children; stand misses >=100; still missed with shared reply; eligible; "
              "shared reply attains min on big misses:",
              count(ok), count(big), count(shared-later >= 100), count(eligible), count(big & (shared == later)))
        print("  family mean vs pass, shift mean / SD: static %.1f / %.1f; after %.1f / %.1f" %
              tuple(k for v in (level(now) - o["sp"], level(later) - z["worst"])
                    for k in (v[mask].mean(), v[mask].std())))
        print("  regret cp, >=100 count (ties by archive order)")
        for name, v in (("history", np.zeros_like(d)), ("H", x["own"]), ("delta", d),
                        ("delta + eligibility", d-pass_loss[:, None]*eligible),
                        ("delta + move victim", d-pass_loss[:, None]*(x["fr"] != ((z["best"]-1) % 64)[:, None])),
                        ("teacher static", now), ("teacher + shared", shared)):
            choice = np.where(ok, v, -1e8).argmax(1)
            reg = (high(later) - later[np.arange(len(x)), choice])[mask]
            print(f"    {name:21s} {reg.mean():6.2f} {(reg >= 100).sum():5d}")
    # Stable references for inspection; no rows discarded based on the result.
    for name, v in (("pass fails", abs((now*ok).sum(1)/ok.sum(1)-o["sp"])),
                    ("new reply", (shared-later).max(1))):
        i = int(v.argmax())
        print(name, "max at row", idx[i], "value", v[i])


if __name__ == "__main__":
    if "--reuse" not in sys.argv:
        observe()
    x, o, z = load()
    print(len(x), "rows;", len(z), "reply games")
    print("H mismatches", (x["parent_own"] != o["h"]).sum(),
          "SF clock/reset RMSE", rms(x["parent"] - o["s"]))
    report(x, o)
    game(x, o, z)
