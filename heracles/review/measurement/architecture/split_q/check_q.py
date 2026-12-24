"""Inspect actual guest table contents and writes below a depth-one root."""
from contextlib import closing
import hashlib
import subprocess as sp
import sys
import tempfile

import chess
import numpy as np

from time_q import ARMS, HERE, OUT, PLAYER, bench, disks, identity, player, restore_next

ROOTS = [
    chess.STARTING_FEN,
    "rnbqkb1r/pppp1ppp/5n2/4p3/3P4/5N2/PPP1PPPP/RNBQKB1R w KQkq - 2 3",
    "7k/8/4p3/3p4/2P5/3P4/8/K7 w - - 0 1",
    "k7/7p/8/8/8/8/1P6/4K3 w - - 0 1",
]


def layout(worker, folder):
    symbols = {}
    for line in sp.check_output(["nm", "-S", folder/"heracles/build/cmake/Heracles.code.bin.gdb"],
                                text=True).splitlines():
        fields = line.split()
        if len(fields) == 4:
            symbols[fields[3]] = int(fields[0], 16), int(fields[1], 16)
    base = worker.mb_addr - symbols["g_mailbox"][0]
    assert symbols["g_eval_tt"][1] == 262144 and worker.tt_bytes == 2097152
    assert symbols["g_nnue_acc"][1] == 68*464
    assert int.from_bytes(worker._peek_bytes(0x908, 4), "big") - int.from_bytes(
        worker._peek_bytes(0x130, 4), "big") == 56*1024
    return {k: (base+addr, size) for k, (addr, size) in symbols.items()}


def peek(w, addr, length):
    data = b"".join(w._peek_bytes(addr+i, min(1024, length-i)) for i in range(0, length, 1024))
    assert len(data) == length
    return data


def tables(worker, symbols, live):
    installed = bytearray()
    restored = bytearray()
    for name, width in (("w0", 4), ("b0", 4), ("lut", 2), ("b1", 2)):
        data = peek(worker, *symbols["g_nnue_"+name])
        a = np.frombuffer(data, f">i{width}").astype(f"<i{width}")
        installed.extend(a.tobytes())
        if not live and name != "b1":
            a = a.reshape(-1, 56, 256 if name == "lut" else 1)
            if name == "lut":
                assert not a[:, 32:].any()
            else:
                assert np.array_equal(a[:, 32:], a[:, :24])
            a = a[:, :32]
        restored.extend(a.tobytes())
    ref = player.NAME if live else PLAYER+"-p1-joined"
    assert len(installed) == 631024 and len(restored) == (631024 if live else 360592)
    assert hashlib.sha256(restored).hexdigest() == player.load(restore_next.SEALED/(ref+".json"))["guest_tables"]
    return hashlib.sha256(installed).hexdigest()


def writes(w, addr, size, split):
    """No checks at the root: at depth one all real children go straight to Q."""
    assert size == 68*464
    cases = []
    for fen in ROOTS:
        board = chess.Board(fen)
        assert board.is_valid() and not board.is_check() and not any(map(board.gives_check, board.legal_moves))
        w.reset_snapshot()
        w.set_fen(fen)
        # Seed only payloads; never change live metadata or place a marker at root.
        marker = hashlib.shake_128(fen.encode()).digest(size)
        for i in range(464, size, 464):
            w._poke_bytes(addr+i, marker[i:i+448])
        result = w.search(0, 0, max_depth=1)
        assert result["depth"] == 1 and board.parse_uci(result["move"])
        seen = peek(w, addr, size)
        changed = []
        for off, length in ((0, 128), (128, 96)):
            changed.append([i for i in range(1, 68) if any(
                seen[j:j+length] != marker[j:j+length] for j in (464*i+off, 464*i+224+off))])
        fast, slow = changed
        assert fast and slow == ([] if split else fast), (fen, changed)
        cases.append(dict(fast=fast, slow=slow, **{k: result[k] for k in ("move", "score", "nodes")}))
    assert any(len(case["fast"]) > 1 for case in cases)
    return cases


def check(arm):
    folder = OUT/arm
    info = player.load(HERE/"guest"/(arm+".json"))
    disk, dates = identity(folder)
    assert info["jit"]["disk"] == disk
    assert info["jit"]["application"] == bench.application(folder)
    result = dict(disk=disk, dates=dates)
    for core in ("jit", "interp"):
        with closing(bench.guest.HeraclesMacWorker(str(folder/"mac.dsk"), core=core)) as w:
            symbols = layout(w, folder)
            if core == "jit":
                result["tables"] = tables(w, symbols, arm == "witness")
            cases = writes(w, *symbols["g_nnue_acc"], arm in ("split", "witness"))
            if core == "interp":
                assert cases == result["writes"]
            result["writes"] = cases
    print(arm, "verified both cores; modified child slots (fast, slow):",
          [(c["fast"], c["slow"]) for c in cases], flush=True)
    return result


def paths():
    folder = OUT/"witness"
    assert bench.manifest(folder)["source"] == player.load(HERE/"guest/witness.json")["sources"]
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        exe = tmp+"/paths"
        sp.run(["gcc", "-std=c99", "-O3", *player.FLAGS, "-I", folder/"heracles/engine",
                HERE/"paths.c", "-o", exe], check=True)
        result = sp.check_output([exe], text=True).strip()
    print(result, flush=True)
    return result


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit("usage: check_q.py")
    disks.guarded()
    report = {arm: check(arm) for arm in ARMS}
    for arm in ("tagged", "read", "split"):
        assert report[arm]["tables"] == report["wide"]["tables"]
        for a, b in zip(report[arm]["writes"], report["tagged"]["writes"], strict=True):
            assert all(a[k] == b[k] for k in ("move", "score", "nodes", "fast"))
    player.freeze(HERE/"guest/check.json", dict(fens=ROOTS, arms=report, paths=paths()))
