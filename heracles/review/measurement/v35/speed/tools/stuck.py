"""stuck.py NAME SUITE GROUP CAP: run one search and show where the guest is stuck."""
import struct, sys
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed")
import lab, prof
name, suite, grp, cap = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
d = lab.OUT / "out" / name
w = prof.Prof(str(d / "mac.dsk")); base = prof.code_base(w, d / "mac.elf"); syms = prof.symbols(d / "mac.elf")
def where(pc):
    a = pc - base; c = [s for s in syms if s[0] <= a < s[0] + max(s[1], 2)] or [s for s in syms if s[0] <= a][-1:]
    return f"{pc:06x} {c[-1][2]}+{a - c[-1][0]:#x}" if c else f"{pc:06x} ?"
g, = [x for x in lab.groups([suite]) if x[1] == grp]
for l in g[3]:
    if l[0] == "+": w.play_move(l[1:]); continue
    if l[0] != "?":
        w.reset_snapshot(); w.new_game()
        if l[0] == "!": continue
        w.set_fen(l)
    w._poke_bytes(w.mb_addr + 0x14, struct.pack(">IIII", 0, 0, 0, cap)); w._poke_bytes(w.mb_addr + 0x10, struct.pack(">I", 0)); w._poke_bytes(w.mb_addr + 0x0C, struct.pack(">I", 3))
    r = w._cmd(f"WAIT32 {w.mb_addr + 0x0C:X} 00000000 4000"); print(r)
    if r.startswith("@@ OK"): continue
    for k in range(12):
        w._cmd("RUN 1"); q = w._cmd("PC"); print(q[:60], where(int(q.split()[1], 16)))
    break
