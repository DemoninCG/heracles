"""Read-only opportunity screen for a fast35 Max Plus profile and matching ELF.

Run with the sibling superoptimization checkout's Python, from Heracles:
  ../superoptimization/.venv/bin/python -B research_notes/superopt_transfer.py PROFILE ELF [FOLDED_ELF]
No code is installed. Straight-line spans inferred from executed addresses are
for pricing only: unobserved and indirect entries could invalidate any edit.
"""
from collections import Counter
import argparse
import json
from pathlib import Path
from statistics import geometric_mean, median
import subprocess
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1].parent / "superoptimization"
sys.path[:0] = [str(ROOT / "forge68"), str(ROOT)]
from forge68 import AsmError, decode, encode
from methods.era1 import accord, parley, regions
from methods.era1.spindle import agrees
from methods.heracles.flow import ALL, before, effect, pc_relative


def scores():
    for method in ("heracles", "peephole68", "accord68_exact", "atlas68", "treaty68"):
        path, = (ROOT / "scoreboard/official/open").glob(f"*-{method}-official.json")
        rows = json.loads(path.read_text())["benchmarks"]
        print(method, "speed GM / median, combined GM / median")
        real = [r for r in rows if "fixture" not in r["tags"]]
        expert = [r for r in real if "style:hand-expert" in r["tags"]]
        other = [r for r in expert if "domain:compression" not in r["tags"]]
        for tag, subset in (("nonfixture", real), ("expert", expert),
                            ("expert excluding compression", other)):
            stats = [f([r[k] for r in subset]) for k in ("s", "combined")
                     for f in (geometric_mean, median)]
            print(" ", tag, len(subset), *(round(x, 6) for x in stats))
        for r in rows:
            if r["benchmark"].startswith("heracles/"):
                print(" ", r["benchmark"], r["base_cycles"], r["cand_cycles"])


def code_section(elf):
    sections = subprocess.check_output(["readelf", "-SW", elf], text=True)
    line, = [s for s in sections.splitlines() if " .code00002 " in s]
    start, off, size = (int(x, 16) for x in line.split(".code00002 ")[1].split()[1:4])
    return start, elf.read_bytes()[off:off+size]


def load(profile, elf):
    raw = json.loads(profile.read_text())
    cnt, cyc = ({int(a, 16): v for a, v in raw[k].items()} for k in ("cnt", "cyc"))
    start, buf = code_section(elf)
    symbols = subprocess.check_output(["nm", "-Sn", elf], text=True)
    labels = set()
    sync = None
    for line in symbols.splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[-2] in ("t", "T"):
            labels.add(int(fields[0], 16))
            if fields[-1] == "n1_sync_regs":
                addr, length = (int(x, 16) for x in fields[:2])
                sync = range(addr, addr+length)
    code, ends = {}, {}
    for pc in sorted(cnt):
        if not start <= pc < start+len(buf):
            continue
        try:
            ins, end = decode(buf, pc-start, start)
        except AsmError:
            continue
        code[pc], ends[pc] = ins, start+end
        if effect(ins).control in ("branch", "jump", "call"):
            dst = ins.operands[-1]
            if dst.kind == "abs":
                labels.add(dst.value)
            elif dst.kind == "pcdisp":
                labels.add(pc + 2 + dst.value)
    runs = []
    last = None
    for pc, ins in code.items():
        e = effect(ins)
        if e.control != "none" or e.barrier or pc_relative(ins):
            last = None
            continue
        if last is None or pc in labels or ends[last] != pc or cnt[pc] != cnt[last]:
            runs.append([])
        runs[-1].append(pc)
        last = pc
    # Offer each observed run as a separate straight-line input. This says
    # nothing about the absence of computed jumps in the enclosing executable.
    p = SimpleNamespace(code=code, blocks=lambda: iter(runs), has_computed=False, live={})
    for run in runs:
        live = ALL
        for pc in reversed(run):
            p.live[pc] = live
            live = before((code[pc],), live)
    return p, cnt, cyc, raw["nodes"], sync


def check_fold(p, pcs, edits, folded, previous):
    """Check just the eight straight-line LEA folds in the b7064c7 pilot."""
    lo, hi = pcs
    span = [pc for pc in p.code if lo <= pc <= hi]
    original = tuple(p.code[pc] for pc in span)
    replacement = tuple(i for pc in span for i in edits.get(pc, (p.code[pc],)))
    start, buf = folded
    offset = lo - start - 4*previous
    encoded = b"".join(encode(i) for i in replacement)
    if buf[offset:offset+len(encoded)] != encoded:
        raise ValueError(f"Different linked replacement at {lo:#x}")
    if not agrees(original, replacement, ALL):
        raise ValueError(f"Local equivalence check failed at {lo:#x}")


def screen(p, cnt, cyc, nodes, sync, folded=None):
    total = sum(cyc.values())
    print(nodes, "nodes,", round(total/nodes, 2), "cycles/node")

    def show(label, clocks):
        print(f"{label:32s} {100*clocks/total:8.4f}% {clocks/nodes:9.3f} cycles/node")

    show("Decoded in CODE 2", sum(cyc[pc] for pc in p.code))
    for key, share in regions.shares(p, Counter(cyc)).items():
        show(key, total*share)
    hot = sorted((cyc[pc] for pc in p.code), reverse=True)
    budget = 0
    for i, c in enumerate(hot, 1):
        budget += c
        if budget >= 0.9*total:
            print(i, "executed CODE 2 addresses to cover 90% of total cycles")
            break
    for op in ("muls", "mulu", "dbf"):
        show(op, sum(cyc[a] for a, ins in p.code.items() if ins.mnemonic == op))
    if sync:
        inside = Counter()
        adds = Counter()
        for a, ins in p.code.items():
            if a not in sync:
                continue
            inside[ins.mnemonic] += cyc[a]
            if ins.mnemonic == "adda" and ins.size == "w" and ins.operands[1].reg == 3:
                adds[ins.operands[0].kind] += cnt[a]
        show("n1_sync_regs", inside.total())
        for op, c in inside.most_common(10):
            show("  "+op, c)
        print("ADDA.W to A3 per node:", {k: round(n/nodes, 4) for k, n in adds.items()})
    folds = Counter()
    for domain in ("reg", "addr"):
        n = rigid = 0
        savings, used = Counter(), set()
        for region in accord.regions(p, domain):
            n += 1
            fixed = parley.close([{(0, 0): row[0, 0]} for row in region.rows])
            if region.edits(p, fixed):
                rigid += 1
            plan = parley.close(region.rows)
            edits = region.edits(p, plan)
            if not edits or used.intersection(edits):
                continue
            used.update(edits)
            savings[region.pcs[0]] += -plan.ticks * cnt[region.pcs[0]]
            if (domain == "addr" and len(region.pcs) == 2
                    and all(p.code[a].mnemonic == "lea" for a in region.pcs)
                    and [p.code[a].operands[0].value for a in region.pcs] == [1024, 2048]):
                if folded:
                    check_fold(p, region.pcs, edits, folded, len(folds))
                folds[region.pcs[0]] = -plan.ticks * cnt[region.pcs[0]]
        print(domain, n, "regions,", rigid, "rigid wins,", len(savings), "soft wins; top PCs:",
              [(hex(a), round(c/nodes, 4)) for a, c in savings.most_common(5)])
        show("  estimated savings pre-link", savings.total())
    print("LEA sites:", [hex(a) for a in folds], "model cycles saved:", folds.total())
    if folded:
        if len(folds) != 8:
            raise ValueError("Expected eight folded sites in the pilot")
        print("All eight linked replacements matched and passed local normal-path checks.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("elf", type=Path)
    parser.add_argument("folded_elf", nargs="?", type=Path)
    args = parser.parse_args()
    scores()
    screen(*load(args.profile, args.elf),
           folded=code_section(args.folded_elf) if args.folded_elf else None)
