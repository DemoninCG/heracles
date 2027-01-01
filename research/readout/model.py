"""Readout interchange format: little-endian int16, in training order."""

from pathlib import Path
import re
import sys
import numpy as np
from bounds import score_bounds

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "build"
ENGINE = ROOT / "heracles/engine"
sys.path.insert(0, str(ROOT / "heracles/mac"))
import nnue_lanes

H = 112
SHAPE = (16, H, 128)
SIZE = int(np.prod(SHAPE))


def original():
    net = nnue_lanes.Network(ENGINE / "nnue_data_v33.h")
    x = np.arange(128)
    v = (net.w1[..., None]*x*x + net.u1[..., None]*(128*x)
         + net.h1[..., None]*np.maximum(x-64, 0)**2)
    values = np.sign(v) * ((abs(v) + 8192) >> 14)
    return net.b1, values


def validated(bias, values, inputs=None):
    bias, values = np.asarray(bias, dtype=np.int64), np.asarray(values, dtype=np.int64)
    assert bias.shape == (8,) and values.shape == SHAPE
    for a in (bias, values):
        if a.min() < -32768 or a.max() > 32767:
            raise ValueError("signed word out of range")
    net = nnue_lanes.Network(ENGINE / "nnue_data_v33.h")
    if inputs is not None:
        b,w=map(lambda a:np.asarray(a,dtype=np.int64),inputs)
        assert b.shape==(H,) and w.shape==(12,64,H)
        if np.abs(b).max()>32767 or np.abs(w).max()>4095:
            raise ValueError("Input out of range")
        if w[[0,6]][:,[*range(8),*range(56,64)]].any():
            raise ValueError("Pawn weights on first or last rank")
        net.b0,net.w0=b,w
        net.lo=b+np.sort(np.minimum(w.min(0),0),axis=0)[:32].sum(0)
        net.hi=b+np.sort(np.maximum(w.max(0),0),axis=0)[-32:].sum(0)
    if np.any(values * (np.arange(128) < net.first[:, None])):
        raise ValueError("nonzero score in a skipped activation")
    net.cost = np.vstack((-values.min(axis=-1), values.max(axis=-1))).T
    schedule = (ENGINE / "nnue_lanes.h").read_text()
    # Includes signed range checks on every scheduled 16-bit subtotal.
    _, _, folds = nnue_lanes.verify(net, schedule)
    assert np.max(abs(bias)) + 224*np.max(abs(values)) < 2**31
    score_bounds(net, bias, values)
    return net, schedule, folds


def write(path, bias, values):
    validated(bias, values)
    with path.open("xb") as stream:
        stream.write(np.asarray(bias, dtype="<i2").tobytes())
        stream.write(np.asarray(values, dtype="<i2").tobytes())


def read(path):
    data = np.frombuffer(path.read_bytes(), dtype="<i2").astype(np.int64)
    assert len(data) == 8+SIZE
    return data[:8], data[8:].reshape(SHAPE)


def packed(bias, values, inputs=None):
    net, schedule, folds = validated(bias, values, inputs)
    lanes = []
    for line in schedule.splitlines():
        m = re.fullmatch(r"[LW]\(([\d, ]+)\)", line.strip())
        if m:
            _, a, b, _, _, _ = map(int, m[1].split(","))
            lanes.extend((a,b))
    assert sorted(lanes) == list(range(H))
    table = np.empty((16, H//4, 128, 4), dtype=">i2")
    for j, lane in enumerate(lanes):
        row = np.arange(128)
        if j < nnue_lanes.DENSE and j % 8 < 4:
            row = 127 - row
        q = np.minimum(127, row + net.first[lane])
        table[:, j//4, :, j%4] = values[:, lane, q]
    return np.asarray(bias, dtype=">i2").tobytes(), table.tobytes(), folds


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    bias, original_table = original()
    write(OUT / "original.lut", bias, original_table)
    # Both the raw table and bias change. The perturbation is deliberately
    # large enough to move many evaluations. This is an installation test.
    demo = original_table.copy()
    demo[:, ::7, 11:80] += 4
    write(OUT / "demo.lut", bias + 128, demo)
