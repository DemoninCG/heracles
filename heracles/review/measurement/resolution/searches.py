"""Cheap panel of complete programs. Price the union of choices separately."""
import ctypes as ct
from pathlib import Path
import shutil
import sys
import tempfile
from time import monotonic

import numpy as np

from panel import HERE, OLD, digest, load, pins, save
from games import CONTROL, SOURCE, choose, lab, players
from integer import lut
from screen import board, probe

PANEL = HERE/"panel.json.gz"
MENU = HERE/"directions.json.gz"
EXTRA = ("half", "more", "noLMR", "noNMP")
MODES = {"flash": (512, 0), "cold": (2048, 0), "warm": (4096, 2)}
ABLATE = {"noLMR": "depth >= 3 && legal >= 3 && !is_tact", "noNMP": "allow_null && depth >= 3"}


def inputs(*more):
    locks = pins(PANEL, MENU, OLD/"menu.json.gz", HERE/"seat.c", Path(__file__),
                 OLD.parents[2]/"trials/integer.py", *more)
    data = load(MENU)
    assert data["pins"].items() <= {**locks, **{k: digest(HERE/k)
                                          for k in ("visits.h", "directions.py")}}.items()
    assert load(PANEL)["pins"].items() <= locks.items()
    return locks, data["arms"]


def cap(name, n):
    return n//2 if name == "half" else n*3//2 if name == "more" else n


def source(folder, k):
    shutil.copyfile(SOURCE/"engine_unity.c", folder/"engine_unity.c")
    if k in ABLATE:
        needle = ABLATE[k]
        text = lab.edit((SOURCE/"search.c").read_text(), needle, "0 && "+needle)
        (folder/"search.c").write_text(text)


def compile_seats(folder):
    result, hashes = {}, {}
    for k in ("X", *ABLATE):
        dest = folder/k
        dest.mkdir()
        source(dest, k)
        # The host QA128 readout usually loads the compile-time bias even
        # though initialization also populates a RAM copy. Use that copy.
        code = lab.edit((SOURCE/"nnue.c").read_text(), "NNUE_B1[bkt]",
                        "g_nnue_b1[bkt]", 4)
        (dest/"nnue.c").write_text(code)
        pair = players(dest, HERE/"seat.c", ("-I", str(dest), "-I", str(CONTROL)))
        for s in pair:
            s.install.argtypes = [ct.c_void_p]*2
            s.install.restype = None
            for f in (s.measure, s.previous):
                f.argtypes = [ct.c_int, ct.POINTER(ct.c_int)]
                f.restype = ct.c_char_p
        result[k] = pair
        hashes[k] = digest(dest/"white.so")
    assert len({s._handle for pair in result.values() for s in pair}) == 6
    return result, hashes


def setup(seats, menu, k, seat=0):
    s = seats[k if k in ABLATE else "X"][seat]
    p = np.array(menu[k if k in menu else "X"]["head"])
    bias = np.ascontiguousarray(p[:, 0], np.int16)
    cells = lut(dict(NNUE_W1=p[:, 1:].ravel(), NNUE_B1=p[:, 0]))
    packed = np.ascontiguousarray(cells.reshape(8, 48, 2, 128).swapaxes(2, 3), np.int16)
    s.install(bias.ctypes.data, packed.ctypes.data)
    return s


def measure(s, n):
    out = (ct.c_int*3)()
    turn = [s.measure(n, out).decode(), *out]
    cp = ct.c_int()
    for i in range(2):
        m = s.previous(i, ct.byref(cp))
        if m:
            turn.append([m.decode(), cp.value])
    return turn


def forced(s, moves, n, warm):
    s.start_player()
    count = 0
    for j, m in enumerate(moves):
        if j >= 10 and (len(moves)-j) in range(2, warm*2+1, 2):
            count += choose(s, n)[3]
        s.play_uci(m)
    return measure(s, n), count


def collect(folder, path):
    locks, arms = inputs(OLD/"forecasts.json.gz")
    arms.update(load(OLD/"menu.json.gz")["arms"])
    rows = load(PANEL)["forecast"]
    histories = [r[2].split() for r in rows]
    legal = [{m.uci() for m in board(h).legal_moves} for h in histories]
    lines = [[m.encode() for m in h] for h in histories]
    tic = monotonic()
    seats, builds = compile_seats(folder)
    seconds = {"build": monotonic()-tic}
    old = load(OLD/"forecasts.json.gz")["roots"]
    for name in old[0][3]:
        s = setup(seats, arms, name)
        for _, _, h, cells in old[::8]:
            r, _ = forced(s, [m.encode() for m in h.split()], 4096, 2)
            assert r[:4] == cells[name]
    print("reproduced", len(old[::8])*len(old[0][3]), "M4 submissions", flush=True)
    records, nodes = {}, {}
    for mode, (n, warm) in MODES.items():
        records[mode], seconds[mode], nodes[mode] = {}, {}, {}
        for k in (*arms, *EXTRA):
            t = monotonic()
            s = setup(seats, arms, k)
            runs = [forced(s, h, cap(k, n), warm) for h in lines]
            seconds[mode][k] = monotonic()-t
            turns = [r[0] for r in runs]
            nodes[mode][k] = sum(r[3]+w for r, w in runs)
            assert all(all(m in legal[i] for m in [r[0]]+[v[0] for v in r[4:]])
                       for i, r in enumerate(turns))
            if k == "X":
                for i in range(0, len(rows), 32):
                    assert turns[i][:4] == probe(rows[i][2], n, bool(warm))
            records[mode][k] = turns
        print(mode, sum(nodes[mode].values()), sum(seconds[mode].values()), flush=True)
    save(path, dict(pins=locks, builds=builds, seconds=seconds, nodes=nodes,
                    modes=MODES, turns=records))


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    assert not dest.exists()
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        collect(Path(tmp), dest)
