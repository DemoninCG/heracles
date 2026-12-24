"""A wider linked-code experiment: keep effects opaque, prove a deletion.

Only pure data-register operations can be removed. All other lifted
events are locked: replay demands every Dn input (also indexed EAs),
in original order, at the event. Therefore memory, address registers and
X evolve identically. There is no alias, RAM purity or dead-out assumption.
As in sweep.py these are local certificates, not executable patches.
"""
from collections import Counter
from dataclasses import dataclass
import re
import resource
import time

from lab_next import OUT, PLAYER, WIDE, directory, init, save
from sweep import dump

RADII = (1, 2, 4, 8, 16, 32)


@dataclass(frozen=True)
class Node:
    pc: int
    text: str
    op: str
    width: int
    dst: int
    src: object
    pure: bool
    reads: tuple


def decode(pc, text):
    op, _, args = text.partition(" ")
    if not args or "%sr" in args or "%ccr" in args or "%usp" in args:
        return None
    args = args.strip()
    touched = tuple(int(x) for x in re.findall(r"%d(\d)", args))
    last = re.search(r"(?:^|,)%d(\d)$", args)
    dst = int(last[1]) if last else -1
    if op in ("lea", "pea", "moveaw", "moveal", "addaw", "addal", "subaw", "subal") or (
            re.fullmatch("(add|sub)q[wl]", op) and re.search(r",%(a\d|fp|sp)$", args)):
        return Node(pc, text, "addr", 0, -1, None, False, touched)
    if op == "swap" and dst >= 0:
        return Node(pc, text, op, 4, dst, dst, True, ())
    if op[-1] not in "bwlq":
        return None
    width = dict(b=1, w=2, l=4, q=4)[op[-1]]
    kind = op[:-1]
    if kind in ("clr", "ext", "tst") and dst >= 0:
        return Node(pc, text, kind, width, -1 if kind == "tst" else dst, dst, True, ())
    if kind == "move":
        source = args.split(",")[0]
        if re.fullmatch(r"%d\d", source):
            src = int(source[-1])
        elif re.fullmatch(r"#-?\d+", source):
            src = tuple((int(source[1:]) % (1 << (8*width))).to_bytes(width, "big"))
        else:
            src = None
        pure = dst >= 0 and src is not None
        # Memory -> register overwrites the destination but may read
        # the old register in the indexed EA. Only drop the last token.
        reads = () if pure else touched[:-1] if dst >= 0 else touched
        return Node(pc, text, kind, width, dst, src, pure, reads)
    if kind in ("cmp", "cmpi", "cmpa", "tst"):
        return Node(pc, text, "flags", width, -1, None, False, touched)
    if kind in ("add", "addi", "addq", "sub", "subi", "subq", "neg", "clr", "and", "andi", "or",
                "ori", "eor", "eori", "asr", "asl", "lsr", "lsl", "ror", "rol", "not", "muls", "mulu"):
        # This alphabet never *reads* CCR. In particular exclude ADDX,
        # SUBX, ROX*, NEGX, Scc and all conditionals.
        if kind.startswith("mul"):
            width = 4
        return Node(pc, text, "fixed", width, dst, None, False, touched)
    return None


ENTRY = (tuple(tuple((r, j) for j in range(4)) for r in range(8)), tuple("NZVC"))


def step(state, node):
    regs, flags = state
    w, a, d = node.width, node.src, node.dst
    if node.op == "addr":
        return state
    fresh = tuple(("read", node.pc, j) for j in range(w))
    if node.op in ("fixed", "flags"):
        data = fresh
        flags = ("opaque", node.pc)
    else:
        data = regs[a][-w:] if isinstance(a, int) else a or fresh
        if node.op == "swap":
            data = data[2:]+data[:2]
        elif node.op == "ext":
            data = (("sign", data[w//2]),)*(w//2)+data[w//2:]
        elif node.op == "clr":
            data = (0,)*w
        # N sees just the first byte. Z ignores bytes known to be zero.
        flags = (data[0], tuple(x for x in data if x != 0), 0, 0)
    if d >= 0:
        regs = regs[:d]+(regs[d][:-w]+data,)+regs[d+1:]
    return regs, flags


def prove(seq, cut, radius):
    start = max(0, cut-radius)
    original = ENTRY
    for node in seq[start:cut]:
        original = step(original, node)
    new = original
    original = step(original, seq[cut])
    for j in range(cut, min(len(seq), cut+radius+1)):
        if j != cut:
            node = seq[j]
            if any(new[0][r] != original[0][r] for r in node.reads):
                return None
            original, new = step(original, node), step(new, node)
        if original == new:
            return start, j+1
    return None


def scan(folder):
    data, entries = dump(folder)
    start = time.process_time_ns()
    segments, current = [], []
    functions, barriers = set(), Counter()
    prior = None
    for pc, func, text in data:
        functions.add(func)
        node = decode(pc, text)
        if not node or pc in entries or func != prior:
            current = []
        if not node:
            barriers[text.split()[0]] += 1
        else:
            if not current:
                segments.append((func, current))
            current.append(node)
        prior = func
    found, attempts, candidates = [], 0, 0
    seen = set()
    for func, seq in segments:
        for i, node in enumerate(seq):
            if not node.pure:
                continue
            candidates += 1
            seen.add(func)
            for k in RADII:
                attempts += 1
                span = prove(seq, i, k)
                if span:
                    lo, hi = span
                    while lo < i and prove(seq[lo+1:hi], i-lo-1, k):
                        lo += 1
                    found.append(dict(pc=node.pc, symbol=func, radius=k, drop=i-lo,
                                      program=[[n.pc, n.text] for n in seq[lo:hi]]))
                    break
                if i-k <= 0 and i+k >= len(seq)-1:
                    break
    lifted = sum(len(s) for _, s in segments)
    assert len(data) == sum(barriers.values())+lifted
    return dict(symbols=len(functions), tested_symbols=len(seen), decoded=len(data), lifted=lifted,
                barriers=barriers.most_common(10), segments=len(segments), longest=max(len(s) for _, s in segments),
                candidates=candidates, attempts=attempts, found=found,
                by_radius=[sum(f["radius"] <= k for f in found) for k in RADII],
                cpu_ns=time.process_time_ns()-start, rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def audit(row):
    assert len({r["pc"] for r in row["found"]}) == len(row["found"])
    for x in row["found"]:
        seq = [decode(pc, text) for pc, text in x["program"]]
        assert seq[x["drop"]].pc == x["pc"] and seq[x["drop"]].pure
        assert prove(seq, x["drop"], x["radius"]) == (0, len(seq))
    assert row["by_radius"] == [sum(x["radius"] <= k for x in row["found"]) for k in RADII]
    # A stored value and an index cannot change even if the register
    # will be redefined before the end. A word write leaves two bytes.
    for middle in ("movew %d0,%a1@", "moveb %a0@(0,%d0:w),%d1", "movew #2,%d0"):
        seq = [decode(i, op) for i, op in enumerate(("moveq #0,%d0", middle, "tstl %d1"))]
        assert not prove(seq, 0, 2)
    assert not decode(0, "addxw %d0,%d1")
    assert not decode(0, "bnew 56b0 <target>")


if __name__ == "__main__":
    init()
    results = {}
    for name in (WIDE, PLAYER):
        r = results[name] = scan(directory(name, "control"))
        audit(r)
        print(name, {k: v for k, v in r.items() if k != "found"})
    save(OUT/"context.json", results)
