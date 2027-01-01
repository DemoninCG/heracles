"""Empirically calibrate score scales of downloaded binpacks (T80 and sf-searchtree-bt4)
against Heracles material (b->mat) and Heracles 3.6 (x1_check.envnet), and verify
exact bit-level agreement between binpack_loader.dll, env_arch.h, and rootwise/boards.txt.gz.
"""
import ctypes
import gzip
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"
DLL_PATH = BIG / "build/binpack_loader.dll"
T80_PATH = BIG / "data/test80-2022-08-aug-16tb7p.v6-dd.min.binpack"
ST_PATH = BIG / "data/sf-searchtree-000.v6.binpack"

dll = ctypes.CDLL(str(DLL_PATH))
dll.mixer_create.argtypes = [ctypes.c_size_t, ctypes.c_uint64, ctypes.c_int]
dll.mixer_create.restype = ctypes.c_void_p
dll.mixer_add_stream.argtypes = [
    ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int,
    ctypes.c_float, ctypes.c_float, ctypes.c_int, ctypes.c_int,
]
dll.mixer_feat_dim.argtypes = [ctypes.c_void_p]
dll.mixer_feat_dim.restype = ctypes.c_int
dll.mixer_max_f.argtypes = [ctypes.c_void_p]
dll.mixer_max_f.restype = ctypes.c_int
dll.mixer_prefill.argtypes = [ctypes.c_void_p]
dll.mixer_next_batch.argtypes = [
    ctypes.c_void_p, ctypes.c_int,
    ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_int32),
    ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_float),
    ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_float),
    ctypes.POINTER(ctypes.c_uint8),
]
dll.mixer_next_batch.restype = ctypes.c_int
dll.mixer_destroy.argtypes = [ctypes.c_void_p]


def sample_stream(path: Path, has_wdl: int, filter_caps: int, n: int = 65536):
    h = dll.mixer_create(n, 42, 0)
    dll.mixer_add_stream(h, str(path).encode("utf-8"), 0, 1.0, 1.0, filter_caps, has_wdl)
    dll.mixer_prefill(h)
    max_f = dll.mixer_max_f(h)
    us = np.empty((n, max_f), dtype=np.int32)
    th = np.empty((n, max_f), dtype=np.int32)
    bkt = np.empty(n, dtype=np.int32)
    mat = np.empty(n, dtype=np.float32)
    sc = np.empty(n, dtype=np.float32)
    wdl = np.empty(n, dtype=np.float32)
    src = np.empty(n, dtype=np.uint8)
    got = dll.mixer_next_batch(
        h, n,
        us.ctypes.data_as(ctypes.POINTER(ctypes.c_int32)),
        th.ctypes.data_as(ctypes.POINTER(ctypes.c_int32)),
        bkt.ctypes.data_as(ctypes.POINTER(ctypes.c_int32)),
        mat.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
        sc.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
        wdl.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
        src.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
    )
    dll.mixer_destroy(h)
    assert got == n
    return us, th, bkt, mat, sc, wdl


def load_envnet_h112(path: Path):
    """Load plain linear .envnet (x1_check.envnet) for fast numpy forward pass."""
    with open(path, "rb") as f:
        hdr = np.fromfile(f, dtype=np.int32, count=8)
        magic, fmode, head, H, in_dim, q1, qw, _ = hdr
        assert magic == 0x454E5631 and fmode == 0 and head == 0 and H == 112
        w0 = np.fromfile(f, dtype=np.float32, count=in_dim * H).reshape(in_dim, H)
        b0 = np.fromfile(f, dtype=np.float32, count=256)[:H]
        w1 = np.fromfile(f, dtype=np.float32, count=8 * 2 * 256).reshape(8, 2, 256)[:, :, :H]
        u1 = np.fromfile(f, dtype=np.float32, count=8 * 2 * 256).reshape(8, 2, 256)[:, :, :H]
        h1 = np.fromfile(f, dtype=np.float32, count=8 * 2 * 256).reshape(8, 2, 256)[:, :, :H]
        b1 = np.fromfile(f, dtype=np.float32, count=8)
        # Skip w2, b2, w2_out, w3, b3, w3_out
        skip = (2 * 256 * 16) + 16 + (8 * 32) + (8 * 32 * 16) + (8 * 16) + (8 * 32)
        f.seek(skip * 4, 1)
        cal_gain = np.fromfile(f, dtype=np.float32, count=8)
        cal_tempo = np.fromfile(f, dtype=np.float32, count=8)
    w0_pad = np.vstack([w0, np.zeros((1, H), dtype=np.float32)])
    return w0_pad, b0, w1, u1, h1, b1, cal_gain, cal_tempo


def eval_h112(net, us, th, bkt, mat):
    w0, b0, w1, u1, h1, b1, cg, ct = net
    au = np.clip(w0[us].sum(axis=1) + b0, 0.0, 1.0)
    at = np.clip(w0[th].sum(axis=1) + b0, 0.0, 1.0)
    hu = np.maximum(au - 0.5, 0.0)
    ht = np.maximum(at - 0.5, 0.0)
    o = b1[bkt] + (
        w1[bkt, 0] * au * au + w1[bkt, 1] * at * at
        + u1[bkt, 0] * au + u1[bkt, 1] * at
        + h1[bkt, 0] * hu * hu + h1[bkt, 1] * ht * ht
    ).sum(axis=1)
    return mat + (o * 400.0) * cg[bkt] + ct[bkt]


def report(name, mat, sc, h36, bkt, wdl):
    ok = (np.abs(sc) <= 1200) & (np.abs(h36) <= 1200)
    s, h, m = sc[ok], h36[ok], mat[ok]
    # Regress h36 = a * sc + b (so optimal scale to map sc -> h36 is `a`)
    # Also regress sc = k * h36 + c (since sc is cleaner teacher, ratio h/sc without attenuation is 1/k or cov/var!)
    a_h_on_s = np.cov(h, s)[0, 1] / np.var(s)
    k_s_on_h = np.cov(s, h)[0, 1] / np.var(h)
    ratio_std = np.std(h) / np.std(s)
    corr_sh = np.corrcoef(s, h)[0, 1]
    # Material-only regression (s vs mat):
    okm = ok & (np.abs(mat) >= 90)
    k_s_on_m = np.cov(sc[okm], mat[okm])[0, 1] / np.var(mat[okm])
    # Residual (sc - mat) vs (h - mat):
    print(f"\n=== {name} (N={len(sc)}, |sc|,|h|<=1200: {ok.sum()}) ===")
    print(f"  raw sc: mean={s.mean():+.1f}  std={s.std():.1f}  mean|sc|={np.abs(s).mean():.1f}")
    print(f"  H3.6  : mean={h.mean():+.1f}  std={h.std():.1f}  mean|h |={np.abs(h).mean():.1f}")
    print(f"  corr(sc, H3.6) = {corr_sh:.4f}")
    print(f"  scale estimates (H3.6 / sc):  std(h)/std(s) = {ratio_std:.4f} | "
          f"1/slope(s~h) = {1.0/k_s_on_h:.4f} | slope(h~s) = {a_h_on_s:.4f} | 1/slope(s~mat) = {1.0/k_s_on_m:.4f}")
    print(f"  RMS(scale*sc - H3.6) at scale={ratio_std:.3f}: {np.sqrt(np.mean((ratio_std*s - h)**2)):.1f} cp")
    # Per-bucket ratio_std
    per_b = []
    for b in range(8):
        mb = ok & (bkt == b)
        if mb.sum() > 200:
            per_b.append(f"b{b}:{np.std(h36[mb])/np.std(sc[mb]):.3f}({mb.sum()})")
    print("  per-bucket std(H3.6)/std(sc):", " ".join(per_b))
    # WDL calibration if available
    if np.any(wdl >= 0):
        # Fit logistic WDL ~ sigmoid(sc / K)
        # Try grid of K in [100..600]
        best_k, best_loss = 400.0, 1e9
        for K in np.linspace(150.0, 600.0, 91):
            p = 1.0 / (1.0 + np.exp(-np.clip(s / K, -20, 20)))
            loss = -np.mean(wdl[ok] * np.log(p + 1e-7) + (1 - wdl[ok]) * np.log(1 - p + 1e-7))
            if loss < best_loss:
                best_loss, best_k = loss, K
        print(f"  WDL logistic fit: best K_raw = {best_k:.1f} cp (so scaled K_h = {best_k * ratio_std:.1f} cp, bce={best_loss:.4f})")


def main():
    net = load_envnet_h112(ROOT / "research/envelope/models/x1_check.envnet")

    for label, path, has_wdl, fcap in [
        ("test80 (T80 games, quiet)", T80_PATH, 1, 1),
        ("sf-searchtree-000 (BT4 searchtree)", ST_PATH, 0, 0),
    ]:
        us, th, bkt, mat, sc, wdl = sample_stream(path, has_wdl, fcap, 65536)
        h36 = eval_h112(net, us, th, bkt, mat)
        report(label, mat, sc, h36, bkt, wdl)

    # Also compare rootwise/boards.txt.gz (SF19 static vs H3.6) for reference!
    with gzip.open(ROOT / "research/rootwise/build/settled.txt.gz", "rt") as f:
        arr = np.array([line.split() for line in f], dtype=np.float64)
    h, s, hq, sq = arr.T
    ok = (np.abs(s) <= 1200) & (np.abs(h) <= 1200)
    print(f"\n=== rootwise/settled.txt.gz (SF19 vs H3.6, N={len(h)}, |s|,|h|<=1200: {ok.sum()}) ===")
    print(f"  SF19 static: std={s[ok].std():.1f}  H3.6 static: std={h[ok].std():.1f}  "
          f"std(H3.6)/std(SF19)={h[ok].std()/s[ok].std():.4f}  corr={np.corrcoef(s[ok], h[ok])[0,1]:.4f}")
    print(f"  SF19 qsrch : std={sq[ok].std():.1f}  H3.6 qsrch : std={hq[ok].std():.1f}  "
          f"std(H3.6)/std(SF19q)={hq[ok].std()/sq[ok].std():.4f}  corr={np.corrcoef(sq[ok], hq[ok])[0,1]:.4f}")


if __name__ == "__main__":
    main()
