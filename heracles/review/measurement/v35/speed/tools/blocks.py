"""Cycles of a function by basic block or by 'variant': blocks.py PROF FUNC NEXTFUNC"""
import json, re, subprocess as sp, sys
d = json.load(open(sys.argv[1])); n = d["nodes"]
OBJ = "/home/corban/superoptimization/.toolchain/retro68/bin/m68k-apple-macos-objdump"
S = {l.split()[2]: int(l.split()[0], 16) for l in sp.check_output(["nm", "-n", d["elf"]], text=True).splitlines() if len(l.split()) == 3}
a, b = S[sys.argv[2]], S[sys.argv[3]]
cnt = {int(k, 16): v / n for k, v in d["cnt"].items()}; cyc = {int(k, 16): v / n for k, v in d["cyc"].items()}
dis = sp.check_output([OBJ, "-d", "--no-show-raw-insn", f"--start-address={a}", f"--stop-address={b}", d["elf"]], text=True)
rows = [(int(m.group(1), 16), m.group(2), m.group(3)) for l in dis.splitlines() if (m := re.match(r"^\s*([0-9a-f]+):\s+(\S+)\s*(.*)$", l))]
# variants: split at each 'moveml %a0@+,%d0-%d5' group start following an rts/bra
seg = []; cur = None; prev = "rts"
for p, o, x in rows:
    if cur is None or prev in ("rts", "braw", "bras", "bra"):
        cur = [p, 0, 0, {}, p]; seg.append(cur)
    cur[1] += cyc.get(p, 0); cur[2] = max(cur[2], cnt.get(p, 0)); cur[3][o] = cur[3].get(o, 0) + cyc.get(p, 0); cur[4] = p
    prev = o
print("total", sum(s[1] for s in seg))
for s in sorted(seg, key=lambda s: -s[1])[:22]:
    top = sorted(s[3].items(), key=lambda t: -t[1])[:7]
    print(f"+{s[0]-a:5x}..{s[4]-a:5x} max count {s[2]:.4f} cycles {s[1]:7.1f}  per entry {s[1]/max(s[2],1e-9):7.0f}  " + " ".join(f"{k}={v:.0f}" for k, v in top))
