"""Calibrate exact scale factors mapping test80 and sf-searchtree-000 scores to Stockfish 19 static
and Heracles 3.6 centipawns using 2,000 sampled positions per binpack (single-threaded, ~1s total).
"""
import ctypes
import subprocess
import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT / "research/continuations"))
from build import NET  # noqa: E402
BIG = ROOT / "research/bigdata"
DLL = ctypes.CDLL(str(BIG / "build/binpack_loader.dll"))
DLL.dump_sample_fens.argtypes = [
    ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, ctypes.c_int,
]
DLL.dump_sample_fens.restype = ctypes.c_int

PLAYER = ROOT / "research/rootwise/build/player.exe"


def check_stream(name: str, binpack: Path, filter_caps: int, has_wdl: int, n: int = 2000, stride: int = 50):
    tmp = BIG / f"build/sample_{name}.txt"
    got = DLL.dump_sample_fens(str(binpack).encode(), str(tmp).encode(), n, filter_caps, has_wdl, stride)
    lines = tmp.read_text().splitlines()
    raw_sc, res, fens = [], [], []
    for ln in lines:
        s, r, _, fen = ln.split("\t")
        raw_sc.append(float(s))
        res.append(int(r))
        fens.append(fen)
    raw_sc = np.array(raw_sc)
    res = np.array(res)
    out = subprocess.run(
        [str(PLAYER), str(NET), "settle"],
        input="\n".join(fens) + "\n",
        text=True, capture_output=True, check=True,
    ).stdout
    arr = np.array([ln.split() for ln in out.splitlines()], dtype=np.float64)
    h, s19, hq, s19q = arr[:, 0], arr[:, 1], arr[:, 2], arr[:, 3]
    # Note: player.exe `settle` prints H3.6 static, SF19 static (teacher_raw*2/7), H3.6 qsearch, SF19 qsearch!
    ok = (np.abs(raw_sc) <= 1000) & (np.abs(s19) <= 1000) & (np.abs(s19q) <= 1000)
    r, sf, sfq, hv = raw_sc[ok], s19[ok], s19q[ok], h[ok]
    # Check both linear regression AND std ratio vs SF19 static & SF19 qsearch & H3.6
    # Remember: SF19 static in player.c is teacher_raw * 2 / 7, which is 1.00 / 0.75 = 1.333x Heracles cp!
    # So Heracles-scale SF19 is sf_h = 0.75 * sf!
    sf_h = 0.75 * sf
    sfq_h = 0.75 * sfq
    print(f"\n=== {name} (N={got}, |sc|,|sf|<=1000: {ok.sum()}) ===")
    print(f"  raw_sc : mean={r.mean():+6.1f}  std={r.std():6.1f}  median|sc|={np.median(np.abs(r)):5.1f}")
    print(f"  SF19*0.75 static: mean={sf_h.mean():+6.1f}  std={sf_h.std():6.1f}  corr(r,sf)={np.corrcoef(r,sf_h)[0,1]:.4f}")
    print(f"  SF19*0.75 qsrch : mean={sfq_h.mean():+6.1f}  std={sfq_h.std():6.1f}  corr(r,sfq)={np.corrcoef(r,sfq_h)[0,1]:.4f}")
    print(f"  H3.6 static     : mean={hv.mean():+6.1f}  std={hv.std():6.1f}  corr(r,H3.6)={np.corrcoef(r,hv)[0,1]:.4f}")
    # Optimal least squares alpha mapping raw_sc -> sf_h and raw_sc -> sfq_h and raw_sc -> hv:
    a_sf = np.cov(sf_h, r)[0, 1] / np.var(r)
    a_sfq = np.cov(sfq_h, r)[0, 1] / np.var(r)
    a_h = np.cov(hv, r)[0, 1] / np.var(r)
    inv_sf = np.var(sf_h) / np.cov(sf_h, r)[0, 1]
    inv_sfq = np.var(sfq_h) / np.cov(sfq_h, r)[0, 1]
    print(f"  ratio std(sf_h)/std(r)={sf_h.std()/r.std():.4f} | std(sfq_h)/std(r)={sfq_h.std()/r.std():.4f} | std(H3.6)/std(r)={hv.std()/r.std():.4f}")
    print(f"  slope(sf_h~r)={a_sf:.4f} | 1/slope(r~sf_h)={inv_sf:.4f} | slope(sfq_h~r)={a_sfq:.4f} | 1/slope(r~sfq_h)={inv_sfq:.4f} | slope(H3.6~r)={a_h:.4f}")
    # Check piece-value scale using material differences!
    # Also check score distribution quantiles
    qs = np.percentile(np.abs(raw_sc), [25, 50, 75, 90, 95])
    qsf = np.percentile(np.abs(0.75 * s19), [25, 50, 75, 90, 95])
    print(f"  |raw| quantiles [25,50,75,90,95]: {np.round(qs, 1)}")
    print(f"  |sf_h| quantiles[25,50,75,90,95]: {np.round(qsf, 1)}")
    print(f"  quantile ratios sf_h/raw        : {np.round(qsf / np.maximum(qs, 1.0), 3)}")


def main():
    check_stream("test80", BIG / "data/test80-2022-08-aug-16tb7p.v6-dd.min.binpack", 1, 1, 2000, 100)
    check_stream("sf_searchtree", BIG / "data/sf-searchtree-000.v6.binpack", 0, 0, 2000, 100)


if __name__ == "__main__":
    main()
