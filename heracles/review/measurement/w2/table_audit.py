"""Reconstruct the Plus tables from archived W2 headers with only Python's stdlib."""
import hashlib
import re
import struct


def weights(payload, levels, width):
    """Decode Rice words as strings, independent of the C reader's mask and shifts."""
    bits = "".join(f"{v:08b}" for v in payload)
    rows = [[0]*width for _ in range(768)]
    pos = 0
    for piece in range(12):
        start = 8 if piece % 6 == 0 else 0
        for lane in range(width):
            center = int(bits[pos:pos+8], 2)
            mode = int(bits[pos+8:pos+10], 2)
            k = int(bits[pos+10:pos+13], 2)
            pos += 13
            plane = []
            for square in range(start, 64-start):
                top = plane[-8] if len(plane) >= 8 else center
                left = plane[-1] if square % 8 else center
                predictors = (center, top, (top+left+2*center)//4, (top+left)//2)
                stop = bits.index("1", pos)
                end = stop+1+k
                code = (stop-pos)*2**k + int("0"+bits[stop+1:end], 2)
                assert code < 256 and end <= len(bits)
                pos = end
                delta = code//2 if code % 2 == 0 else -(code+1)//2
                plane.append((predictors[mode]+delta) % 256)
                rows[64*piece+square][lane] = levels[plane[-1]]
    assert len(bits)-pos < 8 and "1" not in bits[pos:]
    return rows


def pawn_bound(rows, biases, head, output_bias):
    """Bound phase zero using one pair of kings and at most eight pawns per side.

    Use an integer affine upper envelope for each positive LUT. Sum
    envelopes before maximizing over pieces: all lanes see the same board.
    """
    scale = 65536
    width = len(biases)
    assert len(rows) == 768 and len(head) == 2*width

    def maximum(v):
        kings = max(v[320:384])+max(v[704:768])
        return kings+sum(sum(max(0, x) for x in sorted(v[i:i+64])[-8:]) for i in (0, 384))

    lower = [min(0, b-maximum([-x for x in col])) for b, col in zip(biases, zip(*rows), strict=True)]

    def view(values):
        slopes, intercept = [], 0
        for w, lo in zip(values, lower, strict=True):
            lut = [(max(0, w)*q*q+8192)//16384 for q in range(128)]
            slope = scale*lut[-1]//(127-lo)
            # Below zero, test the lowest possible input. Above 127 the
            # LUT is constant and the line is nondecreasing.
            intercept += max(-lo*slope, max(y*scale-q*slope for q, y in enumerate(lut)))
            slopes.append(slope)

        def dot(row):
            return sum(s*x for s, x in zip(slopes, row, strict=True))

        return intercept+dot(biases)+maximum([dot(row) for row in rows])

    def bound(sign):
        values = [sign*x for x in head]
        return sign*output_bias*scale+view(values[:width])+view(values[width:])

    return (max(bound(1), bound(-1))+16*scale-1)//(16*scale)+8*94


def verify(header, net, gate):
    assert hashlib.sha256(header.encode()).hexdigest() == net["header"]
    data = {k: [int(v, 0) for v in re.findall(r"-?0x[\da-fA-F]+|-?\d+", body)]
            for k, body in re.findall(r"NNUE_(\w+)\[\d+\] = \{([^}]+)\}", header)}
    width = net["H"]
    assert len(data["L0_COMP"]) == net["rice_bytes"]
    assert len(data["CODEBOOK"]) == 256 and len(data["B0"]) == width
    assert len(data["W1"]) == 16*width and len(data["B1"]) == 8
    rows = weights(data["L0_COMP"], data["CODEBOOK"], width)
    bounds = []
    for j, bias in enumerate(data["B0"]):
        maxima = [max(abs(row[j]) for row in rows[sq::64]) for sq in range(64)]
        bounds.append(abs(bias)+sum(sorted(maxima)[-32:]))
    assert max(bounds) == net["lane_bound"] <= 8191

    # The archived guest digest is in little-endian host order, with a
    # signed low lane (borrow into the high lane) and interleaved LUT pairs.
    buf = bytearray()
    for row in [*rows, data["B0"]]:
        for low, high in zip(row[::2], row[1::2], strict=True):
            buf.extend(struct.pack("<i", 4*(65536*high+low)))
    material = [8*94+353*p for p in (0, 3, 6, 9, 12, 15, 19)] + [9*981+2*(518+353+338)]
    for b, bias in enumerate(data["B1"]):
        lo = hi = bias
        for i in range(2*b*width, 2*(b+1)*width, 2):
            pair = data["W1"][i:i+2]
            for q in range(128):
                for w in pair:
                    magnitude = (abs(w)*q*q+8192)//16384
                    v = -magnitude if w < 0 else magnitude
                    buf.extend(struct.pack("<h", v))
                    if q == 127:
                        lo += min(0, v)
                        hi += max(0, v)
        bound = (max(abs(lo), abs(hi))+15)//16+material[b]
        if b == 0 and "pawn_bound" in net:
            assert bound == net["uncoupled_pawn"]
            coupled = pawn_bound(rows, data["B0"], data["W1"][:2*width], bias)
            assert coupled == net["pawn_bound"]
            bound = min(bound, coupled)
        assert bound == net["k90t8_by_phase"][b] < 28872
    buf.extend(struct.pack("<8h", *data["B1"]))
    assert len(buf) == gate["bytes"] and hashlib.sha256(buf).hexdigest() == gate["tables"]
