"""P8: generate private entries from the linked argument-consumer map.

The accepted instruction shapes are deliberately narrow. Match all stack
reads against the original source, including unobserved exits, before any
rewrite. D2 is volatile in Retro68 C, but preserved by all selected kernels.
"""
import hashlib
import itertools
import re
import sys
import tempfile
from pathlib import Path

import mine
from mine import HERE, OUT, PLAYER, digest, guarded, load, save
from arena import extract
import restore_regions as stage
import z3 as z

VOLATILE = ("d0", "d1", "a0", "a1")
STACK = re.compile(r"(?<!\w)(\d+)\(%sp\)")
PREFIX = "p8_regs_"
WRAP = "p8_call_"


def parent(p, root):
    return extract(p, "local", root) if p == PLAYER else stage.extract(p, "lean", root)


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def bounds(text, names):
    a = text.index("\n"+names[0]+":\n")+1
    b = text.index("\t.size\t"+names[-1]+",", a)
    return a, b


def clean(line):
    return re.sub(r"\s+", " ", line.split("|")[0].strip()).replace(", ", ",")


def assignments(info):
    """Enumerate physical volatile registers and price first-copy cancellation."""
    choices = []
    for ty, _ in info["args"]:
        choices.append(("a0", "a1") if "*" in ty else ("d0", "d1"))
    possible = []
    for regs in itertools.product(*choices):
        if len(set(regs)) != len(regs):
            continue
        seen, avoided = set(), 0
        for r in info["callee"]["reads"]:
            i = r["slot"]
            if i in seen:
                continue
            seen.add(i)
            if r["ins"].startswith("move") and r["ins"].endswith(",%"+regs[i]):
                avoided += 1
        possible.append(dict(regs=list(regs), copies_avoided=avoided))
    return sorted(possible, key=lambda r: (-r["copies_avoided"], r["regs"]))


def match_reads(lines, info):
    """Admit only 32-bit pointers and scalars consumed in the low word."""
    hits = iter(info["callee"]["reads"])
    mapping = {}
    for pos, ins in enumerate(lines):
        m = STACK.search(ins)
        if not m or int(m[1]) < 4 or ins.startswith("lea "):
            continue
        row = next(hits)
        off, i = int(m[1]), row["slot"]
        op = ins.split()[0]
        dest = ins.split(",")[-1]
        assert f"%sp@({off})" in row["ins"] and row["ins"].endswith(
            dest if dest.startswith("%") else f"%sp@({off})"), (ins, row)
        ty, size = info["args"][i]
        length = {"b": 1, "w": 2, "l": 4}[op[-1]]
        assert 0 <= row["offset"] <= size-length
        base = 4+sum(n for _, n in info["args"][:i])
        assert off-base-row["offset"] in (0, info["callee"]["frame"])
        assert ("*" in ty and length == 4) or (length <= 2 and row["offset"] >= size-2)
        mapping[pos] = (i, row["offset"], length)
    assert next(hits, None) is None
    return mapping


def predicate(lines, pos, move):
    """Find a preserved register with dead middle bits around a live word."""
    assert lines[pos] == "tst.w 56(%sp)" and lines[pos+1].startswith("bne.s ")
    assert lines[pos+2].startswith("move.w ")
    dest = lines[pos+1].split()[1]+":"
    target = lines.index(dest)
    assert lines[target+1] == "bsr.w .l1_scan"
    assert lines[lines.index(".l1_scan:")+1] == "tst.b %d1"
    for reg in ("%d3", "%d4", "%d5", "%d6", "%d7"):
        if lines[move] != "move.w 48(%sp),"+reg:
            continue
        definitions, reads = [], []
        for j, op in enumerate(lines):
            if reg not in op or op.startswith("movem.l "):
                continue
            if j < move:
                assert op in ("moveq #-1,"+reg, "moveq #0,"+reg)
                definitions.append(op)
            elif j != move:
                # All uses including out-of-line capture, promotion, castle,
                # rollback and the private scanner must ignore bits 16..30.
                if op == "tst.l "+reg:
                    assert lines[j+1].startswith("bmi.s ") and lines[j+2].startswith("moveq ")
                    taken = lines.index(lines[j+1].split()[1]+":")
                    assert lines[taken+1].startswith("lea ") and lines[taken+2].startswith("moveq ")
                else:
                    assert re.fullmatch(r"(?:move\.[bw] "+reg+r",.+|tst\.[bw] "+reg+
                                        r"|btst #(?:[0-9]|1[0-5]),"+reg+r")", op), op
                reads.append(op)
        assert len(definitions) == 2 and "tst.l "+reg in reads
        assert set(op for op in lines if op.startswith("jsr ")) == {"jsr make_move_castle", "jsr make_move_promo"}
        assert lines[move-2].startswith("lea ") and lines[move-1].startswith("lea ")
        return reg, reads
    raise ValueError("no carrier")


def prove():
    """Algebra at the shared cut, independent of register assignment."""
    m, chk, mode = z.BitVecs("m chk mode", 16)
    search = z.Bool("search")
    seed = z.If(search, z.BitVecVal(0xffffffff, 32), z.BitVecVal(0, 32))
    # SNE updates only the bottom byte. SWAP; MOVE.W m,... follows.
    val = z.Concat(z.Extract(15, 8, seed), z.If(chk != 0, z.BitVecVal(255, 8), z.BitVecVal(0, 8)), m)
    hi = z.ZeroExt(8, z.Extract(15, 8, m))
    lo = z.ZeroExt(8, z.Extract(7, 0, m))
    for unequal in ((z.Extract(16, 16, val) == 1) != (chk != 0), (val < 0) != search,
                    z.Extract(15, 0, val) != m, (m & 119) != (lo & 119),
                    (hi & 119) != (z.LShR(m, 8) & 119), (z.SignExt(16, mode) == 2) != (mode == 2)):
        solver = z.SolverFor("QF_BV")
        solver.set(timeout=5000)
        solver.add(unequal)
        assert solver.check() == z.unsat
    return 6


def adapt(body, key, info, stack):
    """Substitute, sink or transport each argument at its real uses."""
    options = assignments(info)
    regs = ["%"+r for r in options[0]["regs"]]
    src = body.splitlines(True)
    keep = [(j, clean(s)) for j, s in enumerate(src) if clean(s)]
    ids, lines = zip(*keep)
    reads = match_reads(lines, info)
    changes, inserts = {}, {}
    late = [j for j in reads if lines[j].startswith("tst.w ")]
    assert not stack or len(late) == 1
    proof = {}
    if late:
        pos, = late
        move, = [j for j, (_, _, n) in reads.items() if n == 2 and lines[j].startswith("move.w ")]
        carrier, uses = predicate(lines, pos, move)
        proof.update(carrier=carrier, uses=uses)
        assert lines[move+1] == f"move.w {carrier},(%a4)"
        assert lines[move+2:move+8] == ("moveq #0,%d2", "move.b 49(%sp),%d2",
                                      "moveq #0,%d3", "move.b 48(%sp),%d3",
                                      "and.w #0x77,%d2", "and.w #0x77,%d3")
        if stack:
            changes[pos] = [lines[pos]]
            changes[move+3] = ["move.b "+carrier+",%d2"]
            changes[move+5] = ["move.b (%a4),%d3"]
        else:
            r = regs[reads[pos][0]]
            # At this join D4 is the entry discriminator, not yet the move.
            inserts[lines.index(".mm_entry:")] = ["tst.w "+r, "sne "+carrier, "swap "+carrier]
            changes[pos] = ["btst #16,"+carrier]
            changes[move+2] = ["moveq #119,%d2", "and.w "+carrier+",%d2",
                               "moveq #119,%d3", "and.b (%a4),%d3"]
            for j in range(move+3, move+8):
                changes[j] = []
    # Generator-style returns: address cursor consumed twice; a late
    # word compare. Find saved An registers unused up to the final call.
    compares = [j for j in reads if lines[j].startswith("cmp.w ")]
    if compares:
        last, = compares
        assert lines[last] == "cmp.w #2,58(%sp)" and lines[last+1].startswith("bne.s ")
        assert lines[1] == "movem.l %d2-%d7/%a2-%a6,-(%sp)"
        assert lines.count("movem.l (%sp)+,%d2-%d7/%a2-%a6") == 1
        assert not any(op.startswith(("bsr", "jsr", "jmp")) for op in lines[:last])
        free = [f"%a{i}" for i in range(2, 7) if not any(f"%a{i}" in s for s in lines[2:last+1])]
        assert len(free) >= 2
        pair, = [[j for j in reads if reads[j][0] == i] for i in range(len(regs))
                 if sum(v[0] == i for v in reads.values()) == 2]
        first, again = pair
        assert lines[first] == lines[again] == "move.l 52(%sp),%a0"
        assert regs[reads[first][0]] == "%a0"
        inserts[1] = ["move.l %a0,"+free[0], "move.w "+regs[reads[last][0]]+","+free[1]]
        changes[again] = ["move.l "+free[0]+",%a0"]
        changes[last] = ["cmpa.w #2,"+free[1]]
        proof.update(available=free)
    for j, (i, offset, width) in reads.items():
        if j in changes:
            continue
        op = lines[j]
        assert op.startswith(("move.", "add.w ")) and width > 1
        reg = regs[i]
        # A volatile register must reach the consumer. In the accepted
        # small prefix grammar no definition, callback or loop intervenes.
        assert not any(reg in x or x.startswith(("jsr", "bsr", "db")) for x in lines[:j]), (reg, j)
        result = STACK.sub(reg, op)
        if result == f"move.l {reg},{reg}" or result == f"move.w {reg},{reg}":
            if reg.startswith("%d"):
                assert lines[j+1].startswith("btst ") and lines[j+2].startswith("beq.")
            changes[j] = []
        else:
            changes[j] = [result]
    public, offset = [], 4
    for i, ((ty, n), r) in enumerate(zip(info["args"], regs)):
        if not stack or i != reads[late[0]][0]:
            if "*" in ty:
                public.append(f"move.l {offset}(%sp),{r}")
            else:
                public.append(f"move.w {offset+n-2}(%sp),{r}")
        offset += n
    for name in info["callee"]["via"]:
        j = lines.index(name+":")
        inserts[j] = public+([f".globl {PREFIX}{key}", PREFIX+key+":"] if name == key else [])
    for j in set(changes) | set(inserts):
        original = src[ids[j]]
        def asm(ops):
            return "".join(("" if op.endswith(":") else "\t")+op+"\n" for op in ops)
        src[ids[j]] = (asm(changes[j]) if j in changes else original)+asm(inserts.get(j, []))
    assert not stack or offset == 18 and regs[reads[late[0]][0]] == "%d1"
    return "".join(src), dict(options=options, proof=proof, stack=stack, arguments=public,
                              original=sha(body), rewritten=sha("".join(src)))


def call(name, row):
    if row["stack"]:
        return ["move.w %d1,-(%sp)", "lea -12(%sp),%sp", "jsr "+PREFIX+name, "lea 14(%sp),%sp"]
    return ["jsr "+PREFIX+name]


def wrapper(name, info, row):
    regs = row["options"][0]["regs"]
    assert info["result"] in ("int", "void")
    args = ", ".join(ty+" x"+str(i) for i, (ty, _) in enumerate(info["args"]))
    lines = [f'static __inline__ __attribute__((always_inline)) {info["result"]} {WRAP}{name}({args})',
             "{", '    register int result __asm__("d0");']
    outputs, inputs = ['"=d"(result)'], []
    for i, r in enumerate(regs):
        if r == "d0":
            inputs.append(f'"0"((uint16_t)x{i})')
            continue
        ty = info["args"][i][0] if r[0] == "a" else "uint16_t"
        lines.append(f'    register {ty} r{i} __asm__("{r}") = x{i};')
        outputs.append(f'"+{r[0]}"(r{i})')
    clobbers = ["cc", "memory", *(x for x in VOLATILE[1:] if x not in regs)]
    asm = "\\n\\t".join(call(name, row)).replace("%", "%%")
    lines.extend([f'    __asm__ volatile ("{asm}"', "        : "+", ".join(outputs),
                  "        : "+", ".join(inputs), "        : "+", ".join('"'+v+'"' for v in clobbers)+");"])
    if info["result"] == "int":
        lines.append("    return result;")
    lines.append("}")
    return "\n".join(lines)


def install(src, route, names, stack=False):
    hot, search = src/"mac/m68k_hot.S", src/"engine/search.c"
    text = hot.read_text()
    c = search.read_text().splitlines(True)
    wrappers, alias, report = [], [], {}
    for name in names:
        info = route["choices"][name]
        assert not info["problems"]
        a, b = bounds(text, info["callee"]["via"])
        new, row = adapt(text[a:b], name, info, stack)
        text = text[:a]+new+text[b:]
        wrappers.append(wrapper(name, info, row))
        alias.append(f"#define {WRAP}{name} {name}")
        callers = []
        for j in info["source"]["search.c"]:
            old = c[j-1]
            callers.append(old.strip())
            c[j-1], n = re.subn(r"\b"+name+r"\(", WRAP+name+"(", old)
            assert n == 1
        report[name] = dict(row, callers=callers)
    anchor = c.index("#include <string.h>\n")
    c.insert(anchor+1, "\n#ifdef __m68k__\n"+"\n".join(wrappers)+"\n#else\n"+"\n".join(alias)+"\n#endif\n")
    hot.write_text(text)
    search.write_text("".join(c))
    return report


def design(route, prices):
    gross = {r["site"]: r["clocks"] for r in prices["engine"]}
    rank = route["rank"]
    def shared(k):
        return sum(gross[n] for n in route["choices"][k]["callee"]["via"])
    orders = dict(estimate=rank, symbol=sorted(rank, key=lambda k: (-gross[k], k)),
                  shared=sorted(rank, key=lambda k: (-shared(k), k)))
    selected = list(dict.fromkeys(k for v in orders.values() for k in v[:3]))
    arms = {k: [k] for k in selected}
    arms.update(glue=rank[:1], two=rank[:2], three=rank[:3])
    assert len(arms) == 7
    return orders, arms


def synthesize():
    assert digest(stage.RECORDS/"hashes.json") == stage.HASH
    profile, prices = [stage.RECORDS/(PLAYER+"-"+s) for s in ("pc.json.gz", "economy.json")]
    assert all(digest(f) == load(stage.RECORDS/"hashes.json")[f.name] for f in (profile, prices))
    route = mine.route(PLAYER, profile)
    assert load(OUT/"routing.json") == route
    order, arms = design(route, load(prices))
    result = dict(order=order, arms=arms, algebra=prove(), routing=digest(OUT/"routing.json"), reports={})
    for key, names in arms.items():
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            src, _ = parent(PLAYER, Path(tmp)/"src")
            report = install(src, route, names, key == "glue")
            result["reports"][key] = report
            print(key, [(k, v["options"][0]) for k, v in report.items()])
    return result


if __name__ == "__main__":
    guarded()
    assert not sys.argv[1:]
    r = synthesize()
    print(r["order"])
    save(OUT/"design.json", r)
