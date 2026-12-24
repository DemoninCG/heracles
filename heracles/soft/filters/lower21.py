"""Move constants between predicate, loop and output scopes on a finite mailbox domain."""
from collections import Counter
from functools import lru_cache
import hashlib
import re

from traffic21 import CELLS, PIECES, verify

ARMS = ("bytes", "flat", "split")
FIRST = "\ttst.w\t%d4\n\tbne.w\t.mt_bpawns"
LAST = ".mt_king:"
TRACE = "f687c7b78b76688ec8b5bb2e054e397c32efe06702ad021c9b6b31c9f31c6651"


def signed(b):
    return (b+128) % 256-128


def promotes(side, x):
    return x < 32 if side else x >= 96


def offset(side):
    return -16 if side else 16


@lru_cache(None)
def emit(step, flags):
    """Select both output bytes. D6 is read-only; D1 can carry across the two stores."""
    xs = [x for x in CELLS if x+step in CELLS]
    words = [((x+step) << 8) | flags | x for x in xs]
    candidates = []
    for k in range(256):
        val = [(x+k) & 255 for x in xs]
        candidates.append((val, [f"moveq #{signed(k)},%d1", "add.b %d6,%d1"]))
    high, low = [w >> 8 for w in words], [w & 255 for w in words]
    first = [ops for val, ops in candidates if val == high]
    second = [[*ops, "move.b %d1,(%a0)+"] for val, ops in candidates if val == low]
    if low == xs:
        second.append(["move.b %d6,(%a0)+"])
    for n in range(1, 9):
        for sign, op in [(1, "addq"), (-1, "subq")]:
            if [(v+n*sign) & 255 for v in high] == low:
                second.append([f"{op}.b #{n},%d1", "move.b %d1,(%a0)+"])
    return min((a+["move.b %d1,(%a0)+"]+b for a in first for b in second), key=lambda v: (len(v), v))


def legacy(side, mode):
    """Regenerate the frozen prior graph including both final-DBRA placements."""
    p = f".Lold{side}_"
    f = offset(side)
    code = [p+"loop:", "moveq #0,%d6", "move.b (%a2)+,%d6",
            "cmp.b #32,%d6" if side else "cmp.b #96,%d6", ("bcs" if side else "bcc")+" "+p+"promo"]

    def write(delta, flags):
        code.extend(emit(delta, flags) if mode == "bytes" else
                    ["move.w %d2,%d1", "lsl.w #8,%d1", "or.w %d6,%d1",
                     f"or.w #{flags},%d1", "move.w %d1,(%a0)+"])

    def target(delta):
        code.extend(["move.w %d6,%d2", ("sub" if side else "add")+f".w #{abs(delta)},%d2"])

    def tail():
        code.append("dbra %d7,"+p+"loop")
        if not side or code.count("dbra %d7,"+p+"loop") != 2:
            code.append("bra .mt_king")

    target(f-1)
    for i in range(2):
        delta = f+2*i-1
        piece = p+str(i)+"piece"
        done = p+str(i)+"done"
        if i:
            code.append("addq.w #2,%d2")
        code.extend(["move.b (%a1,%d2.w),%d1", "bgt "+piece, "bne "+done, "cmp.w %d3,%d2", "bne "+done])
        write(delta, 0x8008)
        code.extend(["bra "+done, piece+":", "and.b #8,%d1", "cmp.b %d5,%d1", "bne "+done])
        write(delta, 0x8000)
        code.append(done+":")
    code.append(p+"next:")
    tail()
    code.append(p+"promo:")
    target(f)
    code.extend(["tst.b (%a1,%d2.w)", "bne "+p+"left"])
    write(f, 0x0888)
    for i in range(2):
        done = p+("next" if i else "right")
        code.extend([p+("right:" if i else "left:"), "addq.w #2,%d2" if i else "subq.w #1,%d2",
                     "move.b (%a1,%d2.w),%d1", "ble "+done, "and.b #8,%d1", "cmp.b %d5,%d1", "bne "+done])
        write(f+2*i-1, 0x8888)
    tail()
    return code


def compare(kind, n, v):
    return {"eq": v == n, "ne": v != n, "cs": v < n, "cc": v >= n,
            "le": signed(v) <= signed(n), "gt": signed(v) > signed(n),
            "mi": signed(v-n) < 0, "pl": signed(v-n) >= 0}[kind]


@lru_cache(None)
def atoms(side, constant):
    """Each atom branches to rejection. The load supplies the first flags for free."""
    tests = []
    for n in range(16):
        for kind in ("eq", "ne", "cs", "cc", "le", "gt", "mi", "pl"):
            reject = frozenset(v for v in PIECES if compare(kind, n, v))
            if n == 0 and kind not in ("cs", "cc"):
                tests.append((reject, 0, (), "b"+kind))
            if kind in ("mi", "pl"):
                continue
            if n == constant or n == 8*(1-side):
                compare_op, cost = ("cmp.b %d0,%d1" if n == constant else "cmp.b %d5,%d1"), 4
            else:
                compare_op, cost = f"cmp.b #{n},%d1", 8
            tests.append((reject, cost, (compare_op,), "b"+kind))
    for n in range(8):
        for branch, bit in (("beq", 0), ("bne", 1)):
            op = "btst %d0,%d1" if constant == n else f"btst #{n},%d1"
            tests.append((frozenset(v for v in PIECES if v >> n & 1 == bit),
                          6 if constant == n else 10, (op,), branch))
    return tests


def choose(side, cells, constant, known, simple):
    """Exact rejection chains (up to two tests) for one occupied exit domain."""
    target = frozenset(range(1, 7) if side else range(9, 15))
    domain = frozenset(PIECES)-({0} if known else set())
    total = sum(cells[v] for v in domain)
    if simple:
        return ["ble @", "and.b #8,%d1", "cmp.b %d5,%d1", "bne @"], None
    options = []
    def visit(active, latency, ops, first):
        if active == target:
            options.append((latency, len(ops), ops))
            return
        if sum(" @" in s for s in ops) == 2:
            return
        for reject, cost, test, branch in atoms(side, constant):
            if not test and not first:
                continue
            if reject & target or not reject & active:
                continue
            change = (cost+8)*sum(cells[v] for v in active)+2*sum(cells[v] for v in active & reject)
            visit(active-reject, latency+change, ops+[*test, branch+" @"], False)
    visit(domain, 0, [], True)
    if not known and constant in range(8):
        for bit in (0, 1):
            if {v for v in PIECES if v >> constant & 1 == bit} == target:
                price = 8*total+2*sum(cells[v] for v in domain-target)
                options.append((price, 1, ["memory", ("beq" if bit else "bne")+" @"]))
    best = min(options)
    return best[2], best[0]


def invariant(side, rows):
    """A fast context must contain NO possible empty EP contact on an ordinary iteration."""
    f = offset(side)
    pairs = [(x, y) for x in CELLS if not promotes(side, x)
             for y in (x+f-1, x+f+1) if y in CELLS]
    forbidden = {y for _, y in pairs}
    weights = Counter()
    for _, ep, *_, n in rows:
        weights[ep] += n
    options, rejected = [], []
    for n in range(129):
        for op in ("mi", "pl", "gt", "le", "eq", "ne", "cs", "cc"):
            if n and op in ("mi", "pl"):
                continue
            fast = [ep for ep in CELLS+[128] if not compare(op, n, ep)]
            if 128 not in fast:
                continue
            if forbidden.intersection(fast):
                rejected.append(next([x, y] for x, y in pairs if y in fast))
                continue
            cheap = n == 0 and op not in ("cs", "cc")
            test = "tst.b %d3" if cheap else f"cmp.b #{n},%d3"
            options.append((-sum(weights[e] for e in fast), 4 if cheap else 8, test, "b"+op, fast))
    _, _, test, branch, fast = min(options)
    assert rejected and not set(fast).intersection(forbidden)
    return dict(test=test, branch=branch, fast=fast, ordinary_targets=len(forbidden),
                accepted=len(options), rejected=len(rejected),
                witness=next([x, y] for x, y in pairs if 16 <= x < 112 and y not in fast))


def allocate(side, ops, c):
    """Share a constant with the promotion compare if both consumers agree.

    A bit number in a register uses a different modulus on memory and
    on Dn. The comparison sees all eight bits, but only real origins.
    """
    thresholds = [n for n in range(128) if all((x < n if side else x >= n) == promotes(side, x)
                                              for x in CELLS)]
    for n in thresholds:
        if not c:
            break
        def match(test):
            for op in test:
                if op == "memory" and n % 8 != c:
                    return False
                if op.startswith("btst %d0") and n % 32 != c:
                    return False
                if op.startswith("cmp.b %d0") and n != c:
                    return False
            return True
        if all(match(t) for t in ops):
            mapped = [[s.replace("%d0", "%d2") if s != "memory" else "memory2" for s in t] for t in ops]
            return n, 0, mapped
    return 32 if side else 96, c, ops


def specialize(rows, side, split, mode):
    rule = invariant(side, rows) if split else None
    groups = {}
    for group in (["fast", "general", "promo"] if split else ["general", "promo"]):
        hist = [Counter(), Counter()]
        entries = 0
        for _, ep, x, left, _, right, state, last, n in rows:
            version = "fast" if rule and ep in rule["fast"] else "general"
            if version == group and state:
                entries += n
            if group == ("promo" if promotes(side, x) else version):
                for h, v in zip(hist, (left, right)):
                    h[v] += n
        candidates = []
        simple = mode == "fixed" or (mode == "hot" and group == "fast")
        for c in [None]+(list(range(1, 16)) if group == "fast" and not simple else []):
            tests = [choose(side, h, c, group == "general", simple) for h in hist]
            threshold, other, mapped = allocate(side, [t for t, _ in tests], c or 0)
            cost = sum(price or 0 for _, price in tests)+4*entries*bool(other)
            candidates.append((cost, sum(len(t) for t, _ in tests), other, threshold, mapped))
        cost, _, c, threshold, tests = min(candidates)
        groups[group] = dict(constant=c, threshold=threshold, tests=tests, entries=entries,
                             charge=None if simple else cost)
    return dict(rule=rule, groups=groups)


def optimized(side, design, hot_last):
    p, f = f".Lside{side}_", offset(side)
    rule, groups = design["rule"], design["groups"]
    code = [p+"enter:"]
    if rule:
        if hot_last:
            inv = {"bgt": "ble", "bpl": "bmi", "bne": "beq", "beq": "bne",
                   "ble": "bgt", "bcc": "bcs", "bcs": "bcc", "bmi": "bpl"}
            code.extend([rule["test"], inv[rule["branch"]]+" "+p+"fast"])
        else:
            code.extend([rule["test"], rule["branch"]+" "+p+"general"])
        order = ["general", "promo", "fast"] if hot_last else ["fast", "promo", "general"]
    else:
        order = ["general", "promo"]
    for group in order:
        spec = groups[group]
        label = p+group
        code.append(label+":")
        if group == "general":
            # Compare origin with EP minus the displacement. The low
            # byte suffices since both reachable real coordinates fit.
            code.extend([f"moveq #{1-f},%d0", "add.b %d3,%d0", "move.w %d0,%d2", "subq.b #2,%d2"])
        elif group == "fast":
            if spec["constant"]:
                code.append(f'moveq #{spec["constant"]},%d0')
            code.append(f'moveq #{spec["threshold"]},%d2')
        if group != "promo":
            cmp = ("cmp.b %d2,%d6" if group == "fast" else f"cmp.b #{32 if side else 96},%d6")
            code.extend([label+"loop:", "move.b (%a2)+,%d6", cmp, ("bcs " if side else "bcc ")+p+"promo"])
        else:
            code.extend([f"tst.b {f}(%a1,%d6.w)", "bne "+label+"after", *emit(f, 0x0888), label+"after:"])
        for i in range(2):
            done = label+str(i)+"done"
            delta = f+2*i-1
            address = f"{delta}(%a1,%d6.w)"
            tests = spec["tests"][i]
            if tests[0] in ("memory", "memory2"):
                code.append(("btst %d2," if tests[0] == "memory2" else "btst %d0,")+address)
                tests = tests[1:]
            else:
                code.append("move.b "+address+",%d1")
            if group == "general":
                code.extend(["bne "+done+"piece", f"cmp.b %d{i*2},%d6", "bne "+done,
                             *emit(delta, 0x8008), "bra "+done, done+"piece:"])
            code.extend(op.replace("@", done) for op in tests)
            code.extend(emit(delta, 0x8888 if group == "promo" else 0x8000))
            code.append(done+":")
        code.extend(["dbra %d7,"+(p+"enter" if group == "promo" else label+"loop"), "bra .mt_king"])
    return code


def build(mode, settings=None, first=0, hot_last=False):
    if mode in ("old", "bytes"):
        return ["tst.w %d4", "bne .Lold1_loop", *legacy(0, mode), *legacy(1, mode)]
    code = ["moveq #0,%d6", "tst.w %d4", ("beq " if first else "bne ")+f".Lside{1-first}_enter"]
    for side in (first, 1-first):
        code.extend(optimized(side, settings[side], hot_last and side != first))
    assert code.pop() == "bra .mt_king"
    return code


def width(op):
    if op.endswith(":"):
        return 0
    name = op.split()[0]
    if name == "dbra" or name.startswith("b") and name.endswith(".w"):
        return 4
    if re.search(r"\(%a1,", op) or op.startswith(("cmp.b #", "btst #", "and.b #", "add.w #", "sub.w #", "or.w #")):
        return 4
    return 2


def relax(ops):
    ops = list(ops)
    while True:
        pc, labels, pcs = 0, {}, []
        for op in ops:
            pcs.append(pc)
            if op.endswith(":"):
                assert op[:-1] not in labels
                labels[op[:-1]] = pc
            pc += width(op)
        labels[".mt_king"] = pc
        changed = False
        for i, op in enumerate(ops):
            if op.startswith("b") and not op.startswith("btst"):
                head, label = op.split()
                disp = labels[label]-pcs[i]-2
                assert disp
                new = head[:3]+(".s " if -128 <= disp < 128 else ".w ")+label
                changed |= op != new
                ops[i] = new
        if not changed:
            return ops, labels


def source(src):
    text = (src/"mac/m68k_hot.S").read_text()
    a, z = text.index(FIRST), text.index(LAST)
    return text, a, z


def cut(src):
    text, a, z = source(src)
    return hashlib.sha256(text[a:z].encode()).hexdigest()


def generate(src, plan, key):
    text, a, z = source(src)
    assert cut(src) == plan["cut"]
    ops = plan["arms"][key]["ops"]
    replacement = "".join(("" if op.endswith(":") else "\t")+op+"\n" for op in ops)
    (src/"mac/m68k_hot.S").write_text(text[:a]+replacement+text[z:])


def designs(data):
    assert verify(data) == data["totals"]
    yield "old", [], 0, False
    yield "bytes", [], 0, False
    for mode in ("flat", "split", "fixed", "hot"):
        split = mode != "flat"
        rows = [v for s in data["suites"].values() for v in s["rows"]]
        designs = [specialize([v for v in rows if v[0] == side], side, split, mode) for side in range(2)]
        for first in range(2):
            for hot_last in ([False, True] if split else [False]):
                yield mode, designs, first, hot_last
