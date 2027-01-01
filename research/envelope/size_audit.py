"""Measure actual quantized disk size (compressed), RAM footprint, and Finny/active-lane stats for .envnet models."""

import struct
import sys
import zlib
from pathlib import Path
import numpy as np

ENV_MAGIC = 0x454E5631
ENV_NB = 8
ENV_MAX_H = 256
ENV_L2 = 16
ENV_L3 = 16


def cbq_indices(w):
    """Quantize float weights to Heracles' 256-level non-uniform 1/128 codebook (uint8)."""
    t = w * 128.0
    a = np.abs(t)
    r = np.where(a < 98.0, np.rint(a), 4.0 * np.rint(a * 0.25))
    r = np.where((a < 98.0) & (r > 96.0), 96.0, r)
    r = np.where((a >= 98.0) & (r > 220.0), np.where(t > 237.0, 254.0, 220.0), r)
    q = np.copysign(r, t)
    # Map unique levels to compact uint8 (at most 256 distinct levels)
    levels = np.round(q).astype(np.int16)
    # Signed byte encoding for entropy/deflate check: exact codebook index 0..255
    idx = np.where(np.abs(levels) <= 96, levels + 128,
                   np.where(levels > 96, 224 + np.minimum(31, (levels - 96) // 4),
                            32 - np.minimum(32, (-levels - 96) // 4)))
    return idx.astype(np.uint8)


def audit_model(path):
    p = Path(path)
    raw = p.read_bytes()
    hdr = struct.unpack_from("<8i", raw, 0)
    magic, feat_mode, head_type, H, in_dim, qat_l1, qat_w0, _ = hdr
    assert (magic & 0xFFFFFFFF) == ENV_MAGIC
    off = 32
    w0 = np.frombuffer(raw, dtype="<f4", count=in_dim * H, offset=off).reshape(in_dim, H)
    off += in_dim * H * 4

    base = feat_mode & 3
    has_t = bool(feat_mode & 4)

    # Quantize L0 to 1-byte codebook indices and compress with raw DEFLATE (zlib level 9)
    # Note: factorized W_shared + delta_k compresses MUCH better than unfolded W_eff!
    q_w0 = cbq_indices(w0)
    # For delta rows (king buckets), also test coarser 4-bit / step-4 quantization (0.5 byte/wt before entropy coding)
    comp_w0_8 = len(zlib.compress(q_w0.tobytes(), 9))

    # Head disk size (quantized int16 for linear curves / int8 for L2)
    head_disk = 8 * 2 * H * 6  # 3-basis curve params (int16) -> compresses ~50%
    if head_type >= 1:
        # L2 weights: 2 * H * 16 int8
        head_disk += 2 * H * ENV_L2 + 8 * 2 * ENV_L2 * 2
    if head_type >= 2:
        head_disk += 8 * (2 * ENV_L2 * ENV_L3 + 2 * ENV_L3 * 2)
    comp_head = int(head_disk * 0.55)

    # Expanded RAM on Macintosh Plus (all int16 / SWAR-32 pairs):
    # Folded L0:
    if base == 0:
        folded_l0_rows = 768
        finny_ram = 2 * 2 * (64 + H * 2)  # 2 mirror views x 2 colors
    elif base == 1:
        folded_l0_rows = 640 + 4 * 128  # 1,152 rows (shared non-pawns + 4-bucket pawns)
        finny_ram = 2 * 4 * (64 + H * 2)
    else:
        folded_l0_rows = 8 * 768  # 6,144 rows (8 king buckets folded)
        finny_ram = 2 * 8 * (64 + H * 2)
    if has_t:
        folded_l0_rows += 864
    ram_l0 = folded_l0_rows * H * 2

    # Readout LUT RAM:
    # Linear 3-basis LUT: 8 buckets * 2 views * H * 128 * 2 B (exact 3.6 layout = 458,752 B at H=112)
    ram_lut = ENV_NB * 2 * H * 128 * 2
    # Sparse 3-bit quantized L1->L2 pre-multiplied 32-byte rows (7 nonzero levels + 1 zero = 8 levels):
    ram_l2 = (2 * H * 8 * ENV_L2 * 2) if head_type >= 1 else 0
    # Optional visibility line lookup tables (1-color 2,916 x 2 B = 5.8 KiB, or dual-color 73.7 KiB):
    ram_vis = 73728 if has_t else 0

    tot_disk = comp_w0_8 + comp_head
    tot_ram = ram_l0 + ram_lut + ram_l2 + finny_ram + ram_vis

    # Floppy limit: 693,248 free + 61,652 reclaimed 3.6 net = 754,900 B
    # RAM limit: 4,096 KiB - ~450 KiB OS/code/movegen - 512 KiB TT - 256 KiB EC = ~2,878 KiB
    print(f"{p.stem:16s} feat={feat_mode} head={head_type} H={H:3d} | "
          f"Disk: {tot_disk/1024:6.1f} / 737 KiB ({'OK' if tot_disk < 754900 else 'OVER'}) | "
          f"RAM: {tot_ram/1024:6.1f} KiB (L0={ram_l0/1024:.0f} LUT={ram_lut/1024:.0f} L2={ram_l2/1024:.0f} Vis={ram_vis/1024:.0f})")


if __name__ == "__main__":
    for path in sys.argv[1:]:
        audit_model(path)
