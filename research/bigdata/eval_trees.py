"""Fast, leak-free unseen search-tree benchmark matching research/rootwise/where.py bit-for-bit.

Caches all 181,252 unseen dev search-tree boards from research/rootwise/build/boards.txt.gz
and settled.txt.gz into research/bigdata/build/unseen_trees.npz, and exposes:
  - load_unseen_trees() -> dict of arrays + tree group boundaries
  - extract_features(feat_mode, cache_dict) -> (us_idx, th_idx) via binpack_loader.dll
  - score_predictions(pred_stm, trees_data) -> (static_sd, same_mover_order_pct, slope)
    matching rootwise/where.py's exact per-tree demeaned slope & tempo metric!

Running this script directly builds the cache and verifies H3.6 (x1_check.envnet) matches
rootwise/settled.txt.gz and rootwise/where.py's exact baseline numbers!
"""
import ctypes
import gzip
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"
RW_OUT = ROOT / "research/rootwise/build"
CACHE_NPZ = BIG / "build/unseen_trees.npz"
DLL_PATH = BIG / "build/binpack_loader.dll"

PIECE = {c: i for i, c in enumerate("PNBRQKpnbrqk")}
HER_MAT = np.array([94, 338, 353, 518, 981, 0], dtype=np.int32)
PHASE_W = np.array([0, 1, 1, 2, 4, 0], dtype=np.int32)
PHASE_BKT = np.array([0, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5, 5, 6, 6, 6, 6, 7, 7, 7, 7, 7], dtype=np.uint8)

_DLL = None


def get_dll():
    global _DLL
    if _DLL is None:
        _DLL = ctypes.CDLL(str(DLL_PATH))
        _DLL.feat_dim_mode.argtypes = [ctypes.c_int]
        _DLL.feat_dim_mode.restype = ctypes.c_int
        _DLL.max_f_mode.argtypes = [ctypes.c_int]
        _DLL.max_f_mode.restype = ctypes.c_int
        _DLL.extract_boards.argtypes = [
            ctypes.c_int, ctypes.c_int,
            ctypes.POINTER(ctypes.c_uint8), ctypes.POINTER(ctypes.c_uint8),
            ctypes.POINTER(ctypes.c_uint8), ctypes.POINTER(ctypes.c_uint8),
            ctypes.POINTER(ctypes.c_uint8), ctypes.POINTER(ctypes.c_uint8),
            ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_int32),
        ]
    return _DLL


def build_cache():
    sq_list, pc_list, nf_list, stm_list, wk_list, bk_list, bkt_list, mat_list = [], [], [], [], [], [], [], []
    group_ends = []
    cur = 0
    rows_in_grp = 0
    with gzip.open(RW_OUT / "boards.txt.gz", "rt") as f:
        for line in f:
            if line[0] in "r[":
                if rows_in_grp > 0:
                    group_ends.append(cur)
                    rows_in_grp = 0
                continue
            _, _, _, fen = line.rstrip("\n").split("\t")
            parts = fen.split()
            board_str, side_ch = parts[0], parts[1]
            sq = np.zeros(32, dtype=np.uint8)
            pc = np.zeros(32, dtype=np.uint8)
            nf = 0
            wk = bk = 0
            phase = 0
            mat_w = 0
            for r, row in enumerate(board_str.split("/")):
                c = 0
                for ch in row:
                    if ch.isdigit():
                        c += int(ch)
                    else:
                        s = 8 * (7 - r) + c
                        p = PIECE[ch]
                        sq[nf] = s
                        pc[nf] = p
                        nf += 1
                        pt = p % 6
                        if p == 5:
                            wk = s
                        elif p == 11:
                            bk = s
                        phase += PHASE_W[pt]
                        mat_w += HER_MAT[pt] if p < 6 else -HER_MAT[pt]
                        c += 1
            stm = 1 if side_ch == "b" else 0
            sq_list.append(sq)
            pc_list.append(pc)
            nf_list.append(nf)
            stm_list.append(stm)
            wk_list.append(wk)
            bk_list.append(bk)
            bkt_list.append(PHASE_BKT[min(phase, 24)])
            mat_list.append(-mat_w if stm else mat_w)
            cur += 1
            rows_in_grp += 1
    if rows_in_grp > 0:
        group_ends.append(cur)

    with gzip.open(RW_OUT / "settled.txt.gz", "rt") as f:
        settled = np.array([ln.split() for ln in f], dtype=np.float32)
    assert len(settled) == cur, f"Mismatch {len(settled)} vs {cur}"

    np.savez(
        CACHE_NPZ,
        sq=np.stack(sq_list),
        pc=np.stack(pc_list),
        nf=np.array(nf_list, dtype=np.uint8),
        stm=np.array(stm_list, dtype=np.uint8),
        wk=np.array(wk_list, dtype=np.uint8),
        bk=np.array(bk_list, dtype=np.uint8),
        bkt=np.array(bkt_list, dtype=np.int32),
        mat_stm=np.array(mat_list, dtype=np.float32),
        h36=settled[:, 0],
        sf19=settled[:, 1],
        h36_q=settled[:, 2],
        sf19_q=settled[:, 3],
        group_ends=np.array(group_ends, dtype=np.int32),
    )
    print(f"Cached {cur} unseen tree boards ({len(group_ends)} trees) -> {CACHE_NPZ}")


def load_unseen_trees():
    if not CACHE_NPZ.exists():
        build_cache()
    d = np.load(CACHE_NPZ)
    return {k: d[k] for k in d.files}


def extract_features(feat_mode: int, data: dict):
    dll = get_dll()
    N = len(data["nf"])
    max_f = dll.max_f_mode(feat_mode)
    us = np.empty((N, max_f), dtype=np.int32)
    th = np.empty((N, max_f), dtype=np.int32)
    sq = np.ascontiguousarray(data["sq"], dtype=np.uint8)
    pc = np.ascontiguousarray(data["pc"], dtype=np.uint8)
    nf = np.ascontiguousarray(data["nf"], dtype=np.uint8)
    stm = np.ascontiguousarray(data["stm"], dtype=np.uint8)
    wk = np.ascontiguousarray(data["wk"], dtype=np.uint8)
    bk = np.ascontiguousarray(data["bk"], dtype=np.uint8)
    dll.extract_boards(
        feat_mode, N,
        sq.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
        pc.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
        nf.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
        stm.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
        wk.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
        bk.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
        us.ctypes.data_as(ctypes.POINTER(ctypes.c_int32)),
        th.ctypes.data_as(ctypes.POINTER(ctypes.c_int32)),
    )
    return us, th, dll.feat_dim_mode(feat_mode), max_f


def score_predictions(pred_stm: np.ndarray, data: dict, target_key: str = "sf19"):
    """Exact copy of research/rootwise/where.py's unseen-tree metric!"""
    v = np.asarray(pred_stm, dtype=np.float64)
    t = np.asarray(data[target_key], dtype=np.float64)
    stm = data["stm"].astype(bool)
    ends = data["group_ends"]

    at = 0
    num = 0.0
    den = 0.0
    parts = []
    for end in ends:
        i = slice(at, int(end))
        at = int(end)
        black = stm[i]
        sign = np.where(black, -1.0, 1.0)
        b = np.clip(v[i], -1500.0, 1500.0).copy()
        y = np.clip(t[i], -1500.0, 1500.0).copy()
        b -= 0.5 * (b[black].mean() + b[~black].mean())
        y -= 0.5 * (y[black].mean() + y[~black].mean())
        b = b * sign
        y = y * sign
        b -= b.mean()
        y -= y.mean()
        num += float(b @ y)
        den += float(b @ b)
        parts.append((b, y, black))
    slope = num / max(den, 1e-12)
    rng = np.random.default_rng(3)
    res, good = [], []
    for b, y, black in parts:
        e = np.clip(y - slope * b, -400.0, 400.0)
        res.append(float((e ** 2).mean()))
        j, k = rng.integers(len(b), size=(2, 1500))
        ok = (black[j] == black[k]) & (np.abs(y[j] - y[k]) >= 20.0)
        good.append(float(np.mean((b[j] - b[k])[ok] * (y[j] - y[k])[ok] > 0.0)))
    return float(np.mean(res) ** 0.5), float(100.0 * np.mean(good)), float(slope)


def score_quiet_tactical(pred_stm: np.ndarray, data: dict):
    """Break down static error on quiet (|sf19-sf19_q|<30) vs tactical (>=30) unseen tree nodes."""
    quiet = np.abs(data["sf19"] - data["sf19_q"]) < 30.0
    out = []
    for mask in (quiet, ~quiet):
        v = np.clip(pred_stm[mask], -1500.0, 1500.0).astype(np.float64)
        y = np.clip(data["sf19"][mask], -1500.0, 1500.0).astype(np.float64)
        b = data["stm"][mask] == 1
        s = np.where(b, -1.0, 1.0)
        v = (v - 0.5 * (v[b].mean() + v[~b].mean())) * s
        y = (y - 0.5 * (y[b].mean() + y[~b].mean())) * s
        v -= v.mean()
        y -= y.mean()
        sl = float((v @ y) / max(float(v @ v), 1e-12))
        err = np.clip(y - sl * v, -400.0, 400.0)
        out.append((float((err ** 2).mean() ** 0.5), sl))
    return out[0], out[1]  # (quiet_sd, q_slope), (tact_sd, t_slope)


def main():
    data = load_unseen_trees()
    sd_h, ord_h, sl_h = score_predictions(data["h36"], data)
    print(f"H3.6 (settled.txt.gz ground truth): static_sd={sd_h:.2f} cp  order={ord_h:.2f}%  slope={sl_h:.4f}")

    # Verify x1_check.envnet through binpack_loader.dll matches H3.6 bit-exact!
    from check_scales import load_envnet_h112, eval_h112
    net = load_envnet_h112(ROOT / "research/envelope/models/x1_check.envnet")
    us, th, _, _ = extract_features(0, data)
    pred = eval_h112(net, us, th, data["bkt"], data["mat_stm"])
    diff = np.abs(pred - data["h36"])
    sd_x, ord_x, sl_x = score_predictions(pred, data)
    print(f"x1_check.envnet via binpack_loader: static_sd={sd_x:.2f} cp  order={ord_x:.2f}%  slope={sl_x:.4f}")
    print(f"  |pred - h36|: mean={diff.mean():.3f} cp  p99={np.percentile(diff, 99):.2f} cp  max={diff.max():.2f} cp")

    # Also verify against W5a_T_3M if we want? Let's just check threat_v1 and threat_v2 feature extraction speed!
    import time
    for fm, name in [(0, "PLAIN"), (2, "KB8"), (4, "PLAIN+T1"), (8, "PLAIN+T2"), (11, "KB16+T2"), (16, "PK_ONLY")]:
        t0 = time.perf_counter()
        u, t, dim, mf = extract_features(fm, data)
        dt = time.perf_counter() - t0
        nnz = (u != dim).sum(axis=1).mean()
        print(f"  feat_mode={fm:2d} ({name:8s}): dim={dim:5d} max_f={mf:3d} mean_active={nnz:5.1f}  extract={dt:.2f}s")


if __name__ == "__main__":
    main()
