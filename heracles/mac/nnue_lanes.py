#!/usr/bin/env python3
r"""Generate the 68000 H112 schedule from a QA128 header and real activations.

  python3 nnue_lanes.py ../engine/nnue_data_v33.h ordinary.bin late.bin second.bin \
      -o ../engine/nnue_lanes.h
  python3 nnue_lanes.py ../engine/nnue_data_v33.h --verify ../engine/nnue_lanes.h

Requires NumPy; generation also needs SciPy >= 1.9 (milp). Pass one or
more acc_dump.c files (452 little-endian int16s per evaluation, scale
four), or .npy arrays of shape (...,112) in original neuron order. Use
unscaled integer activations for best results. Boolean samples give only
activity; their cost estimates omit saturation.

Samples affect speed only. Bounds use every input weight and all 16 heads.
--lut-t extends the proof to a relaxed build while still optimizing for
the exact loader. The output feeds both nnue_src in engine/nnue.c and
the NN_VIEW macros in mac/nnue_readout.inc. For NNUE_CURVES it also
contains the losslessly packed output head: regenerate after a weight
change, and use --verify to check it. No build step runs this tool.
"""
import argparse
import os
from pathlib import Path
import re
import tempfile
import warnings

os.environ["OPENBLAS_NUM_THREADS"] = os.environ["OMP_NUM_THREADS"] = "1"
import numpy as np

H = 112
DENSE = 88                      # seven MOVEM batches of six longs, then two
SPARSE = 12                     # two sign tests, each covering six longs


def array(text, name, size=None):
    ty = "uint8_t" if size is None else "int16_t"
    m = re.search(rf"\b{ty}\s+NNUE_{name}\s*\[(\d+)\]\s*=\s*\{{([^}}]*)\}}\s*;", text)
    if not m:
        raise ValueError(f"missing or malformed NNUE_{name}")
    fields = m[2].strip().removesuffix(",").split(",")
    if len(fields) != int(m[1]) or (size is not None and len(fields) != size):
        raise ValueError(f"wrong length of NNUE_{name}: {len(fields)}")
    values = np.array([int(x.strip(), 0) for x in fields], dtype=np.int64)
    lo, hi = (0, 255) if size is None else (-32768, 32767)
    if np.any((values < lo) | (values > hi)):
        raise ValueError(f"NNUE_{name} value outside {ty}")
    return values


def decode(stream, codebook):
    """Unpack the exact predictor and Rice stream used by engine/rice.h."""
    bits = "".join(f"{n:08b}" for n in stream)
    pos = 0
    w = np.zeros((12, 64, H), dtype=np.int64)
    for piece in range(12):
        start = 0 if piece % 6 else 8
        for j in range(H):
            if pos + 13 > len(bits):
                raise ValueError(f"lane {j}: truncated Rice header at piece {piece}")
            center = int(bits[pos:pos+8], 2)
            mode = int(bits[pos+8:pos+10], 2)
            k = int(bits[pos+10:pos+13], 2)
            pos += 13
            plane = [center] * 64
            for sq in range(start, 64 - start):
                a = plane[sq-8] if sq >= start + 8 else center
                b = plane[sq-1] if sq & 7 else center
                pred = (center, a, (a+b+2*center)//4, (a+b)//2)[mode]
                stop = bits.find("1", pos)
                if stop < 0 or stop + k >= len(bits):
                    raise ValueError(f"lane {j}: truncated Rice stream at piece {piece}")
                val = ((stop-pos) << k) | int(bits[stop+1:stop+1+k] or "0", 2)
                if val > 255:
                    raise ValueError(f"lane {j}: invalid Rice residual {val}")
                pos = stop + 1 + k
                plane[sq] = (pred + ((val >> 1) ^ -(val & 1))) & 255
                w[piece, sq, j] = codebook[plane[sq]]
    if len(bits)-pos > 7 or "1" in bits[pos:]:
        raise ValueError("unexpected data after the last Rice code")
    return w


class Network:
    def __init__(self, path, tolerance=0):
        text = re.sub(r"/\*.*?\*/|//[^\n]*", "", path.read_text(), flags=re.S)
        self.w0 = decode(array(text, "L0_COMP"), array(text, "CODEBOOK", 256))
        self.b0 = array(text, "B0", H)
        self.w1 = array(text, "W1", 16*H).reshape(16, H)
        self.b1 = array(text, "B1", 8)
        self.curves = bool(re.search(r"^\s*#\s*define\s+NNUE_CURVES\b", text, re.M))
        q = np.arange(128)[:, None, None]
        num = self.w1 * q**2
        if self.curves:
            self.u1 = array(text, "U1", 16*H).reshape(16, H)
            self.h1 = array(text, "H1", 16*H).reshape(16, H)
            num += self.u1 * (128*q) + self.h1 * np.maximum(q-64, 0)**2
        lut = np.sign(num) * ((np.abs(num) + 8192) >> 14)
        bad = np.argwhere((lut < -32768) | (lut > 32767))
        if len(bad):
            row, head, j = bad[0]
            raise ValueError(f"lane {j}: head {head} row {row} outside int16: {lut[row,head,j]}")

        # A curve can have interior extrema, change sign, or return to
        # zero. Omit only a contiguous prefix that is zero in all heads.
        peak = np.abs(lut).max(axis=1)
        self.first = np.where(peak[1], 1, np.where(peak[2], 2, 3))
        self.last = self.first.copy()
        if tolerance:
            self.last = 1 + np.logical_and.accumulate(peak[1:127] <= tolerance).sum(axis=0)

        # Allow any piece or empty at each square, and up to 32 occupied
        # squares, without assuming reachability or specific material.
        self.lo = self.b0 + np.sort(np.minimum(self.w0.min(0), 0), axis=0)[:32].sum(0)
        self.hi = self.b0 + np.sort(np.maximum(self.w0.max(0), 0), axis=0)[-32:].sum(0)
        a = np.minimum(self.lo-self.last, self.w0.min((0, 1)))
        b = np.maximum(self.hi, self.w0.max((0, 1)))
        # Keep room for the low-word borrow and high-word correction.
        # Backward tiles use -(q - first + 1); first is always >= 1,
        # so the same scale works in either direction.
        self.double = ((a < -4095) | (b > 4095)).astype(int)
        for j in np.flatnonzero((a < -8191) | (b > 8191)):
            raise ValueError(f"lane {j}: [{a[j]}, {b[j]}] cannot use scale four")

        # Include q=0 for skipped lanes. Summing independent extrema
        # bounds every prefix. All 224 contributions plus bias fit A3.L.
        self.cost = np.vstack((-lut.min(0), lut.max(0))).T


def curve_data(net):
    """One byte-aligned Rice block per view and coefficient, in source order.

    The first 112 bytes are the exact starting rows. The Mac decodes one
    view at a time. W1, U1 and H1 together need 10,752 bytes unpacked.
    """
    data = bytearray(map(int, net.first))
    for view in range(16):
        for weights in (net.w1, net.u1, net.h1):
            a = weights[view]
            values = (a << 1) ^ (a >> 15)
            k = min(range(16), key=lambda n: (values >> n).sum() + H*n)
            data.append(k)
            bits = "".join("0" * (v >> k) + format((1 << k) | (v & ((1 << k)-1)), "b")
                           for v in map(int, values))
            bits += "0" * (-len(bits) % 8)
            data.extend(int(bits[i:i+8], 2) for i in range(0, len(bits), 8))
    lines = ["#define NNUE_LANE_CURVES 1", "#ifdef NNUE_CURVE_DATA"]
    for i in range(0, len(data), 16):
        lines.append("    " + ", ".join(map(str, data[i:i+16])) + ",")
    return "\n".join([*lines, "#else", ""])


def activations(paths):
    chunks = []
    for path in paths:
        if path.suffix == ".npy":
            x = np.load(path, allow_pickle=False)
            if x.ndim < 1 or x.shape[-1] != H or x.dtype.kind not in "biu":
                raise ValueError(f"{path}: expected integer or boolean (...,{H}) array")
            x = x.reshape(-1, H)
            if x.dtype.kind == "b":
                x = x.astype(np.int16) * 3  # pass any exact first-row test
        else:
            if path.stat().st_size % (2*(4+4*H)):
                raise ValueError(f"{path}: incomplete acc_dump record")
            records = np.fromfile(path, "<i2").reshape(-1, 4+4*H)
            x = records[:, 4:4+2*H].reshape(-1, H)
            if np.any(x % 4):
                raise ValueError(f"{path}: expected scale-four acc_dump vectors")
            x = x // 4
        if not len(x) or x.min() < -8192 or x.max() > 8191:
            raise ValueError(f"{path}: empty or out-of-range activations")
        chunks.append(x.astype(np.int16))
    return np.concatenate(chunks)


def prices(net, x):
    """Branch and lookup cycles for every ordered pair in NN_LANE.

    Rows are candidate low lanes, columns high. The high index includes
    the borrow correction, so shifted row 127 takes its saturation branch.
    A3 instead of D7 costs four more cycles per contributing lane.
    """
    x = x - net.first.astype(np.int16)
    active = (x >= 0).astype(float)
    hits = active.sum(0)
    both = active.T @ active
    low = hits[:, None] - both
    high = hits - both
    neither = len(x) - low - high - both
    sat = (x > 127).astype(float)
    sat_both = sat.T @ active
    sat_low = sat.sum(0)[:, None] - sat_both
    cmp_first = 30*neither + 36*low + 14*sat_low
    sign_first = 22*neither + 48*low + 6*sat_low
    must_sign = net.double[:, None].astype(bool)
    sign = (sign_first <= cmp_first) | must_sign
    normal = np.where(sign, sign_first, cmp_first)
    cycles = normal + 50*high + 82*both
    cycles += 6*(x >= 127).sum(0) + 10*sat_both
    cycles += 4*(net.double*hits + net.double[:, None]*both)

    # The first pair of a dense tile can fall through on a lone low
    # lookup. Reverse that branch and the final branch with both active.
    # Compare-first also tests inactivity on a saturated low after both.
    delta = -2*low + 4*sat_low + 2*both - 4*sat_both
    fall_cmp = cmp_first + delta + 2*neither + 8*sat_both
    fall_sign = sign_first + delta
    test_sign = (fall_sign <= fall_cmp) | must_sign
    gain = normal - np.where(test_sign, fall_sign, fall_cmp)
    modes = np.where(gain > 0, 2 + test_sign.astype(int), sign.astype(int))
    return hits / len(x), cycles / len(x), sign.astype(int), gain / len(x), modes


def pair(lanes, cycles):
    """Minimum-cost perfect matching; choose cheaper orientation per edge."""
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import csc_matrix
    i, j = np.triu_indices(len(lanes), 1)
    left, right = lanes[i], lanes[j]
    flip = cycles[left, right] > cycles[right, left]
    a, b = np.where(flip, right, left), np.where(flip, left, right)
    incidence = csc_matrix((np.ones(2*len(i)), (np.r_[i, j], np.tile(np.arange(len(i)), 2))))
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="Unrecognized options.*threads")
        result = milp(cycles[a, b], integrality=1, bounds=Bounds(0, 1),
                      constraints=LinearConstraint(incidence, 1, 1),
                      options={"threads": 1, "mip_rel_gap": 0})
    if not result.success:
        raise ValueError(f"could not match lanes: {result.message}")
    return np.column_stack((a, b))[result.x > .5]


def subtotals(net, pairs, hits):
    """Pack profitable pairs into signed-word sums. The rest use A3.

    Try several numbers of folds, filling the least loaded group first.
    A fold costs ADDA.W + MOVEQ, so very large or rare pairs may be cheaper
    in the long sum. A zero-fold all-long schedule is always available.
    """
    load = net.cost[pairs].sum(1)
    saving = 4*hits[pairs].sum(1)
    best, groups = 0, []
    for k in range(1, int(saving.sum() / 12) + 1):
        if saving.sum() - 12*k <= best:
            break
        for pressure in (load.max(1), load @ load.sum(0)):
            bins = [[] for _ in range(k)]
            sums = np.zeros((k, 32), dtype=np.int64)
            gain = -12*k
            for i in np.argsort(-saving / np.maximum(pressure, 1), kind="stable"):
                after = (sums + load[i]).max(1)
                g = after.argmin()
                if after[g] <= 32767 and saving[i]:
                    sums[g] += load[i]
                    bins[g].append(i)
                    gain += saving[i]
            if gain > best:
                best, groups = gain, [g for g in bins if g]
    return groups


def schedule(net, x):
    hits, cycles, sign, gain, modes = prices(net, x)
    ids = np.argsort(hits, kind="stable")
    hot = pair(ids[-DENSE:], cycles)
    words = subtotals(net, hot, hits)
    longs = sorted(set(range(len(hot))).difference(*words))
    lines = ["""/* Generated by mac/nnue_lanes.py for the H112 Mac loader and readouts.
 * L/W(reg, low source, high source, double low, double high, branch flags).
 * Bit 0 tests sign first; bit 1 falls through on a lone low lookup.
 * Double scale-four indices at readout. W adds directly to the long sum.
 * FOLD bounds cover every prefix of the L subtotal in all 16 heads.
 * Each COLD group skips three tiles if all twelve lanes are inactive. */"""]
    def emit(kind, reg, a, b, mode):
        lines.append(f"{kind}({reg}, {a:3}, {b:3}, {net.double[a]}, {net.double[b]}, {mode})")
    def form(row):
        a, b, mode = row
        return net.double[b], mode, net.double[a]

    n = 0
    for group, indices in enumerate([longs, *words]):
        # Within each proven subtotal put the biggest savings at the
        # first slot of each tile. Its second slot hosts the other arms.
        order = sorted(indices, key=lambda j: -gain[tuple(hot[j])])
        even = (len(order) + 1 - n % 2) // 2
        # Reuse the same register for similar instruction sequences so
        # the eight unrolled readouts compress better on the floppy.
        rows = []
        for j, i in enumerate(order):
            a, b = hot[i]
            rows.append((a, b, modes[a, b] if j < even else sign[a, b]))
        slots = sorted(range(n, n+len(order)), key=lambda k: (k % 2, k % 6))
        by_slot = dict(zip(slots, sorted(rows[:even], key=form) + sorted(rows[even:], key=form)))
        for _ in indices:
            if n % 6 == 0:
                lines.append("HOT()")
            emit("L" if group else "W", n % 6, *by_slot[n])
            n += 1
        if group:
            neg, pos = net.cost[hot[indices]].sum((0, 1)).reshape(2, 16).max(1)
            lines.append(f"FOLD() /* [{-neg}, {pos}] */")
    for off in range(0, H-DENSE, SPARSE):
        lines.append(f"COLD({2*off})")
        for reg, (a, b) in enumerate(pair(ids[off:off+SPARSE], cycles)):
            emit("W", reg, a, b, sign[a, b])
        lines.append("END_COLD()")
    text = "\n".join(lines) + "\n"
    return curve_data(net) + text + "#endif\n" if net.curves else text


def verify(net, text):
    """Parse the actual macro invocations again, independently of the optimizer."""
    if net.curves:
        data = curve_data(net)
        if not text.startswith(data) or not text.endswith("#endif\n"):
            raise ValueError("missing or stale NNUE_CURVES data: regenerate nnue_lanes.h")
        text = text[len(data):-len("#endif\n")]
    seen, folds, ranges = set(), [], []
    subtotal = np.zeros(32, dtype=np.int64)
    n = left = 0
    cold = pending = False
    for line in re.sub(r"/\*.*?\*/", "", text, flags=re.S).splitlines():
        line = line.strip()
        if not line:
            continue
        if line == "FOLD()" and not cold:
            # The last fold leaves D7 live until the sparse tests reuse it.
            # A duplicate or late fold would add stale data to A3.
            if not pending:
                raise ValueError("fold without a pending word subtotal")
            folds.append((-int(subtotal[:16].max()), int(subtotal[16:].max())))
            subtotal.fill(0)
            pending = False
            continue
        if line == "END_COLD()" and cold and not left:
            cold = False
            continue
        if not left and not cold:
            cold = n >= DENSE
            if cold and pending:
                raise ValueError("missing fold before sparse lanes")
            expected = f"COLD({2*(n-DENSE)})" if cold else "HOT()"
            if line != expected or n >= H:
                raise ValueError(f"expected {expected}, got {line}")
            left = SPARSE // 2 if cold else min(6, (DENSE-n)//2)
            continue
        m = re.fullmatch(r"([LW])\(([\d, ]+)\)", line)
        if not m or not left or (cold and m[1] != "W"):
            raise ValueError(f"invalid lane directive: {line}")
        r, lo, hi, dl, dh, mode = map(int, m[2].split(","))
        expected_reg = SPARSE//2-left if cold else (n//2) % 6
        if r != expected_reg or mode > 3 or dl > (mode & 1):
            raise ValueError(f"invalid register or branch: {line}")
        if mode & 2 and (cold or n % 4):
            raise ValueError(f"fall-through requires the first pair of a dense tile: {line}")
        for j, d, upper in ((lo, dl, False), (hi, dh, True)):
            if j in seen or j >= H or d not in (0, 1):
                raise ValueError(f"lane {j}: duplicated or invalid lane")
            seen.add(j)
            scale = 4 if d else 8
            a = int(net.lo[j]-net.last[j])*scale
            b = int(net.hi[j]-net.first[j])*scale
            back = n < DENSE and n % 8 < 4
            if back:
                a, b = -b-scale, -a-scale
            if upper:
                correction = 3 - d - back
                a += correction
                b += correction
            if a < -32767 or b > 32767 or np.abs(net.w0[:, :, j]).max()*scale > 32767:
                raise ValueError(f"lane {j}: scale {scale} out of range [{a}, {b}]")
            ranges.append((a, b))
            if m[1] == "L":
                pending = True
                subtotal += net.cost[j]
                if subtotal.max() > 32767:
                    raise ValueError(f"lane {j}: signed word overflow before fold")
        n += 2
        left -= 1
    if len(seen) != H or left or cold or pending:
        raise ValueError("incomplete schedule or missing fold")
    return min(a for a, _ in ranges), max(b for _, b in ranges), folds


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("header", type=Path)
    p.add_argument("samples", type=Path, nargs="*")
    p.add_argument("--lut-t", type=int, default=0, help="also bound relaxed cutoffs through T (0..48)")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("-o", "--output", type=Path)
    group.add_argument("--verify", type=Path, help="check an existing schedule without samples or writes")
    args = p.parse_args()
    if not 0 <= args.lut_t <= 48 or bool(args.output) != bool(args.samples):
        p.error("generation needs samples, verification takes none, and T must be in 0..48")
    try:
        net = Network(args.header, args.lut_t)
        if args.output and args.output.resolve() in {z.resolve() for z in [args.header, *args.samples]}:
            raise ValueError("output must not replace an input")
        text = args.verify.read_text() if args.verify else schedule(net, activations(args.samples))
        lo, hi, folds = verify(net, text)
        if args.output:
            with tempfile.NamedTemporaryFile(mode="w", dir=args.output.parent, delete=False) as f:
                f.write(text)
            tmp = Path(f.name)
            try:
                tmp.chmod(0o644)
                tmp.replace(args.output)
            finally:
                tmp.unlink(missing_ok=True)
        print(f"H112: {H-net.double.sum()} safe at scale eight, "
              f"peak {max(-net.lo.min(), net.hi.max())}, shifted [{lo}, {hi}], folds {folds}")
    except (ImportError, OSError, ValueError, OverflowError) as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
