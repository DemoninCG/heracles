"""Profile of mac/core68k.S by source line.  src.py PROF.json [regions|LABEL [LABEL2]] [--min CYC]
Assembles the core with a listing and maps the exact per-address counts of a profile onto it."""
import json, re, subprocess as sp, sys
from pathlib import Path
W = Path("/home/corban/heracles/heracles/build/fast35/work/heracles"); O = Path("/home/corban/heracles/heracles/build/fast35/scratch/asm")
args = [a for a in sys.argv[1:] if not a.startswith("--")]
mn = float(next((a[6:] for a in sys.argv if a.startswith("--min=")), 0))
d = json.loads(Path(args[0]).read_text())
src = Path(next((a[6:] for a in sys.argv if a.startswith("--src=")), W / "mac/core68k.S"))
sp.run(["podman", "run", "--rm", "--network", "none", "-v", f"{W}:/src:ro,Z", "-v", f"{O}:/out:Z", "ghcr.io/autc04/retro68", "bash", "-c",
        "B=/Retro68-build/toolchain/bin/m68k-apple-macos; $B-gcc -m68000 -Wa,-alm=/out/core.lst -Wa,--listing-lhs-width=4 -Wa,--listing-cont-lines=0 -c /src/mac/core68k.S -o /out/core.o 2>/dev/null; $B-nm -n /out/core.o > /out/core.nm"], check=True)
nm = {l.split()[2]: int(l.split()[0], 16) for l in (O / "core.nm").read_text().splitlines() if len(l.split()) == 3}
elf = {}
for l in sp.check_output(["nm", d["elf"]], text=True).splitlines():
    f = l.split()
    if len(f) == 3: elf.setdefault(f[2], int(f[0], 16))
off = {elf[k] - nm[k] for k in ("zab", "zq1", "make", "take_back", "tryq") if k in nm and k in elf}
assert len(off) == 1, off
off = off.pop(); n = d["nodes"]
cnt = {int(a, 16) - off: v / n for a, v in d["cnt"].items()}; cyc = {int(a, 16) - off: v / n for a, v in d["cyc"].items()}
rows = []; lab = "?"
for l in (O / "core.lst").read_text(errors="replace").splitlines():
    m = re.match(r"\s*(\d+)\s(?:([0-9a-f]{4,})\s([0-9A-F ]+?))?\s*(>*)\s*\t(.*)$", l) or re.match(r"\s*(\d+)\s+(?:([0-9a-f]{4,})\s([0-9A-F ]+?))?\s{2,}(>*)\s*(.*)$", l)
    if not m: continue
    ln, a, hx, mac, t = m.groups()
    g = re.match(r"\s*([.\w$]+):", t)
    rows.append((int(ln), int(a, 16) if a else None, mac, t.rstrip()))
# regions: consecutive labels
reg = []; cur = None
seen = set()
for ln, a, mac, t in rows:
    g = re.match(r"\s*([.A-Za-z_][\w.$]*):", t)
    if g: cur = g.group(1); reg.append([cur, ln, 0, 0, None])
    if a is not None and a not in seen and reg:
        seen.add(a); c = cyc.get(a, 0)
        if reg[-1][4] is None: reg[-1][4] = cnt.get(a, 0)
        reg[-1][2] += c; reg[-1][3] += 1
if len(args) == 1 or args[1] == "regions":
    tot = sum(r[2] for r in reg); print(f"core: {tot:.0f} cycles/node")
    for r in sorted(reg, key=lambda r: -r[2])[:int(args[2]) if len(args) > 2 else 70]:
        print(f"{r[2]:8.1f} cyc/node  {r[4] or 0:7.4f} entries  line {r[1]:5d}  {r[0]}")
else:
    on = False; seen = set(); tot = 0
    for ln, a, mac, t in rows:
        g = re.match(r"\s*([.A-Za-z_][\w.$]*):", t)
        if g and g.group(1) == args[1]: on = True
        elif g and on and len(args) > 2 and g.group(1) == args[2]: break
        elif g and on and len(args) == 2 and not g.group(1)[0].isdigit(): break
        if not on: continue
        if a is None or a in seen:
            if g and mn == 0 or g: print(f"{'':25s}{ln:5d} {t}")
            continue
        seen.add(a); c = cyc.get(a, 0); tot += c
        if c >= mn: print(f"{cnt.get(a, 0):8.4f} {c:7.2f}  {a:5x} {ln:5d} {mac}{t}")
    print(f"total {tot:.1f} cycles/node")
