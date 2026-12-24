"""Private interpreter oracles. Price only players whose linked bodies match."""
from contextlib import closing
from pathlib import Path
import re
import sys

import lower_ports as lower
from mine import HERE, OUT, PLAYER, WIDE, base, digest, lab, load, save
from arena import checks, edit, gates
from observe import P3
sys.path.insert(0, str(HERE.parent/"lasso"))
from guest_lasso import CASES
from decide import EXTRA
from cascade import CASE, FEN

LASSO = HERE.parent/"lasso"
MAKE = ("unmake_move", "make_move_search", "make_move_fast")
SEE = ("see_ge",)
GEN = ("n1_gen", "movegen_tactical_q", "n1_score")


def arm(k):
    return "p1-P8-"+k


def folder(p, k):
    return lab.directory(p, arm(k))


def fixed(path, data):
    if not path.exists():
        save(path, data)
    assert load(path) == data
    return data


def init():
    lab.OUT = lab.disks.OUT = gates.OUT = OUT
    lab.sources = lambda p, _, path: lower.parent(p, path)
    lab.init()
    for p in (PLAYER, WIDE):
        d = lab.directory(p, "control")
        d.mkdir(exist_ok=True)
        fixed(d/"screen.json", base(p)[1])


def installer(key):
    design, route = [load(OUT/(n+".json")) for n in ("design", "routing")]
    assert design["routing"] == digest(OUT/"routing.json")
    def transform(src):
        r = lower.install(src, route, design["arms"][key], key == "glue")
        assert r == design["reports"][key]
    return transform


def duplicate(text, names):
    """Keep all branches within the old make/undo group, including rollback."""
    group = "\n\t.text\n\t.align 2\n"
    for first, last in ((MAKE[0], MAKE[-1]), (SEE[0], SEE[0])):
        if first not in names:
            continue
        start = text.index("\t.globl\t"+first+"\n")
        finish = text.index("\n", text.index("\t.size\t"+last+",", start))
        group += text[start:finish]+"\n"
    for name in names:
        group = re.sub(r"\b"+name+r"\b", "original_"+name, group)
    labels = set(re.findall(r"^(\.\w+):", group, re.M))
    return re.sub(r"\.\w+", lambda m: ".p8old"+m[0][1:] if m[0] in labels else m[0], group)


def canary(key, names):
    """Forward a C call into the private ABI, poisoning preserved registers.
    Also hit the public stack entries through the original Lasso trampolines."""
    abi = (LASSO/"abi.S").read_text()
    result, declarations = [], []
    if set(names) & set(MAKE):
        result.append(abi)
    else:
        result.append("\n\t.text\n\t.align 2\n"+abi[abi.index(".abi_check:"):])
    route = load(OUT/"routing.json")["choices"]
    for name, port in load(OUT/"design.json")["reports"][key].items():
        args = ", ".join(t for t, _ in route[name]["args"])
        declarations.append(f"extern int dirty_{name}({args});")
        ops = [f".globl dirty_{name}", f"dirty_{name}:",
               "movem.l %d2-%d7/%a2-%a6,-(%sp)", "movem.l .abi_pattern(%pc),%d2-%d7/%a2-%a4",
               "move.l #0xee51beef,%d0", "move.l #0x8e51cafe,%d1"]
        for op in port["arguments"]:
            ops.append(lower.STACK.sub(lambda m: str(44+int(m[1]))+"(%sp)", op))
        if port["stack"]:
            ops.append("move.w 60(%sp),%d1")
        ops.extend(lower.call(name, port))
        if route[name]["result"] == "void":
            ops.append("moveq #0,%d0")
        ops.append("bra.w .abi_check")
        result.append("\n\t"+"\n\t".join(ops)+"\n")
    return "".join(result), "\n".join(declarations)+"\n"


def make_test(names):
    old = (LASSO/"compare.c").read_text()
    old = old.replace("extern int original_is_square_attacked(const Board *, int, int);", """
extern int abi_search(Board *, HMove, Undo *, int);
extern int abi_fast(Board *, HMove, Undo *, int);
extern int abi_undo(Board *, const Undo *);""")
    old = old[:old.index("    for (int i=0; i<128;")] + old[old.index("    for (int mode=0;"):]
    old = old.replace("mode<3", "mode<5").replace("mode == 0 ? ply", "mode < 3 ? ply")
    old = old.replace("if (!mode)", "if (mode < 3)")
    old = old.replace("if (mode == 1)", "if (mode == 1 || mode == 4)")
    old = old.replace("a = make_move_fast(b, m, &u, 1);", "a = abi_fast(b, m, &u, mode == 1 ? chk : 256);")
    old = old.replace("r = original_make_move_fast(c, m, &v, 1);",
                      "r = original_make_move_fast(c, m, &v, mode == 1 ? chk : 256);")
    old = old.replace("int force = mode == 2 ? 1 : chk;", "int force = mode == 3 ? 256 : chk;")
    old = old.replace("a = make_move_search(b, m, &u, force);", """
            a = mode == 2 ? abi_search(b, m, &u, force) :
                mode == 3 ? p8_call_make_move_search(b, m, &u, force) :
                dirty_make_move_search(b, m, &u, force);""")
    undo = ("mode == 0 ? dirty_unmake_move(b, &u) : abi_undo(b, &u)"
            if MAKE[0] in names else "abi_undo(b, &u)")
    old = old.replace("        unmake_move(b, &u);", "        if ("+undo+") return 0;")
    cascade = CASE.replace("check_lasso(", "p8_sequence(").replace("= make_move_search(", "= p8_call_make_move_search(")
    return cascade+old.replace("check_lasso(", "p8_moves(")


def diagnostic(src, key):
    names = load(OUT/"design.json")["arms"][key]
    hot = src/"mac/m68k_hot.S"
    old = duplicate(hot.read_text(), symbols(key))
    installer(key)(src)
    asm, declare = canary(key, names)
    hot.write_text(hot.read_text()+old+asm)
    checks.test_disk(src, "entries")
    initial = (checks.HERE/"entries.c").read_text()
    code = "#ifdef __m68k__\n"+declare
    if GEN[0] in names:
        code += initial.replace("if (n1_gen(b, out, 2) != n)", "if (dirty_n1_gen(b, out, 2) != n)")
    else:
        code += make_test(names)
        if SEE[0] in names:
            code += (HERE/"see.c").read_text()
        code += """\nuint64_t check_entries(Board *b, int mode)
{
    if (mode == 3 || mode == 4) return p8_sequence(b, mode - 2);
"""
        if SEE[0] in names:
            code += "    if (mode == 5) return p8_exchanges(b);\n"
        code += "    return p8_moves(b, mode);\n}\n"
    edit(src/"engine/search.c", initial, code+"#endif\n")


def symbols(key):
    names = load(OUT/"design.json")["arms"][key]
    return (MAKE if set(names) & set(MAKE) else ())+(
        SEE if SEE[0] in names else ())+ (GEN if GEN[0] in names else ())


def verify(p, key, test):
    names = symbols(key)
    for name in names:
        if name in GEN:
            continue
        saved = checks.normalized(test, "original_"+name)
        for ref in saved["refs"]:
            ref[1] = ref[1].removeprefix("original_")
        assert saved == checks.normalized(P3/(p+"-p1-P3-base"), name), name
    return {s: checks.normalized(test, s) for s in names}


def exercise(worker, names):
    def check(fen, depth):
        worker.set_fen(fen)
        n, _, _ = worker.perft(depth)
        assert n, (fen, depth)
        return n
    if GEN[0] in names:
        rows = []
        for fen in checks.CASES:
            n = check(fen, 1)
            rows.append([(n >> i) & 1023 for i in (0, 10, 20)])
        total = list(map(sum, zip(*rows)))
        assert min(total) > 0
        return dict(generator=rows, totals=total)
    seen, moves, see = 0, [], []
    for fen, depth in [*CASES, *((f, 1) for f in EXTRA)]:
        n = check(fen, depth)
        assert n & 0xffffff
        seen |= n >> 24
        moves.append([fen, depth, n & 0xffffff, n >> 24])
        if SEE[0] in names:
            see.append(check(fen, 5))
    assert seen == 255
    rows = []
    for mode in (3, 4):
        n = check(FEN, mode)
        assert n >> 16 == 1
        a, b, c, d = [(n >> i) & 15 for i in (12, 8, 4, 0)]
        assert a == b and c == d == 0
        rows.append([a, b, c, d])
    return dict(moves=moves, seen=seen, exchanges=see, cascade=rows,
                pairs=sum(r[2] for r in moves), thresholds=sum(see))


def oracle(p, key):
    d = folder(p, key+"-test")
    built = lab.build(p, arm(key+"-test"), lambda src: diagnostic(src, key))
    sig = verify(p, key, d)
    path = d/"oracle.json"
    if not path.exists():
        with closing(lab.bench.guest.HeraclesMacWorker(str(d/"mac.dsk"), core="interp")) as worker:
            cases = exercise(worker, symbols(key))
        save(path, dict(build=built, kernels=sig, cases=cases))
    r = load(path)
    assert r["build"] == built and r["kernels"] == sig
    print(p, key, {k: v for k, v in r["cases"].items() if k not in ("moves", "exchanges")}, flush=True)
    return r


if __name__ == "__main__":
    init()
    for key in sys.argv[1:]:
        oracle(PLAYER, key)
