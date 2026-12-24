"""Instructions of [func+a, func+b] with counts and cycles per node: range.py PROF FUNC A B"""
import json, re, subprocess as sp, sys
d = json.load(open(sys.argv[1])); n = d["nodes"]
OBJ = "/home/corban/superoptimization/.toolchain/retro68/bin/m68k-apple-macos-objdump"
S = {l.split()[2]: int(l.split()[0], 16) for l in sp.check_output(["nm", "-n", d["elf"]], text=True).splitlines() if len(l.split()) == 3}
f = S[sys.argv[2]]; a, b = f + int(sys.argv[3], 16), f + int(sys.argv[4], 16)
cnt = {int(k, 16): v / n for k, v in d["cnt"].items()}; cyc = {int(k, 16): v / n for k, v in d["cyc"].items()}
tot = 0
for l in sp.check_output([OBJ, "-d", "--no-show-raw-insn", f"--start-address={a}", f"--stop-address={b}", d["elf"]], text=True).splitlines():
    m = re.match(r"^\s*([0-9a-f]+):\s+(.*)$", l)
    if m:
        p = int(m.group(1), 16); tot += cyc.get(p, 0)
        print(f"{cnt.get(p,0):8.4f} {cyc.get(p,0):6.2f} {cyc.get(p,0)/max(cnt.get(p,0),1e-9):5.0f}  +{p-f:4x}  {m.group(2)}")
print("total", round(tot, 1))
