"""Port sensitivity, not an optimized quantizer. Run probe.py first.

Round *each folded row*, then sum it (incremental semantics). Keep output LUT
and calibration floating to isolate input rounding. Use the sign/borrow and
half-up Q2D convention of bench_real_68k_kernels; arrange the LUT indices in
host order. Compare to the actual C++ F7 base predictions on the same boards.
"""
import numpy as np
from probe import BIG, load, rms


def kb(k):
    r, f = k // 8, k % 8
    return np.where(r == 0, np.where(f < 2, 0, np.where(f == 2, 1, 2)),
                    np.where(r == 1, np.where(f < 2, 3, 4), np.where(r < 4, np.where(f < 2, 5, 6), 7)))


def indices(x, half):
    stm = x["stm"].astype(int) ^ half
    k = np.where(stm, x["bk"], x["wk"])
    mirror = 56 * stm ^ (7 * ((k & 7) >= 4))
    pc = x["pc"].astype(int)
    row = 768 * kb(k ^ mirror)[:, None] + 64 * ((pc // 6 ^ stm[:, None])*6+pc % 6)
    return np.where(np.arange(32) < x["nf"][:, None], row+(x["sq"] ^ mirror[:, None]), 6144)


def unpack(a):
    # Sum_i (-a_i)*256**i in one 32-bit word, then decode both signed
    # digits of each word, correcting the borrow from the lower word.
    t = -a.astype(np.int64).reshape(-1, 24, 4)
    packed = (t[..., 0] + (t[..., 1] << 8) + (t[..., 2] << 16) + (t[..., 3] << 24)) & 0xffffffff
    lo = packed & 65535
    hi = ((packed >> 16) + (lo >= 32768)) & 65535
    w = np.stack([lo, hi], axis=-1)
    b0 = ((w + 128) & 255) - 128
    b1 = (((w >> 8) + 128) & 255) - 128 + (b0 < 0)
    return -np.stack([b0, b1], axis=-1).reshape(-1, 96), np.count_nonzero(packed & 0x80808080)


def test(x, o):
    with (BIG / "models/F7_fcal.plut").open("rb") as f:
        assert tuple(np.fromfile(f, "<i4", 8)[1:5]) == (2, 96, 6912, 8)
        w = np.fromfile(f, "<f4", 6912*96).reshape(9, 768, 96)
        bias = np.fromfile(f, "<f4", 96)
        lut = np.fromfile(f, "<f4", 8*96*64).reshape(8, 2, 48, 64)
        b, gain, offset = np.fromfile(f, "<f4").reshape(3, 8)
    w = np.vstack([(w[0]+w[1:]).reshape(6144, 96), np.zeros((1, 96), np.float32)])
    buckets = x["bkt"]
    pc = x["pc"]
    count = np.arange(32) < x["nf"][:, None]
    sign = np.where((pc // 6) == x["stm"][:, None], 1, -1) * count
    mat = np.sum(np.array([94,338,353,518,981,0])[pc % 6] * sign, axis=1)
    alt = np.sum(np.array([100,320,330,500,900,0])[pc % 6] * sign, axis=1)
    print("parent material fork: different fraction, RMS, max", np.mean(mat != alt), rms(mat-alt), abs(mat-alt).max())
    ref = o["f"]
    scales = [0, 20, 24, 32, 40, 48, 64]
    tables = {s: (np.rint(w*s).astype("i2"), np.rint(bias*s).astype("i2")) for s in scales if s}
    values = np.zeros((len(x), len(scales)))
    wrapped = np.zeros_like(values)
    changes = np.zeros_like(values, dtype=int)
    overflows = np.zeros_like(changes)
    active = np.zeros(len(scales))
    for i in range(0, len(x), 2048):
        ix = slice(i, i+2048)
        bk = buckets[ix, None]
        for half in range(2):
            ids = indices(x[ix], half)
            for k, scale in enumerate(scales):
                if scale == 0:
                    raw = w[ids].sum(1) + bias
                    ideal = (raw.clip(0, 1)*7 + .5).astype(int)
                    q = digits = ideal
                    active[k] += np.any(ideal.reshape(-1, 24, 4), axis=2).sum()
                else:
                    weights, base = tables[scale]
                    acc = weights[ids].sum(1, dtype=np.int32) + base
                    decoded, n = unpack(acc)
                    active[k] += n
                    overflows[ix, k] += (decoded != acc).sum(1)
                    q = (acc.clip(0, scale)*7 + scale//2) // scale
                    digits = (decoded.clip(0, scale)*7 + scale//2) // scale
                    changes[ix, k] += (ideal != digits).sum(1)
                for dest, a in ((values, q), (wrapped, digits)):
                    pair = (a[:, ::2]<<3) + a[:, 1::2]
                    dest[ix, k] += lut[bk, half, np.arange(48), pair].sum(1)
    def scores(v):
        return np.rint((v+b[buckets, None])*400*gain[buckets, None] + offset[buckets, None] + mat[:, None])
    values, wrapped = scores(values), scores(wrapped)
    print("scale  float-RMSE  packed-RMSE  p95abs  p99abs  |err|>=100%  changed-lane%  "
          "boards-borrow-error  quad-active%")
    for k, scale in enumerate(scales):
        abs_e = abs(wrapped[:, k] - ref)
        print(f"{scale:3d} {rms(values[:, k]-ref):10.2f} {rms(abs_e):10.2f}",
              *np.percentile(abs_e, [95, 99]), f"{100*np.mean(abs_e >= 100):9.3f} "
              f"{100*changes[:, k].mean()/192:9.3f} {np.count_nonzero(overflows[:, k]):7d} "
              f"{100*active[k]/(len(x)*48):9.3f}")
    assert rms(wrapped[:, 0]-ref) < 1


if __name__ == "__main__":
    x, o, _ = load()
    test(x, o)
