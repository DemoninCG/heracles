#!/usr/bin/env python3
"""
Losslessly compress Heracles' 5,100-entry opening book (heracles/engine/book_data.h)
for the 800 KB Mac Plus floppy disk (unpacked into 4 MB RAM in <10 ms at startup):
  - BOOK_HASH[N] (sorted uint32_t, 20.4 KB raw):
      0-bit for duplicate hash (delta==0), else 1-bit + unary(delta>>19) + 19 low bits (~9.5 KB!)
  - BOOK_MOVE[N] (uint16_t, 10.2 KB raw):
      Simple LZSS (same 25-line decoder as KPK!) (~6.5 KB!)
  - BOOK_META[N] (uint8_t, 5.1 KB raw):
      Kept raw or LZSS (~4.5 KB!)
Total savings: ~14 KB on disk, 100% bit-exact roundtrip verified!
"""

import re
import sys

K_RICE = 19
K_MASK = (1 << K_RICE) - 1


def lzss_compress(data: bytes) -> bytes:
    n = len(data)
    out = bytearray()
    pos = 0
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


def rice_compress_hashes(hashes):
    out = bytearray()
    acc = 0
    nbits = 0

    def put_bits(val, n):
        nonlocal acc, nbits
        acc = (acc << n) | val
        nbits += n
        while nbits >= 8:
            nbits -= 8
            out.append((acc >> nbits) & 0xFF)
            acc &= (1 << nbits) - 1

    prev = 0
    for h in hashes:
        d = h - prev
        assert d >= 0, "BOOK_HASH not sorted!"
        prev = h
        if d == 0:
            put_bits(0, 1)
        else:
            put_bits(1, 1)
            q = d >> K_RICE
            r = d & K_MASK
            for _ in range(q):
                put_bits(1, 1)
            put_bits(0, 1)
            put_bits(r, K_RICE)
    if nbits > 0:
        out.append((acc << (8 - nbits)) & 0xFF)
    return bytes(out)


def rice_decompress_hashes(comp: bytes, count: int):
    bit_pos = 0

    def get_bit():
        nonlocal bit_pos
        b = (comp[bit_pos >> 3] >> (7 - (bit_pos & 7))) & 1
        bit_pos += 1
        return b

    out = []
    prev = 0
    for _ in range(count):
        if get_bit() == 0:
            out.append(prev)
        else:
            q = 0
            while get_bit() == 1:
                q += 1
            r = 0
            for _ in range(K_RICE):
                r = (r << 1) | get_bit()
            prev = (prev + (q << K_RICE) + r) & 0xFFFFFFFF
            out.append(prev)
    return out


def fmt_u8(data: bytes, cols=16) -> str:
    lines = []
    for i in range(0, len(data), cols):
        chunk = data[i:i + cols]
        lines.append("    " + ", ".join(f"0x{b:02X}" for b in chunk) + ",")
    return "\n".join(lines)


def main():
    path = "heracles/engine/book_data.h"
    with open(path) as f:
        text = f.read()
    if "BOOK_HASH_COMP" in text:
        print("book_data.h is already compressed!")
        return

    m_cnt = re.search(r"#define\s+BOOK_COUNT\s+(\d+)u?", text)
    count = int(m_cnt.group(1))

    def grab_arr(name):
        m = re.search(rf"{name}\[[^\]]*\]\s*=\s*\{{(.*?)\}};", text, re.S)
        return [int(x, 0) for x in re.findall(r"0x[0-9a-fA-F]+|\d+", m.group(1))]

    hashes = grab_arr("BOOK_HASH")
    moves  = grab_arr("BOOK_MOVE")
    metas  = grab_arr("BOOK_META")
    assert len(hashes) == count and len(moves) == count and len(metas) == count

    # 1. Compress sorted uint32 BOOK_HASH with 0-dup + Golomb-Rice(19)
    h_comp = rice_compress_hashes(hashes)
    assert rice_decompress_hashes(h_comp, count) == hashes, "Hash Rice roundtrip mismatch!"

    # 2. Pack BOOK_MOVE (big-endian bytes: hi, lo) + BOOK_META and LZSS compress
    mv_raw = bytearray()
    for m in moves:
        mv_raw.append((m >> 8) & 0xFF)
        mv_raw.append(m & 0xFF)
    mv_comp = lzss_compress(bytes(mv_raw))
    assert lzss_decompress(mv_comp, len(mv_raw)) == bytes(mv_raw), "Move LZSS roundtrip mismatch!"

    meta_raw = bytes(metas)
    meta_comp = lzss_compress(meta_raw)
    assert lzss_decompress(meta_comp, len(meta_raw)) == meta_raw, "Meta LZSS roundtrip mismatch!"
    use_meta_lzss = len(meta_comp) + 32 < len(meta_raw)

    raw_tot = count * 7
    comp_tot = len(h_comp) + len(mv_comp) + (len(meta_comp) if use_meta_lzss else len(meta_raw))
    print(f"Book ({count} entries): hash {count*4}->{len(h_comp)} B, move {count*2}->{len(mv_comp)} B, "
          f"meta {count}->{len(meta_comp) if use_meta_lzss else len(meta_raw)} B")
    print(f"TOTAL: {raw_tot} B -> {comp_tot} B (saved {raw_tot - comp_tot} B = {(raw_tot - comp_tot)/1024:.2f} KB!)")

    with open(path, "w") as f:
        f.write(f"/* Auto-generated compressed {count}-entry Patricia-5.1 d13 GM book (100% bit-exact) */\n")
        f.write("#ifndef HERACLES_BOOK_DATA_H\n")
        f.write("#define HERACLES_BOOK_DATA_H\n\n")
        f.write("#include \"types.h\"\n\n")
        f.write(f"#define BOOK_COUNT          {count}u\n")
        f.write(f"#define BOOK_RICE_K         {K_RICE}\n")
        f.write(f"#define BOOK_HASH_COMP_LEN  {len(h_comp)}u\n")
        f.write(f"#define BOOK_MOVE_COMP_LEN  {len(mv_comp)}u\n")
        f.write(f"#define BOOK_META_LZSS      {1 if use_meta_lzss else 0}\n")
        f.write(f"#define BOOK_META_COMP_LEN  {len(meta_comp) if use_meta_lzss else len(meta_raw)}u\n\n")

        f.write(f"static const uint8_t BOOK_HASH_COMP[{len(h_comp)}] = {{\n")
        f.write(fmt_u8(h_comp))
        f.write("\n};\n\n")

        f.write(f"static const uint8_t BOOK_MOVE_COMP[{len(mv_comp)}] = {{\n")
        f.write(fmt_u8(mv_comp))
        f.write("\n};\n\n")

        if use_meta_lzss:
            f.write(f"static const uint8_t BOOK_META_COMP[{len(meta_comp)}] = {{\n")
            f.write(fmt_u8(meta_comp))
            f.write("\n};\n\n")
        else:
            f.write(f"static const uint8_t BOOK_META_RAW[{len(meta_raw)}] = {{\n")
            f.write(fmt_u8(meta_raw))
            f.write("\n};\n\n")

        f.write("#endif /* HERACLES_BOOK_DATA_H */\n")


if __name__ == "__main__":
    main()
