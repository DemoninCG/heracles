#!/usr/bin/env python3
"""MacBinary II + Macintosh Resource Fork reader/rewriter for §19 CODE 2 compression."""
import struct
import zlib
from pathlib import Path

MAGIC_HDFL = b"HDFL"


def crc16_xmodem(data: bytes) -> int:
    crc = 0
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def parse_rsrc_fork(rf: bytes):
    """Parse a Macintosh Resource Fork into (header_attrs, list of (rtype, rid, name, attrs, data))."""
    data_off, map_off, data_len, map_len = struct.unpack(">IIII", rf[:16])
    rsrc_attrs = struct.unpack(">H", rf[map_off + 22 : map_off + 24])[0]
    tl_off = map_off + struct.unpack(">H", rf[map_off + 24 : map_off + 26])[0]
    nl_off = map_off + struct.unpack(">H", rf[map_off + 26 : map_off + 28])[0]
    ntypes = struct.unpack(">H", rf[tl_off : tl_off + 2])[0] + 1
    items = []
    for i in range(ntypes):
        p = tl_off + 2 + i * 8
        rtype = rf[p : p + 4]
        cnt = struct.unpack(">H", rf[p + 4 : p + 6])[0] + 1
        ref_off = tl_off + struct.unpack(">H", rf[p + 6 : p + 8])[0]
        for j in range(cnt):
            rp = ref_off + j * 12
            rid = struct.unpack(">h", rf[rp : rp + 2])[0]
            name_off = struct.unpack(">h", rf[rp + 2 : rp + 4])[0]
            attrs = rf[rp + 4]
            doff = struct.unpack(">I", b"\x00" + rf[rp + 5 : rp + 8])[0]
            sz = struct.unpack(">I", rf[data_off + doff : data_off + doff + 4])[0]
            payload = rf[data_off + doff + 4 : data_off + doff + 4 + sz]
            name = None
            if name_off != -1:
                nlen = rf[nl_off + name_off]
                name = rf[nl_off + name_off + 1 : nl_off + name_off + 1 + nlen]
            items.append((rtype, rid, name, attrs, payload))
    return rsrc_attrs, items


def build_rsrc_fork(rsrc_attrs: int, items) -> bytes:
    """Serialize (rtype, rid, name, attrs, data) into a valid Classic Mac Resource Fork."""
    data_off = 256
    data_buf = bytearray()
    name_buf = bytearray()
    by_type = {}
    type_order = []
    for rtype, rid, name, attrs, payload in items:
        if rtype not in by_type:
            by_type[rtype] = []
            type_order.append(rtype)
        doff = len(data_buf)
        data_buf += struct.pack(">I", len(payload)) + payload
        if name is not None:
            noff = len(name_buf)
            name_buf.append(len(name))
            name_buf += name
        else:
            noff = -1
        by_type[rtype].append((rid, noff, attrs, doff))

    # Build type list + reference list (offsets relative to start of type list)
    tl_len = 2 + 8 * len(type_order)
    tl_buf = bytearray(struct.pack(">H", len(type_order) - 1))
    ref_buf = bytearray()
    for rtype in type_order:
        entries = by_type[rtype]
        ref_rel = tl_len + len(ref_buf)
        tl_buf += rtype + struct.pack(">HH", len(entries) - 1, ref_rel)
        for rid, noff, attrs, doff in entries:
            ref_buf += struct.pack(">hh", rid, noff)
            ref_buf += bytes([attrs, (doff >> 16) & 0xFF, (doff >> 8) & 0xFF, doff & 0xFF])
            ref_buf += b"\x00\x00\x00\x00"

    type_list_off = 28
    name_list_off = type_list_off + len(tl_buf) + len(ref_buf)
    data_len = len(data_buf)
    map_off = data_off + data_len
    map_len = name_list_off + len(name_buf)

    hdr = struct.pack(">IIII", data_off, map_off, data_len, map_len)
    file_hdr = hdr + bytes(256 - 16)
    map_hdr = hdr + b"\x00\x00\x00\x00\x00\x00" + struct.pack(">HHH", rsrc_attrs, type_list_off, name_list_off)
    return file_hdr + bytes(data_buf) + map_hdr + bytes(tl_buf) + bytes(ref_buf) + bytes(name_buf)


def compress_code2_in_macbinary(src_path: Path, dst_path: Path, seg_ids=(2,)):
    """Raw-DEFLATE compress selected CODE segments inside a MacBinary II (.bin) file."""
    mb = bytearray(src_path.read_bytes())
    dlen = struct.unpack(">I", mb[83:87])[0]
    rlen = struct.unpack(">I", mb[87:91])[0]
    assert dlen == 0, f"expected 0 data fork, got {dlen}"
    rf = bytes(mb[128 : 128 + rlen])
    rsrc_attrs, items = parse_rsrc_fork(rf)

    new_items = []
    stats = {}
    for rtype, rid, name, attrs, payload in items:
        if rtype == b"CODE" and rid in seg_ids:
            co = zlib.compressobj(9, zlib.DEFLATED, -15)
            comp = co.compress(payload) + co.flush()
            # Round-trip verify with Python zlib right away!
            assert zlib.decompress(comp, -15) == payload
            wrapped = MAGIC_HDFL + struct.pack(">I", len(payload)) + comp
            stats[rid] = (len(payload), len(wrapped))
            new_items.append((rtype, rid, name, attrs, wrapped))
        else:
            new_items.append((rtype, rid, name, attrs, payload))

    new_rf = build_rsrc_fork(rsrc_attrs, new_items)
    # Verify our rebuilt resource fork parses identically!
    a2, it2 = parse_rsrc_fork(new_rf)
    assert a2 == rsrc_attrs and len(it2) == len(new_items)
    for x, y in zip(new_items, it2):
        assert x == y

    hdr = bytearray(mb[:128])
    hdr[87:91] = struct.pack(">I", len(new_rf))
    crc = crc16_xmodem(bytes(hdr[:124]))
    hdr[124:126] = struct.pack(">H", crc)
    pad = (-len(new_rf)) & 127
    dst_path.write_bytes(bytes(hdr) + new_rf + bytes(pad))
    return rlen, len(new_rf), stats
