"""Portable checks of the release C engine and both Max Plus cores, without Apple firmware."""
import gzip
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
from contextlib import closing


ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "heracles/engine"
RESULTS = ROOT / "heracles/review/measurement/v35/speed/results"
EXE = ".exe" if os.name == "nt" else ""
DISK = ROOT / "heracles/releases/3.6/Heracles-3.6.dsk"
MAXPLUS = ROOT / ("maxplus" + EXE)
sys.path.insert(0, str(ROOT / "heracles/match"))
from mac_driver import HeraclesMacWorker


def check_searches():
    # Compare the complete iteration trace, including the submitted move on interruption.
    for name in ("suites-x1.json", "suites-heldout-x1.json.gz", "suites-stress.json.gz"):
        read = gzip.open if name.endswith(".gz") else open
        with read(RESULTS / name, "rt", encoding="utf-8") as f:
            suites = json.load(f)
        total = 0
        for suite in suites:
            result = subprocess.run(
                [ENGINE / ("probe" + EXE), str(suite["nodes"])],
                input="\n".join(suite["lines"]) + "\n", text=True,
                stdout=subprocess.PIPE, check=True, timeout=120,
            )
            got, want = result.stdout.splitlines(), suite["expected"]
            if got != want:
                i = next((i for i, (a, b) in enumerate(zip(got, want)) if a != b),
                         min(len(got), len(want)))
                raise AssertionError(f"{name}/{suite['key']} search {i}: "
                                     f"got {got[i:i+1]}, expected {want[i:i+1]}")
            total += len(got)
        print(f"{name}: {total} searches exact", flush=True)


def check_uci():
    result = subprocess.run(
        [ENGINE / ("heracles_uci" + EXE)],
        input="uci\nisready\nucinewgame\nposition startpos\ngo depth 7\nquit\n",
        text=True, stdout=subprocess.PIPE, check=True, timeout=15,
    )
    lines = result.stdout.splitlines()
    if "uciok" not in lines or "readyok" not in lines or lines[-1:] != ["bestmove e2e4"]:
        raise AssertionError(result.stdout)
    print("UCI: handshake and depth-7 search passed")


def check_machine(tmp, core, *flags):
    # A tiny 68000 reset program. Disable the ROM overlay, write/read the VIA
    # direction register, shift the result, then store it in RAM and spin.
    rom = tmp / "test firmware.rom"
    code = bytes.fromhex(
        "13fc 0010 00e80600"  # move.b #$10,DDRA
        "13fc 0000 00e80200"  # move.b #0,ORA
        "13fc 005a 00e80600"  # move.b #$5a,DDRA
        "7000 1039 00e80600"  # moveq #0,d0; move.b DDRA,d0
        "7203 e3a8"           # moveq #3,d1; lsl.l d1,d0
        "21c0 1000"           # move.l d0,$1000.w
        "21fc 48524331 2000"  # minimal mailbox header: 'HRC1'
        "21fc 4d41494c 2004"  # 'MAIL'
        "21fc 00100000 2038"  # tt_bytes = 1 MiB
        "60fe"                # bra.s *
    )
    rom.write_bytes((struct.pack(">II", 0x300000, 0x400008) + code).ljust(131072, b"\0"))
    snap = tmp / "test screen.pbm"
    result = subprocess.run(
        [MAXPLUS, "--rom", rom, "--disk", DISK, "--core", core, *flags, "--ctl"],
        input=("RUN 2\nPEEK 1000 4\nSAVE 0\nPOKEHEX 1000 ABCDEF12\nPEEK 1000 4\n"
               f"LOAD 0\nRUN 2\nPEEK 1000 4\nSNAP {snap}\nTIME\nQUIT\n"),
        env=dict(os.environ, JIT_STATS="1"), capture_output=True, text=True,
        check=True, timeout=15,
    )
    rows = result.stdout.splitlines()
    if (len(rows) != 11 or rows[1] != "@@ 000002D0" or rows[4] != "@@ ABCDEF12"
            or rows[7] != rows[1] or not rows[8].startswith("@@ OK ")
            or not snap.read_bytes().startswith(b"P4\n512 342\n")):
        raise AssertionError((rows, result.stderr))
    if core == "jit" and not re.search(r"maxplus jit: .*ran=[1-9]", result.stderr):
        raise AssertionError("JIT did not run: " + result.stderr)
    if core == "jit" and not flags:
        with closing(HeraclesMacWorker(DISK, rom, MAXPLUS)) as w:
            if (w.mb_addr, w.tt_bytes) != (0x2000, 1048576):
                raise AssertionError("Mailbox discovery failed")
            w._poke_bytes(0x1000, b"test")
            w.reset_snapshot()
            if w._peek_bytes(0x1000, 4) != bytes.fromhex("000002d0"):
                raise AssertionError("Mailbox snapshot restore failed")
    return rows[7:10]


if __name__ == "__main__":
    check_uci()
    with tempfile.TemporaryDirectory(prefix="Max Plus ") as folder:
        tmp = Path(folder)
        expected = check_machine(tmp, "interp")
        for flags in ((), ("--fast",)):
            actual = check_machine(tmp, "jit", *flags)
            if actual != expected:
                raise AssertionError((flags, actual, expected))
        print("Max Plus: interpreter, JIT and --fast agree on synthetic ROM")
    check_searches()
