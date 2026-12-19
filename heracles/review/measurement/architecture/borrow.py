"""Read-only X01 feasibility probe. Run from the heracles repo:
/home/corban/chessmaster/.venv/bin/python -B heracles/recursive/caller/guard.py heracles/review/measurement/architecture/borrow.py
Tests a proposed architecture, NOT an equivalence to X01 or a strength forecast.
"""
import gzip
import json
import re
import sys
from pathlib import Path
from subprocess import check_output
from time import perf_counter

import chess
import numpy as np

sys.path.insert(0, str(Path("heracles/trials").resolve()))
from integer import arrays, decode, lut, ROW

X = Path("/home/corban/heracles-exact/heracles/build/exact/X01")
src = X / "heracles"
panel = Path("heracles/review/measurement/resolution/panel.json.gz")

# A low-lane borrow gives the high lookup a word index 4*h - 1.
# Enumerate every d8 keeping the address on this pair's high-lane LUT.
allowed = [d for d in range(-128, 128) if
           all(4*h - 1 + d in range(2, 511, 4) for h in range(1, 128))]
assert allowed == [-1, 3]
print("in-bounds high-lane offsets", allowed)

# Look only at the linked 24-pair inner body. No disk or build changes.
elf = (src / "build/cmake/Heracles.code.bin.gdb").read_bytes()
borrow = bytes.fromhex("d6f10003")
blocks = re.findall(rb"\x20\x18.{50,78}?\xd2\xc4", elf, flags=re.DOTALL)
blocks = [b for b in blocks if borrow in b]
assert len(blocks) == 24 and b"".join(blocks) in elf
assert all(b.count(borrow) == 1 for b in blocks)

def execute(code, lo, hi):
    """Restricted 68000 interpreter; return the nonzero lookup addresses and path."""
    d = ((hi << 18) + 4*lo) & 0xffffffff
    n, z, v, c = d >= 1 << 31, d == 0, False, False
    pc, addresses, path = 2, [], []
    while pc < len(code) and len(path) < 30:
        path.append(pc)
        op = int.from_bytes(code[pc:pc+2], "big")
        pc += 2
        w = d & 65535
        if op == 0x4a40:
            n, z, v, c = w >= 32768, w == 0, False, False
        elif op == 0xb043:
            n, z, c = ((w - 508) & 65535) >= 32768, w == 508, w < 508
            v = w >= 32768 and not n
        elif op == 0x4840:
            d = (w << 16) | (d >> 16)
            n, z, v, c = d >= 1 << 31, d == 0, False, False
        elif op in (0xd6f1, 0xd6e9):
            if op == 0xd6f1:
                assert code[pc] == 0
                off = (w if w < 32768 else w-65536) + int.from_bytes(code[pc+1:pc+2], "big", signed=True)
            else:
                off = int.from_bytes(code[pc:pc+2], "big", signed=True)
            pc += 2
            assert 0 <= off <= 510 and off % 2 == 0
            if off > 2:
                addresses.append(off)
        elif op == 0xd2c4:
            assert pc == len(code)
            return sorted(addresses), path
        else:
            take = {0x60:True, 0x62:not (c or z), 0x63:c or z, 0x6a:not n, 0x6b:n,
                    0x6e:not z and n == v, 0x6f:z or n != v}[op >> 8]
            if take:
                pc += int.from_bytes(code[pc-1:pc], "big", signed=True)
    raise AssertionError((code.hex(), lo, hi))

def clip(x):
    return min(127, max(0, x))

def expected(l, h):
    return sorted(x for x in [4*clip(l), 4*clip(h)+2] if x > 2)

cases = 0
for code in set(blocks):
    gated = code.replace(borrow, bytes.fromhex("d6f100ff"))
    for l in [-8191, -1, 0, 1, 126, 127, 128, 8191]:
        for h in [-8191, -1, *range(130), 8191]:
            a, path = execute(code, l, h)
            b, gated_path = execute(gated, l, h)
            assert path == gated_path and a == expected(l, h) and b == expected(l, h-(l<0))
            cases += 1
print("linked pair blocks", len(blocks), "distinct", len(set(blocks)), "paired path/address checks", cases)

net = arrays((src / "engine/nnue_data.h").read_text())
w, t = decode(net), lut(net)
fens, raw = [], []
for _, _, history, *_ in json.loads(gzip.decompress(panel.read_bytes()))["forecast"]:
    b = chess.Board()
    for move in history.split():
        b.push_uci(move)
    fens.append(b.fen())
    perspectives = []
    for side in (b.turn, not b.turn):
        mask = (0 if side else 56) ^ (7 if b.king(side) & 4 else 0)
        features = [(p.piece_type-1 + 6*(p.color != side))*64 + (s ^ mask)
                    for s, p in b.piece_map().items()]
        perspectives.append(w[features].sum(axis=0) + net["NNUE_B0"])
    raw.append(np.concatenate(perspectives))
raw = np.array(raw)
rows = np.frombuffer(check_output([X/"features"], input=("\n".join(fens)+"\n").encode()), ROW)
q = raw.clip(0,127)
assert np.array_equal(q, rows["q"])
b = rows["bucket"]
base = t[b[:,None],np.arange(96),q].sum(axis=1) + net["NNUE_B1"][b]
assert np.array_equal((base >> 4) + rows["mat"], rows["raw"])
print("C-matched raw static scores", len(q))

def all_masks(delta, residual):
    """Exact range of sum((residual+delta@mask)**2) before scalar rounding.
    Sum the 3 within-group and 3 between-group terms for 8+8+8 bits.
    """
    tic = perf_counter()
    gram = delta.T @ delta
    linear = 2 * (residual @ delta)
    base_cost = residual @ residual
    assert int(base_cost) + 24*int(abs(linear).max()) + 24**2*int(abs(gram).max()) < 2**62
    u = (np.arange(256)[:,None] >> np.arange(8)) & 1
    lo, mid, hi = slice(0,8), slice(8,16), slice(16,24)
    def self_cost(i):
        return u @ linear[i] + ((u @ gram[i,i])*u).sum(axis=1)
    def cross(i, j):
        return 2*u @ gram[i,j] @ u.T
    ab = cross(lo,mid) + self_cost(lo)[:,None] + self_cost(mid)[None,:] + base_cost
    ac = cross(lo,hi) + self_cost(hi)[None,:]
    bc = cross(mid,hi)
    prep_time = perf_counter()-tic
    extrema = []
    for i in range(256):
        costs = bc + ab[i,:,None] + ac[i,None,:]
        for j in (costs.argmin(), costs.argmax()):
            extrema.append((costs.ravel()[j], i + (j//256)*256 + (j%256)*65536))
    elapsed = perf_counter()-tic
    for val, mask in [min(extrema),max(extrema)]:
        z = residual + delta @ ((mask >> np.arange(24)) & 1)
        assert val == z @ z
    print("16,777,216 mask cost range, squared table units", int(min(extrema)[0]), int(max(extrema)[0]),
          "seconds incl. summary", round(elapsed,4), "summary", round(prep_time,4))
    return min(extrema), max(extrema)

for name, src_lanes, dst_lanes in [
    ("X01 pairing", np.arange(0,96,2), np.arange(1,96,2)),
    ("reversed within each pair", np.arange(1,96,2), np.arange(0,96,2))]:
    shifted = (raw[:,dst_lanes] - (raw[:,src_lanes] < 0)).clip(0,127)
    delta = (t[b[:,None],dst_lanes,shifted] - t[b[:,None],dst_lanes,q[:,dst_lanes]])
    pairs = delta.reshape(len(q),2,24).sum(axis=1)
    change = ((base+pairs.sum(axis=1)) >> 4) - (base >> 4)
    print(name, "all 24 enabled, frozen weights:")
    print("altered indices", (shifted != q[:,dst_lanes]).sum(), "of", shifted.size,
          "nonzero pair deltas by site", (pairs != 0).sum(axis=0).tolist())
    print("changed cp scores", np.count_nonzero(change), "mean", change.mean(),
          "RMS cp", np.mean(change**2)**0.5, "range", (change.min(), change.max()))
    # Sensitivity ceiling on this public sample. No target label or learning.
    low, high = all_masks(pairs, np.zeros_like(base))
    assert low[0] == 0
    print("max RMS raw shift (pre-rounding) cp", np.sqrt(high[0]/len(q))/16)
