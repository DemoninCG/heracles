#!/usr/bin/env python3
"""
Export compressed 68K-NNUE weights (nnue_data.h) and LZSS-compressed KPK bitbase (kpk_data.h)
for Heracles 3.0 on the 1987 Macintosh Plus (800 KB floppy / 4 MB RAM).

Compression schemes chosen specifically for minimal MC68000 decoder code (< 60 lines C)
and sub-0.3s startup decompression into 4 MB RAM:
  1. KPK bitbase (24,576 B raw) -> Simple 12-bit-offset / 4-bit-length LZSS (~7 KB)
  2. NNUE L0 weights (736 * H int8_t) -> Canonical Huffman (max code len 15, ~19 KB for H=32)
  3. NNUE L1 weights & biases -> raw int16_t (~1.1 KB for H=32)
"""

import argparse
import heapq
import os
import re
import struct
import sys

QA = 64
EVAL_SCALE = 400.0
N_BUCKETS = 8


# ---- 1. Simple LZSS for KPK bitbase ----
# Format: control byte (8 flags, LSB first).
#   flag == 0: 1 literal byte
#   flag == 1: 2 bytes (b0, b1):
#       dist = ((b1 & 0xF0) << 4) | b0  (1..4095, encoded as dist-1 -> 0..4094? No, dist 1..4095)
#       len  = (b1 & 0x0F) + 3          (3..18)
def lzss_compress(data: bytes) -> bytes:
    n = len(data)
    out = bytearray()
    pos = 0
    # Hash chains by 3-byte prefix for fast optimal-ish matching
    heads = {}
    while pos < n:
        flag_pos = len(out)
        out.append(0)
        flags = 0
        for bit in range(8):
            if pos >= n:
                break
            best_len = 0
            best_dist = 0
            if pos + 3 <= n:
                key = data[pos:pos + 3]
                cands = heads.get(key)
                if cands:
                    max_l = min(18, n - pos)
                    for prev in reversed(cands[-64:]):
                        dist = pos - prev
                        if dist > 4095:
                            break
                        l = 3
                        while l < max_l and data[prev + l] == data[pos + l]:
                            l += 1
                        if l > best_len:
                            best_len = l
                            best_dist = dist
                            if l == max_l:
                                break
            if best_len >= 3:
                flags |= (1 << bit)
                out.append(best_dist & 0xFF)
                out.append(((best_dist >> 4) & 0xF0) | ((best_len - 3) & 0x0F))
                for k in range(best_len):
                    p = pos + k
                    if p + 3 <= n:
                        heads.setdefault(data[p:p + 3], []).append(p)
                pos += best_len
            else:
                out.append(data[pos])
                if pos + 3 <= n:
                    heads.setdefault(data[pos:pos + 3], []).append(pos)
                pos += 1
        out[flag_pos] = flags
    return bytes(out)


def lzss_decompress(comp: bytes, raw_len: int) -> bytes:
    out = bytearray()
    i = 0
    cn = len(comp)
    while len(out) < raw_len and i < cn:
        flags = comp[i]
        i += 1
        for bit in range(8):
            if len(out) >= raw_len or i >= cn:
                break
            if flags & (1 << bit):
                b0 = comp[i]
                b1 = comp[i + 1]
                i += 2
                dist = ((b1 & 0xF0) << 4) | b0
                length = (b1 & 0x0F) + 3
                start = len(out) - dist
                for k in range(length):
                    out.append(out[start + k])
            else:
                out.append(comp[i])
                i += 1
    return bytes(out)


# ---- 2. Length-limited Canonical Huffman (max 15 bits) for NNUE int8_t weights ----
def build_huffman_lengths(freqs, max_bits=15):
    """Build canonical Huffman bit-lengths <= max_bits for symbols 0..255."""
    syms = [(f, s) for s, f in enumerate(freqs) if f > 0]
    if len(syms) == 0:
        return [0] * 256
    if len(syms) == 1:
        lens = [0] * 256
        lens[syms[0][1]] = 1
        return lens

    # Build standard Huffman tree first
    heap = [(f, [s]) for f, s in syms]
    heapq.heapify(heap)
    lens = [0] * 256
    while len(heap) > 1:
        f1, s1 = heapq.heappop(heap)
        f2, s2 = heapq.heappop(heap)
        for s in s1:
            lens[s] += 1
        for s in s2:
            lens[s] += 1
        heapq.heappush(heap, (f1 + f2, s1 + s2))

    # Kraft-inequality length limiting if any length > max_bits
    if max(lens) > max_bits:
        # Clamp lengths to max_bits and fix Kraft sum = 2^max_bits
        active = [s for s in range(256) if lens[s] > 0]
        for s in active:
            if lens[s] > max_bits:
                lens[s] = max_bits
        target = 1 << max_bits
        kraft = sum(1 << (max_bits - lens[s]) for s in active)
        # While oversubscribed (kraft > target), lengthen the lowest-frequency symbol with len < max_bits
        active_by_freq = sorted(active, key=lambda s: (freqs[s], -lens[s]))
        while kraft > target:
            for s in active_by_freq:
                if lens[s] < max_bits:
                    kraft -= 1 << (max_bits - lens[s] - 1)
                    lens[s] += 1
                    break
        # While undersubscribed (kraft < target), shorten highest-frequency symbol that fits
        active_by_freq_desc = sorted(active, key=lambda s: (-freqs[s], lens[s]))
        while kraft < target:
            changed = False
            for s in active_by_freq_desc:
                if lens[s] > 1:
                    add = 1 << (max_bits - lens[s])
                    if kraft + add <= target:
                        kraft += add
                        lens[s] -= 1
                        changed = True
                        break
            if not changed:
                break
        assert kraft == target, f"Kraft mismatch: {kraft} != {target}"

    return lens


def canonical_codes(lens):
    """Return (codes[256], bl_count[16], sym_order) for canonical Huffman."""
    bl_count = [0] * 16
    for l in lens:
        if l > 0:
            bl_count[l] += 1
    next_code = [0] * 16
    code = 0
    for bits in range(1, 16):
        code = (code + bl_count[bits - 1]) << 1
        next_code[bits] = code

    codes = [0] * 256
    sym_order = []
    for bits in range(1, 16):
        for s in range(256):
            if lens[s] == bits:
                codes[s] = next_code[bits]
                next_code[bits] += 1
                sym_order.append(s)
    return codes, bl_count, sym_order


def huff_compress(raw: bytes):
    freqs = [0] * 256
    for b in raw:
        freqs[b] += 1
    lens = build_huffman_lengths(freqs, max_bits=15)
    codes, bl_count, sym_order = canonical_codes(lens)

    # Emit bitstream (MSB first in each byte)
    out = bytearray()
    acc = 0
    nbits = 0
    for b in raw:
        l = lens[b]
        c = codes[b]
        acc = (acc << l) | c
        nbits += l
        while nbits >= 8:
            nbits -= 8
            out.append((acc >> nbits) & 0xFF)
            acc &= (1 << nbits) - 1
    if nbits > 0:
        out.append((acc << (8 - nbits)) & 0xFF)
    return bytes(out), bl_count, sym_order


def huff_decompress(comp: bytes, bl_count, sym_order, raw_len: int) -> bytes:
    # Exact replica of the C decoder algorithm!
    first_code = [0] * 16
    first_sym = [0] * 16
    code = 0
    idx = 0
    for bits in range(1, 16):
        code = (code + bl_count[bits - 1]) << 1
        first_code[bits] = code
        first_sym[bits] = idx
        idx += bl_count[bits]

    out = bytearray()
    bit_pos = 0
    total_bits = len(comp) * 8
    while len(out) < raw_len:
        c = 0
        for bits in range(1, 16):
            byte_i = bit_pos >> 3
            bit = (comp[byte_i] >> (7 - (bit_pos & 7))) & 1 if bit_pos < total_bits else 0
            bit_pos += 1
            c = (c << 1) | bit
            cnt = bl_count[bits]
            if cnt > 0 and c >= first_code[bits] and (c - first_code[bits]) < cnt:
                out.append(sym_order[first_sym[bits] + (c - first_code[bits])])
                break
        else:
            raise RuntimeError("Huffman decode failed")
    return bytes(out)


def fmt_u8_array(data: bytes, cols=16) -> str:
    lines = []
    for i in range(0, len(data), cols):
        chunk = data[i:i + cols]
        lines.append("    " + ", ".join(f"0x{b:02X}" for b in chunk) + ",")
    return "\n".join(lines)


def fmt_i16_array(vals, cols=12) -> str:
    lines = []
    for i in range(0, len(vals), cols):
        chunk = vals[i:i + cols]
        lines.append("    " + ", ".join(f"{v:6d}" for v in chunk) + ",")
    return "\n".join(lines)


def export_kpk(kpk_h_path: str, out_path: str):
    with open(kpk_h_path) as f:
        text = f.read()
    # Extract existing uncompressed bytes (or fail if already compressed)
    if "KPK_COMP_DATA" in text:
        print(f"Skipping KPK export: {kpk_h_path} is already compressed.")
        return
    nums = [int(x, 0) for x in re.findall(r"0x[0-9a-fA-F]+", text)]
    raw = bytes(nums)
    assert len(raw) == 24576, f"Expected 24576 KPK bytes, got {len(raw)}"

    comp = lzss_compress(raw)
    check = lzss_decompress(comp, len(raw))
    assert check == raw, "KPK LZSS roundtrip mismatch!"
    print(f"KPK LZSS: {len(raw)} B -> {len(comp)} B (saved {len(raw) - len(comp)} B)")

    with open(out_path, "w") as f:
        f.write("/* Auto-generated LZSS-compressed 24 KB KPK Win/Draw Bitbase (exact 1:1 roundtrip) */\n")
        f.write("#ifndef HERACLES_KPK_DATA_H\n")
        f.write("#define HERACLES_KPK_DATA_H\n\n")
        f.write("#include <stdint.h>\n\n")
        f.write("#define KPK_RAW_SIZE  24576u\n")
        f.write(f"#define KPK_COMP_SIZE {len(comp)}u\n\n")
        f.write(f"static const uint8_t KPK_COMP_DATA[{len(comp)}] = {{\n")
        f.write(fmt_u8_array(comp))
        f.write("\n};\n\n")
        f.write("#endif /* HERACLES_KPK_DATA_H */\n")


def make_qa128_codebook():
    """256-entry non-uniform codebook in QA=128 units:
    1:1 in [-96..+96] (193 entries) + step-4 in [-220..-100] and [+100..+220] (62 entries) + 254 -> 256 entries."""
    vals = list(range(-220, -99, 4)) + list(range(-96, 97, 1)) + list(range(100, 221, 4))
    vals.append(254)
    assert len(vals) == 256
    return vals


def quant_qa128_idx(v_float, cb):
    target = v_float * 128.0
    lo, hi = 0, len(cb) - 1
    while lo < hi:
        mid = (lo + hi) >> 1
        if cb[mid] < target:
            lo = mid + 1
        else:
            hi = mid
    best_i = lo
    best_d = abs(target - cb[lo])
    if lo > 0 and abs(target - cb[lo - 1]) < best_d:
        best_i = lo - 1
    return best_i


def export_nnue(model_bin: str, out_path: str, scale: float = 1.57, qa128: bool = False):
    with open(model_bin, "rb") as f:
        magic = struct.unpack("<i", f.read(4))[0]
        bipolar = 0
        use_passers = 0
        if magic == 0x484E4E33:
            n_kb, H, use_psqt, mirror = struct.unpack("<4i", f.read(16))
            kb_mode, n_buckets = 0, N_BUCKETS
        elif magic in (0x484E4E34, 0x484E4E35):
            n_kb, H, use_psqt, mirror, kb_mode, n_buckets = struct.unpack("<6i", f.read(24))
            bipolar = 1 if magic == 0x484E4E35 else 0
        elif magic == 0x484E4E37:
            n_kb, H, use_psqt, mirror, kb_mode, n_buckets, use_passers = struct.unpack("<7i", f.read(28))
        else:
            raise AssertionError(f"Bad magic: {hex(magic)}")
        qexperts = 1 if (n_kb == 2 and kb_mode == 3) else 0
        assert (n_kb == 1 or qexperts == 1) and use_psqt == 0 and mirror == 1, "Expected K=1 or qexperts, psqt=0, mirror=1"
        base_feat = 864 if use_passers else 768
        n_feat = n_kb * base_feat
        w1_stride = (4 * H) if bipolar else (2 * H)
        w0 = struct.unpack(f"<{n_feat * H}f", f.read(4 * n_feat * H))
        b0 = struct.unpack(f"<{H}f", f.read(4 * H))
        w1 = struct.unpack(f"<{n_buckets * w1_stride}f", f.read(4 * n_buckets * w1_stride))
        b1 = struct.unpack(f"<{n_buckets}f", f.read(4 * n_buckets))

    # Compact L0: per expert kb, skip impossible pawn ranks (736 piece-sq) + optional 96 passed-pawn features.
    # For qexperts (kb=1), store lossless mod-256 delta (q1 - q0) & 0xFF for tight Huffman compression!
    cb = make_qa128_codebook() if qa128 else None
    qa_val = 128 if qa128 else QA
    kb_raw = []
    for kb in range(n_kb):
        arr = bytearray()
        feat_count = 0
        for pc in range(12):
            pt = pc % 6
            for sq in range(64):
                if pt == 0 and (sq < 8 or sq >= 56):
                    continue
                feat_count += 1
                base = (kb * base_feat + pc * 64 + sq) * H
                for j in range(H):
                    if qa128:
                        arr.append(quant_qa128_idx(w0[base + j], cb))
                    else:
                        q = int(round(w0[base + j] * QA))
                        q = max(-127, min(127, q))
                        arr.append(q & 0xFF)
        if use_passers:
            for pf in range(96):
                feat_count += 1
                base = (kb * base_feat + 768 + pf) * H
                for j in range(H):
                    if qa128:
                        arr.append(quant_qa128_idx(w0[base + j], cb))
                    else:
                        q = int(round(w0[base + j] * QA))
                        q = max(-127, min(127, q))
                        arr.append(q & 0xFF)
        assert feat_count == (832 if use_passers else 736)
        kb_raw.append(bytes(arr))

    if qexperts and not qa128:
        delta = bytes(((b1_v - b0_v) & 0xFF) for b0_v, b1_v in zip(kb_raw[0], kb_raw[1]))
        raw_l0 = kb_raw[0] + delta
    else:
        raw_l0 = b"".join(kb_raw)
    comp_l0, bl_count, sym_order = huff_compress(raw_l0)
    check = huff_decompress(comp_l0, bl_count, sym_order, len(raw_l0))
    assert check == raw_l0, "NNUE Huffman roundtrip mismatch!"

    eff_scale = EVAL_SCALE * scale
    qb0 = [max(-30000, min(30000, int(round(v * qa_val)))) for v in b0]
    qw1 = [max(-30000, min(30000, int(round(v * eff_scale * 16.0)))) for v in w1]
    qb1 = [max(-30000, min(30000, int(round(v * eff_scale * 16.0)))) for v in b1]

    # Verify max |qw1| doesn't overflow int32 when multiplied by 63*63 or 127*127
    max_w1 = max(abs(x) for x in qw1)
    assert max_w1 * ((127 * 127) if qa128 else 3969) < 2**31 - 16384

    cb_bytes = 512 if qa128 else 0
    tot_disk = len(comp_l0) + 16 + len(sym_order) + cb_bytes + len(qb0) * 2 + len(qw1) * 2 + len(qb1) * 2
    print(f"NNUE H={H} B={n_buckets} bip={bipolar} pass={use_passers} qexp={qexperts} qa128={int(qa128)}: L0 raw={len(raw_l0)} B -> Huff={len(comp_l0)} B + tbl={16+len(sym_order)+cb_bytes} B + L1/b={len(qb0)*2+len(qw1)*2+len(qb1)*2} B | TOTAL={tot_disk} B ({tot_disk/1024:.2f} KB)")

    cfg_path = os.path.join(os.path.dirname(out_path), "nnue_config.h")
    with open(cfg_path, "w") as f:
        f.write("/* Auto-generated 68K-NNUE architecture dimensions (shared by C and m68k_hot.S) */\n")
        f.write("#ifndef HERACLES_NNUE_CONFIG_H\n")
        f.write("#define HERACLES_NNUE_CONFIG_H\n\n")
        f.write(f"#define NNUE_H         {H}\n")
        f.write(f"#define NNUE_H2        {H // 2}\n")
        f.write(f"#define NNUE_N_BUCKETS {n_buckets}\n")
        f.write(f"#define NNUE_BIPOLAR   {bipolar}\n")
        f.write(f"#define NNUE_PASSERS   {use_passers}\n")
        f.write(f"#define NNUE_QEXPERTS  {qexperts}\n")
        f.write(f"#define NNUE_QA128     {1 if qa128 else 0}\n\n")
        f.write("#endif\n")

    with open(out_path, "w") as f:
        f.write(f"/* Auto-generated 68K-NNUE compressed weights (K=1, H={H}, B={n_buckets}, bip={bipolar}) */\n")
        f.write("#ifndef HERACLES_NNUE_DATA_H\n")
        f.write("#define HERACLES_NNUE_DATA_H\n\n")
        f.write("#include <stdint.h>\n")
        f.write("#include \"nnue_config.h\"\n\n")
        f.write(f"#define NNUE_L0_RAW_LEN  {len(raw_l0)}u\n")
        f.write(f"#define NNUE_L0_COMP_LEN {len(comp_l0)}u\n")
        f.write(f"#define NNUE_HUFF_NSYMS  {len(sym_order)}u\n\n")

        f.write("static const uint8_t NNUE_HUFF_BLCNT[16] = {\n    " +
                ", ".join(str(x) for x in bl_count) + "\n};\n\n")
        f.write(f"static const uint8_t NNUE_HUFF_SYMS[{len(sym_order)}] = {{\n")
        f.write(fmt_u8_array(bytes(sym_order)))
        f.write("\n};\n\n")
        f.write(f"static const uint8_t NNUE_L0_COMP[{len(comp_l0)}] = {{\n")
        f.write(fmt_u8_array(comp_l0))
        f.write("\n};\n\n")

        if qa128:
            f.write("static const int16_t NNUE_CODEBOOK[256] = {\n")
            f.write(fmt_i16_array(cb))
            f.write("\n};\n\n")

        f.write(f"static const int16_t NNUE_B0[{H}] = {{\n")
        f.write(fmt_i16_array(qb0))
        f.write("\n};\n\n")

        f.write(f"static const int16_t NNUE_W1[{n_buckets * w1_stride}] = {{\n")
        f.write(fmt_i16_array(qw1))
        f.write("\n};\n\n")

        f.write(f"static const int16_t NNUE_B1[{n_buckets}] = {{\n    " +
                ", ".join(str(x) for x in qb1) + "\n};\n\n")

        f.write("#endif /* HERACLES_NNUE_DATA_H */\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="Path to nnue_*.bin")
    ap.add_argument("--nnue-out", default="heracles/engine/nnue_data.h")
    ap.add_argument("--kpk-in", default="heracles/engine/kpk_data.h")
    ap.add_argument("--kpk-out", default="heracles/engine/kpk_data.h")
    ap.add_argument("--skip-kpk", action="store_true")
    ap.add_argument("--scale", type=float, default=1.57)
    ap.add_argument("--qa128", action="store_true")
    args = ap.parse_args()

    if not args.skip_kpk:
        export_kpk(args.kpk_in, args.kpk_out)
    export_nnue(args.model, args.nnue_out, scale=args.scale, qa128=args.qa128)


if __name__ == "__main__":
    main()
