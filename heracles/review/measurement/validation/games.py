"""Serial, fixed-count host games using the isolated R05 seat and pinned X01."""
from pathlib import Path
import ctypes as ct
import shutil
import subprocess as sp
import sys
import tempfile
import time

import chess

HERE = Path(__file__).resolve().parent
CONTROL = HERE.parents[2]/"recursive/control"
sys.path.insert(0, str(CONTROL))
from common import SOURCE, digest, lab, load, save
from thermal import group

HOST = CONTROL/"host.c"
PROBE = lab.EXACT/"build/exact/probe-X"
CHILDREN = HERE.parent/"children.json.gz"


def preflight(plan):
    worker = group(Path(Path("/proc/self/cgroup").read_text().strip()).name)
    assert (worker/"cpu.max").read_text().split() == ["12000", "20000"]
    pins = lab.pins()
    for file in (PROBE, HOST, HERE/plan, Path(__file__)):
        pins[file.name] = digest(file)
    assert pins["host.c"] == "3bd3f191829b4a78893abae0ca0bead580dc5a4058480dac013cb02c7c7e7f69"
    assert pins["probe-X"] == "ba4b6eea3f430e7efbd9f3afcb1589cf60126a6666f99d2465c809d7d49aca0f"
    return pins


def players(folder, src=HOST, includes=()):
    libs = []
    binary = folder/"white.so"
    sp.run(["gcc", "-O3", "-std=c99", "-fPIC", "-shared", "-Wall", *includes,
            "-I", str(SOURCE), str(src), "-o", str(binary)], check=True)
    shutil.copyfile(binary, folder/"black.so")
    for file in (binary, folder/"black.so"):
        lib = ct.CDLL(str(file))
        lib.start_player.restype = None
        lib.play_uci.argtypes = [ct.c_char_p]
        lib.play_uci.restype = None
        lib.choose_uci.argtypes = [ct.c_int, ct.POINTER(ct.c_int)]
        lib.choose_uci.restype = ct.c_char_p
        libs.append(lib)
    assert libs[0]._handle != libs[1]._handle
    return libs


def start(seats, moves):
    b = chess.Board()
    for s in seats:
        s.start_player()
    for m in moves:
        push(b, seats, m)
    return b


def push(b, seats, m):
    assert b.push_uci(m)
    for s in seats:
        s.play_uci(m.encode())


def choose(s, cap):
    out = (ct.c_int*3)()
    return [s.choose_uci(cap, out).decode(), *out]


def play(seats, moves, cap):
    b = start(seats, moves)
    turns = []
    while True:
        result = b.outcome(claim_draw=True)
        if result:
            score = .5 if result.winner is None else int(result.winner == chess.WHITE)
            return [score, result.termination.name, turns]
        if len(turns) >= 400:
            return [.5, "CAP", turns]
        record = choose(seats[int(not b.turn)], cap)
        push(b, seats, record[0])
        turns.append(record)


def check(moves, game, cap, color, exe=PROBE):
    cmds = ["!"+chess.STARTING_FEN] + ["+"+m for m in moves]
    expected = []
    for i, turn in enumerate(game[2], len(moves)):
        if i % 2 == color:
            cmds.append("?")
            expected.append(list(map(str, turn)))
        cmds.append("+"+turn[0])
    log = sp.check_output([exe, str(cap)], input="\n".join(cmds)+"\n", text=True)
    assert [line.split()[-4:] for line in log.splitlines()] == expected
    return len(expected)


def continuations(dest):
    assert not dest.exists()
    pins = preflight("M3.md")
    pins[CHILDREN.name] = digest(CHILDREN)
    assert pins[CHILDREN.name] == load(HERE.parent/"results.json")["sha256"][CHILDREN.name]
    histories = sorted(load(CHILDREN)["prices"]["sf"])
    assert len(histories) == 895
    cap, replayed, games = 4096, 0, {}
    tic = time.monotonic()
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        seats = players(Path(tmp))
        for i, key in enumerate(histories):
            moves = key.split()
            games[key] = play(seats, moves, cap)
            if i % 64 == 0:
                replayed += sum(check(moves, games[key], cap, c) for c in (0, 1))
    save(dest, dict(pins=pins, cap=cap, chess=chess.__version__, games=games,
                    replayed=replayed, seconds=round(time.monotonic()-tic, 2)))


if __name__ == "__main__":
    continuations(Path(sys.argv[1]))
