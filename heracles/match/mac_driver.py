#!/usr/bin/env python3
"""High-speed Max Plus mailbox driver for Heracles 68000 builds."""

import os
from pathlib import Path
import struct
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
_rom = ROOT / "vMac.ROM"
_legacy_rom = Path("/home/corban/minivmac-work/bin/vMac.ROM")
if not _rom.exists() and _legacy_rom.is_file():
    _rom = _legacy_rom
ROM_DEFAULT = os.environ.get("MAXPLUS_ROM", str(_rom))
MAXPLUS_DEFAULT = os.environ.get("MAXPLUS_EXE", str(ROOT / ("maxplus.exe" if os.name == "nt" else "maxplus")))


def check_inputs(rom, disk):
    if not Path(rom).is_file() or Path(rom).stat().st_size != 128 * 1024:
        raise ValueError(f"Expected a 128 KiB Mac Plus ROM at {rom}. Set MAXPLUS_ROM or place vMac.ROM in {ROOT}.")
    if not Path(disk).is_file():
        raise FileNotFoundError(f"Missing Mac disk image: {disk}")

MAILBOX_MAGIC_HEX = b"HRC1MAIL".hex().upper()

MB_CMD_IDLE      = 0
MB_CMD_SET_FEN   = 1
MB_CMD_PLAY_MOVE = 2
MB_CMD_SEARCH    = 3
MB_CMD_NEW_GAME  = 4
MB_CMD_PERFT     = 5
MB_CMD_EVAL      = 6

MB_ST_READY = 0
MB_ST_BUSY  = 1
MB_ST_DONE  = 2
MB_ST_ERR   = 3


class HeraclesMacWorker:
    def __init__(self, disk_path, rom_path=ROM_DEFAULT, maxplus_path=MAXPLUS_DEFAULT,
                 clock_scale=0.95, core="jit"):
        check_inputs(rom_path, disk_path)
        self.disk_path = disk_path
        cmd = [
            maxplus_path,
            "--rom", rom_path,
            "--disk", disk_path,
            "--core", core,
            "--clock-scale", str(clock_scale),
            "--ctl",
        ]
        if core == "jit":
            # Full Tier 2 minus --fast-smc (System 6.0.8 boot executes self-modifying PTCH code)
            cmd.extend(["--relax-slice", "--no-align-check", "--idle-skip", "--hle"])
        self.proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        self.mb_addr = None
        self.tt_bytes = 0
        try:
            self._boot_and_find()
        except BaseException:
            self.close()
            raise

    def _cmd(self, line):
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()
        resp = self.proc.stdout.readline()
        if not resp:
            err = self.proc.stderr.read()
            raise RuntimeError(f"maxplus EOF on {line!r}: {err}")
        return resp.strip()

    def _boot_and_find(self):
        # Boot in chunks until Heracles is running and TT is initialized
        for chunk in range(20):
            self._cmd("RUN 120")
            r = self._cmd(f"FIND {MAILBOX_MAGIC_HEX}")
            parts = r.split()
            if len(parts) == 2 and parts[1] != "NONE":
                addr = int(parts[1], 16)
                # Verify tt_bytes is populated (means init_tt_mac finished!)
                hdr = self._peek_bytes(addr, 0x3C)
                tt_bytes = struct.unpack(">I", hdr[0x38:0x3C])[0]
                if tt_bytes > 0:
                    self.mb_addr = addr
                    self.tt_bytes = tt_bytes
                    # Let window finish drawing, then snapshot slot 0
                    self._cmd("RUN 30")
                    self._cmd("SAVE 0")
                    return
        raise RuntimeError(f"Failed to locate HRC1MAIL mailbox in {self.disk_path}")

    def _peek_bytes(self, addr, length):
        r = self._cmd(f"PEEK {addr:X} {length}")
        parts = r.split()
        if len(parts) != 2:
            raise RuntimeError(f"Bad PEEK response: {r}")
        return bytes.fromhex(parts[1])

    def _poke_bytes(self, addr, data: bytes):
        r = self._cmd(f"POKEHEX {addr:X} {data.hex().upper()}")
        if not r.startswith("@@ OK"):
            raise RuntimeError(f"Bad POKEHEX response: {r}")

    def _run_mb_cmd(self, cmd_id, max_wait_ticks=36000):
        # Clear status to READY (0), write cmd
        self._poke_bytes(self.mb_addr + 0x10, struct.pack(">I", MB_ST_READY))
        self._poke_bytes(self.mb_addr + 0x0C, struct.pack(">I", cmd_id))
        t0 = time.monotonic()
        r = self._cmd(f"WAIT32 {self.mb_addr + 0x0C:X} 00000000 {max_wait_ticks}")
        dt = time.monotonic() - t0
        if not r.startswith("@@ OK"):
            raise RuntimeError(f"Mailbox cmd {cmd_id} timed out or failed: {r}")
        return dt

    def reset_snapshot(self):
        r = self._cmd("LOAD 0")
        if not r.startswith("@@ OK"):
            raise RuntimeError(f"LOAD 0 failed: {r}")

    def snap_pbm(self, path):
        return self._cmd(f"SNAP {path}")

    def new_game(self):
        self._run_mb_cmd(MB_CMD_NEW_GAME, 600)

    def set_fen(self, fen: str):
        raw = fen.encode("ascii")[:127] + b"\x00"
        self._poke_bytes(self.mb_addr + 0x44, raw)
        self._run_mb_cmd(MB_CMD_SET_FEN, 600)
        st = struct.unpack(">I", self._peek_bytes(self.mb_addr + 0x10, 4))[0]
        if st != MB_ST_DONE:
            raise ValueError(f"SET_FEN failed for {fen!r} (status={st})")

    def play_move(self, uci_move: str):
        raw = uci_move.encode("ascii")[:7]
        raw = raw + b"\x00" * (8 - len(raw))
        self._poke_bytes(self.mb_addr + 0x3C, raw)
        self._run_mb_cmd(MB_CMD_PLAY_MOVE, 600)
        st = struct.unpack(">I", self._peek_bytes(self.mb_addr + 0x10, 4))[0]
        if st != MB_ST_DONE:
            raise ValueError(f"PLAY_MOVE failed for {uci_move!r} (status={st})")

    def get_fen(self) -> str:
        raw = self._peek_bytes(self.mb_addr + 0x44, 128)
        return raw.split(b"\x00", 1)[0].decode("ascii", errors="replace")

    def search(self, soft_ticks=60, hard_ticks=60, max_depth=0, max_nodes=0):
        args = struct.pack(">IIII", max_depth, soft_ticks, hard_ticks, max_nodes)
        self._poke_bytes(self.mb_addr + 0x14, args)
        max_wait = max(hard_ticks + 600, 36000)
        wall = self._run_mb_cmd(MB_CMD_SEARCH, max_wait)
        out = self._peek_bytes(self.mb_addr + 0x24, 0x20)
        best_mv, score, depth, nodes, ticks, _tt = struct.unpack(">IiIIII", out[:24])
        mstr = out[24:32].split(b"\x00", 1)[0].decode("ascii", errors="replace")
        return {
            "move": mstr,
            "move_raw": best_mv,
            "score": score,
            "depth": depth,
            "nodes": nodes,
            "ticks": ticks,
            "wall_s": wall,
        }

    def perft(self, depth):
        args = struct.pack(">IIII", depth, 0, 0, 0)
        self._poke_bytes(self.mb_addr + 0x14, args)
        wall = self._run_mb_cmd(MB_CMD_PERFT, 360000)
        out = self._peek_bytes(self.mb_addr + 0x30, 8)
        nodes, ticks = struct.unpack(">II", out)
        return nodes, ticks, wall

    def eval_pos(self):
        self._run_mb_cmd(MB_CMD_EVAL, 600)
        return struct.unpack(">i", self._peek_bytes(self.mb_addr + 0x28, 4))[0]

    def close(self):
        if self.proc.poll() is None:
            try:
                self.proc.communicate("QUIT\n", timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.communicate()
        for pipe in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            pipe.close()
