#!/usr/bin/env python3
"""Max Plus 4 MB Benchmark & Parity Suite (Idle + Compute-Bound + Save-States)."""
import argparse
import os
import subprocess
import tempfile
import time

from cm2000 import command
TICK_HZ = 60.14742


class Session:
    def __init__(self, core="jit", env_extra=None, extra_args=None):
        env = os.environ.copy()
        if env_extra:
            env.update(env_extra)
        cmd = command(core)
        if extra_args:
            cmd += list(extra_args)
        self.p = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, env=env,
        )

    def cmd(self, s):
        self.p.stdin.write(s + "\n")
        self.p.stdin.flush()
        response = self.p.stdout.readline().strip()
        if not response or response.startswith("@@ ERR"):
            raise RuntimeError(f"Max Plus failed for {s!r}: {response or self.p.stderr.read()}")
        return response

    def snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            return self.cmd("SNAP " + os.path.join(tmp, "screen.pbm"))

    def run(self, ticks):
        return self.cmd(f"RUN {ticks}")

    def click(self, x, y, hold=6, settle=20):
        self.cmd(f"MOUSE {x} {y}")
        self.run(4)
        self.cmd("BUTTON 1")
        self.run(hold)
        self.cmd("BUTTON 0")
        self.run(settle)

    def menu_item(self, y):
        self.cmd("MOUSE 66 9")
        self.run(6)
        self.cmd("BUTTON 1")
        self.run(12)
        self.cmd(f"MOUSE 66 {y}")
        self.run(12)
        self.cmd("BUTTON 0")
        self.run(45)

    def type_keys(self, keycodes):
        for kc in keycodes:
            self.cmd(f"KEY {kc} 1")
            self.run(6)
            self.cmd(f"KEY {kc} 0")
            self.run(6)

    def close(self):
        self.cmd("QUIT")
        self.p.wait()
        return self.p.stderr.read()


def run_suite(core, compute_ticks=3600, idle_ticks=3600, jit_stats=None, extra_args=None):
    env = {"JIT_STATS": str(jit_stats)} if jit_stats else None
    s = Session(core=core, env_extra=env, extra_args=extra_args)

    # 1. Boot to Chessmaster 2000 board
    s.run(1800)

    # 2. Save-state determinism test
    r_save = s.cmd("SAVE 0")
    s.run(300)
    c1 = s.snapshot()
    r_load = s.cmd("LOAD 0")
    s.run(300)
    c2 = s.snapshot()
    assert c1 == c2, f"[{core}] Save-state mismatch: {c1} != {c2}"

    # 3. Idle / Toolbox-heavy benchmark (from clean post-boot snapshot)
    s.cmd("LOAD 0")
    t0 = time.monotonic()
    s.run(idle_ticks)
    dt_idle = time.monotonic() - t0
    idle_crc = s.snapshot()
    idle_x = (idle_ticks / TICK_HZ) / dt_idle

    # 4. Compute-bound benchmark: Cmd+L -> Level 12 (1 move in 6000 min), play 1. h2h4 (book) + 2. a2a4 (out of book!)
    s.cmd("LOAD 0")
    s.cmd("KEY 55 1"); s.run(6); s.cmd("KEY 37 1"); s.run(6)
    s.cmd("KEY 37 0"); s.run(6); s.cmd("KEY 55 0"); s.run(30)
    s.click(157, 77 + 20 * 11)            # Level 12 (1 move in 6000 min)
    s.click(295, 325)                     # OK
    s.type_keys([4, 19, 4, 21, 36])       # 1. h2h4 + Return
    s.run(240)                            # let book reply (1... e7-e5) finish
    s.type_keys([0, 19, 0, 21, 36])       # 2. a2a4 + Return -> forces deep 68000 search!
    s.run(60)                             # settle into deep search

    t0 = time.monotonic()
    s.run(compute_ticks)
    dt_comp = time.monotonic() - t0
    comp_crc = s.snapshot()
    comp_x = (compute_ticks / TICK_HZ) / dt_comp

    stderr = s.close()
    print(f"[{core:6s}] save={r_save} load={r_load} | "
          f"IDLE({idle_ticks}t): {dt_idle:.4f}s ({idle_x:6.1f}x) {idle_crc} | "
          f"COMPUTE({compute_ticks}t): {dt_comp:.4f}s ({comp_x:6.1f}x) {comp_crc}")
    if stderr.strip():
        print(stderr.strip())
    return idle_crc, comp_crc, idle_x, comp_x


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cores", default="interp,jit")
    ap.add_argument("--ticks", type=int, default=3600)
    ap.add_argument("--jit-stats", type=int, default=0)
    ap.add_argument("--extra-args", default="")
    args = ap.parse_args()
    eargs = args.extra_args.split() if args.extra_args.strip() else []

    results = {}
    for c in args.cores.split(","):
        c = c.strip()
        if c:
            results[c] = run_suite(c, compute_ticks=args.ticks, idle_ticks=args.ticks,
                                   jit_stats=(args.jit_stats if c == "jit" else 0),
                                   extra_args=(eargs if c == "jit" else None))

    if "interp" in results and "jit" in results:
        assert results["interp"][0] == results["jit"][0], "IDLE CRC MISMATCH!"
        assert results["interp"][1] == results["jit"][1], "COMPUTE CRC MISMATCH!"
        print("PARITY CHECK: PASS (bit-identical idle & compute framebuffers)")


if __name__ == "__main__":
    main()
