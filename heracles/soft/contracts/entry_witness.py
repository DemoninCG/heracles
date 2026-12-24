"""Check proof witnesses with concrete, unbounded arithmetic and explicit sets."""
from copy import deepcopy
import json

from arena import OUT, init, save
from language import controls, parse, prove


def signed(v):
    return v-65536 if v >= 32768 else v


def eval16(t, env):
    if isinstance(t, str):
        return env[t]
    if type(t) is int:
        return t % 65536
    op, x, y = t
    a, b = eval16(x, env), eval16(y, env)
    u, v = signed(a), signed(b)
    return {"eq": a == b, "ne": a != b, "ult": a < b, "ule": a <= b, "slt": u < v, "sle": u <= v,
            "any": a or b, "all": a and b, "add": (a+b) % 65536, "sub": (a-b) % 65536,
            "and": a & b, "or": a | b, "xor": a ^ b, "shr": a >> (b % 16), "shl": (a << (b % 16)) % 65536,
            "umin": min(a, b), "umax": max(a, b), "smin": min(u, v) % 65536, "smax": max(u, v) % 65536}[op]


def disprove(task, tree, env):
    def value(t):
        return eval16(t, env)
    while tree[0] == "if":
        tree = tree[2] if value(tree[1]) else tree[3]
    assert tree != "slow"
    if task == "W":
        a, b, d = signed(env["a"]), signed(env["b"]), env["d"]
        assert 0 <= d < 64
        def window(x, y):
            return [x] if x >= y else [x, y]
        reference = window(max(a, d-29000), min(b, 28999-d))
        if tree == "keep":
            observed = [a, b]
        else:
            words = [signed(value(t)) for t in tree[1:]]
            observed = words if tree[0] == "exit" else window(*words)
        assert observed != reference
        return dict(reference=reference, observed=observed)
    h, p = env["h"], env["p"]
    assert 0 <= h < 256 and 0 <= p < 65536
    slots = {p-d for d in range(4, h+1, 2) if 0 <= p-d < 512}
    if tree == "yes":
        assert h < 100
        return dict(match=None, reason="no match")
    if h >= 100:
        return dict(match=None, reason="fifty")
    if tree == "no":
        assert slots
        return dict(match=min(slots), reason="missed repetition")
    kind, start, n, stride, _ = tree
    first, count = value(start), value(n)
    last = first-stride*(count-1)
    if count == 0 or first >= 512 or last < 0:
        return dict(first=first, last=last, count=count, reason="unsafe loop")
    seen = set(range(first, last-1, -stride))
    if slots-seen:
        return dict(match=min(slots-seen), reason="missed slot")
    assert kind == "scan" and seen-slots
    return dict(match=min(seen-slots), reason="spurious slot")


def cases():
    tests = {}
    def fault(k, tree):
        tree = parse(k[0], json.dumps(tree))
        row = prove(k[0], tree)
        assert row["proof"] == "sat"
        tests[k] = dict(tree=tree, **row, example=disprove(k[0], tree, row["witness_u16"]))
    # Wrong bounds, history clipping, stride, signed and wraparound errors.
    r = controls("R")["B1"]
    for i, expr in enumerate((["shr", ["sub", "h", 2], 1], ["shr", ["sub", ["umin", "p", "h"], 3], 1])):
        t = deepcopy(r)
        t[3][3][3][2] = expr
        fault("R_count_"+str(i), t)
    t = deepcopy(r)
    t[3][3][3][1] = ["sub", "p", 3]
    fault("R_parity", t)
    t = deepcopy(r)
    t[3][3][3][3] = 1
    fault("R_stride", t)
    fault("R_stored", ["if", ["ult", 515, "p"], ["if", ["ult", "h", 100], "no", "slow"], "slow"])
    fault("W_wrap", ["if", ["eq", ["add", "a", 1], "b"], "keep", "slow"])
    fault("W_open", ["if", ["all", ["sle", -28937, "a"], ["sle", "b", 28936]], "keep", "slow"])
    fault("W_order", ["bounds", "a", ["smin", "b", ["sub", 28999, "d"]]])
    fault("W_equal", ["if", ["sle", "b", "a"], ["exit", "a"], "slow"])
    return tests


if __name__ == "__main__":
    init()
    rows = cases()
    print({k: r["example"] for k, r in rows.items()})
    save(OUT/"faults.json", rows)
