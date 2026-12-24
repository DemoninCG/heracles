"""Bounded single-search debugger on the instrumented interpreter.
  dbg.py NAME [nodes ...]     first differing search of the special suite, or where the guest is stuck
"""
import struct, sys, time
from pathlib import Path
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed")
import lab, prof
name = sys.argv[1]
d = lab.OUT / "out" / name
w = prof.Prof(str(d / "mac.dsk"))
base = prof.code_base(w, d / "mac.elf")
syms = prof.symbols(d / "mac.elf")
def where(pc):
    a = pc - base
    c = [s for s in syms if s[0] <= a < s[0] + max(s[1], 2)] or [s for s in syms if s[0] <= a][-1:]
    return f"{pc:06x} {c[-1][2]}+{a - c[-1][0]:#x}" if c else f"{pc:06x} ?"
def go(cap, wait=400):
    w._poke_bytes(w.mb_addr + 0x14, struct.pack(">IIII", 0, 0, 0, cap))
    w._poke_bytes(w.mb_addr + 0x10, struct.pack(">I", 0))
    w._poke_bytes(w.mb_addr + 0x0C, struct.pack(">I", 3))
    r = w._cmd(f"WAIT32 {w.mb_addr + 0x0C:X} 00000000 {wait}")
    if not r.startswith("@@ OK"):
        return r
    o = w._peek_bytes(w.mb_addr + 0x24, 0x20)
    mv, sc, dep, n, t, _ = struct.unpack(">IiIIII", o[:24])
    return [o[24:32].split(b"\0")[0].decode(), sc, dep, n], t
t0 = time.time()
bad = 0
for key, i, cap, lines, expected in lab.groups(lab.SPECIAL):
    if time.time() - t0 > 40 or bad > 6:
        break
    k = 0
    for line in lines:
        if line[0] == "+":
            w.play_move(line[1:]); continue
        if line[0] != "?":
            w.reset_snapshot(); w.new_game()
            if line[0] == "!": continue
            w.set_fen(line)
        r = go(cap, 4000 if cap > 5000 else 600)
        want = expected[k].split()[-4:]; k += 1
        if isinstance(r, str):
            print("STUCK", key, i, k, lines[0][:70], r)
            for _ in range(6):
                q = w._cmd("PC"); print("  ", q, where(int(q.split()[1], 16)) if len(q.split()) > 1 else ""); w._cmd("RUN 1")
            bad = 99; break
        if list(map(str, r[0])) != want:
            print("DIFF", key, i, k, lines[0][:70], r[0], want); bad += 1
            break
print("checked", f"{time.time() - t0:.0f}s", "bad", bad)
w.close()
