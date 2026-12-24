"""Typed entry decisions. Generate C from validated trees, never from source text."""
import json

import arena  # Select the private proof dependency.
import z3 as z

OPS = ("add", "sub", "and", "or", "xor", "shr", "shl", "umin", "umax", "smin", "smax")
TESTS = ("eq", "ne", "ult", "ule", "slt", "sle")
INPUTS = {"R": "hp", "W": "abd"}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def parse(task, raw):
    need(task in INPUTS and len(raw) <= 2400, "bad task or over 2400 characters")
    root = json.loads(raw)
    nodes = leaves = queries = 0

    def check(t, kind="tree", depth=0):
        nonlocal nodes, leaves, queries
        nodes += 1
        need(depth <= 14 and nodes <= 128, "size: max depth 14 and 128 nodes")
        if kind == "word":
            if type(t) is int:
                need(-32768 <= t <= 65535, "word literal out of range")
                return
            if type(t) is str:
                need(t in tuple(INPUTS[task]), "unknown variable")
                return
        if kind == "tree" and type(t) is str:
            need(t in (("yes", "no", "slow") if task == "R" else ("keep", "slow")), "invalid leaf")
            leaves += 1
            return
        need(type(t) is list and t and type(t[0]) is str, "expected a "+kind+" expression")
        op = t[0]
        if kind == "tree" and op == "if":
            children = ("test", "tree", "tree")
        elif kind == "tree" and task == "R" and op in ("scan", "filter"):
            need(len(t) == 5 and type(t[3]) is int and t[3] in (1, 2) and t[4] in ("hi", "lo", "auto"),
                 "scan/filter expects first,count,stride,primary")
            queries += 1
            leaves += 1
            children = ("word", "word")
            t = t[:3]
        elif kind == "tree" and task == "W" and op in ("bounds", "exit"):
            leaves += 1
            children = ("word",)*(1 if op == "exit" else 2)
        elif kind == "test" and op in ("all", "any"):
            children = ("test", "test")
        elif (kind == "test" and op in TESTS) or (kind == "word" and op in OPS):
            if op in ("shr", "shl"):
                need(len(t) == 3 and type(t[2]) is int and 1 <= t[2] <= 15, "expected literal shift 1..15")
            children = ("word", "word")
        else:
            raise ValueError("unknown operator for "+kind)
        need(len(t) == 1+len(children), "bad arity for "+op)
        for part, k in zip(t[1:], children):
            check(part, k, depth+1)

    check(root)
    need(leaves <= 10 and queries <= 2, "limit ten leaves and two loops")
    return root


def term(t, env):
    if type(t) is int:
        return z.BitVecVal(t, 16)
    if type(t) is str:
        return env[t]
    op, left, right = t
    x, y = term(left, env), term(right, env)
    return {"add": lambda: x+y, "sub": lambda: x-y, "and": lambda: x & y, "or": lambda: x | y,
            "xor": lambda: x ^ y, "shr": lambda: z.LShR(x, y), "shl": lambda: x << y,
            "umin": lambda: z.If(z.ULT(x, y), x, y), "umax": lambda: z.If(z.ULT(x, y), y, x),
            "smin": lambda: z.If(x < y, x, y), "smax": lambda: z.If(x < y, y, x),
            "eq": lambda: x == y, "ne": lambda: x != y, "ult": lambda: z.ULT(x, y),
            "ule": lambda: z.ULE(x, y), "slt": lambda: x < y, "sle": lambda: x <= y,
            "all": lambda: z.And(x, y), "any": lambda: z.Or(x, y)}[op]()


def violation(task, t, env):
    """An arbitrary history may match at just one slot, or nowhere.
    Exact scans need equality of sets. For filters only omission is fatal.
    """
    if t == "slow":
        return z.BoolVal(False)
    if t[0] == "if":
        return z.If(term(t[1], env), violation(task, t[2], env), violation(task, t[3], env))
    if task == "W":
        a, b, d = (env[k] for k in "abd")
        lo = z.If(a < d-29000, d-29000, a)
        hi = z.If(b > 28999-d, 28999-d, b)
        if t == "keep":
            return z.Or(lo >= hi, lo != a, hi != b)
        if t[0] == "exit":
            return z.Or(lo < hi, term(t[1], env) != lo)
        x, y = term(t[1], env), term(t[2], env)
        return z.Or(lo != x, (lo >= hi) != (x >= y), z.And(lo < hi, hi != y))
    h, p, i = (env[k] for k in "hpi")
    need_slot = z.And(z.UGE(p, 4), z.ULE(i, p-4), z.ULE(p-i, h), (p-i) & 1 == 0)
    if t == "yes":
        return z.ULT(h, 100)
    if t == "no":
        return z.Or(z.UGE(h, 100), need_slot)
    op, first, n, stride, _ = t
    first, n = term(first, env), term(n, env)
    diff = first-i
    present = z.And(z.ULE(i, first), diff & (stride-1) == 0, z.ULT(z.LShR(diff, stride-1), n))
    return z.Or(z.UGE(h, 100), z.UGE(first, 512), n == 0, z.UGT(n-1, z.LShR(first, stride-1)),
                z.And(need_slot, z.Not(present)), z.And(op == "scan", present, z.Not(need_slot)))


def prove(task, tree):
    env = {k: z.BitVec(k, 16) for k in INPUTS[task]+("i" if task == "R" else "")}
    solver = z.SolverFor("QF_BV")
    solver.set(timeout=5000, random_seed=0)
    if task == "R":
        solver.add(z.ULT(env["h"], 256), z.ULT(env["i"], 512))
    else:
        solver.add(z.ULT(env["d"], 64))
    solver.add(violation(task, tree, env))
    result = solver.check()
    if result == z.unsat:
        return {"proof": "unsat", "solver": z.get_version_string()}
    if result == z.unknown:
        return {"proof": "unknown", "reason": solver.reason_unknown()}
    return {"proof": "sat", "witness_u16": {k: solver.model().eval(v, model_completion=True).as_long()
                                             for k, v in env.items()}}


def expr(t):
    """Bound expansion: generate each child once, including the min/max forms."""
    if type(t) is str:
        return t
    if type(t) is int:
        return "((uint16_t)"+str(t)+")"
    op, l, r = t
    x, y = expr(l), expr(r)
    if op in ("smin", "smax", "umin", "umax"):
        return f"p3_{op}({x},{y})"
    if op in ("sle", "slt"):
        x, y = "(int16_t)"+x, "(int16_t)"+y
    if op == "shl":
        x = "(uint32_t)"+x
    char = dict(add="+", sub="-", shr=">>", shl="<<", eq="==", ne="!=", ult="<", ule="<=",
                slt="<", sle="<=", all="&&", any="||", xor="^", **{"and": "&", "or": "|"})[op]
    body = f"({x} {char} {y})"
    return "((uint16_t)"+body+")" if op in OPS else body


def controls(task):
    if task == "R":
        first = ["sub", "p", 4]
        count = ["shr", ["sub", ["umin", "p", "h"], 2], 1]
        def exact(plane):
            return ["if", ["ule", 100, "h"], "yes", ["if", ["ult", "h", 4], "no",
                    ["if", ["ult", 511, first], "slow", ["scan", first, count, 2, plane]]]]
        def prefilter(plane):
            return ["if", ["ult", "h", 4], "no", ["if", ["ule", 100, "h"], "slow",
                    ["if", ["ule", 512, first], "slow", ["filter", first, count, 2, plane]]]]
        return {"A1": exact("lo"), "A2": exact("hi"), "B1": prefilter("hi"), "B2": prefilter("lo")}
    lo, hi = ["sub", "d", 29000], ["sub", 28999, "d"]
    return {"A1": ["bounds", ["smax", "a", lo], ["smin", "b", hi]],
            "A2": ["bounds", ["smax", lo, "a"], ["smin", hi, "b"]],
            "B1": ["if", ["all", ["sle", -28937, "a"], ["sle", "b", 28936]], ["bounds", "a", "b"], "slow"],
            "B2": ["if", ["all", ["eq", ["add", "a", 1], "b"], ["ult", ["add", "a", 28937], 57873]],
                   "keep", "slow"]}
