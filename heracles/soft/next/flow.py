"""Bounded MC68000 handoffs, with two consumers.

The producer delivers an opaque value in a data register. The next
iteration or a descendant needs a copy in an advancing, disjoint array.
The immediate consumer needs the value in a register and/or some flags.
Each symbolic register is a pair of independent word origins, high first.
This is an exact domain for the instruction alphabet below. There is no
assumption that unrelated input registers, or their high halves, agree.
"""
from dataclasses import dataclass
from functools import lru_cache
from itertools import permutations


@dataclass(frozen=True)
class Contract:
    width: int                 # 2 or 4
    regs: int                  # data registers available at the cut
    source: int                # register containing the result
    dest: int                  # next reader, -1 if only flags needed
    live: str                  # subset of NZVC
    compare: int = -1          # signed comparison against preserved register or test
    protected: tuple = ()      # other live-through data registers

    def __post_init__(self):
        assert self.width in (2, 4) and 1 <= self.regs <= 8
        assert 0 <= self.source < self.regs and -1 <= self.dest < self.regs
        assert -1 <= self.compare < self.regs and set(self.live) <= set("NZVC")
        assert not set((self.source, self.dest)) & set(self.saved)

    @property
    def saved(self):
        return self.protected + (() if self.compare == -1 else (self.compare,))

    @property
    def start(self):
        regs = tuple((2*i, 2*i+1) for i in range(self.regs))
        return regs, (), ("N", "Z", "V", "C")

    def request(self):
        regs = self.start[0]
        v = regs[self.source][-self.width//2:]
        y = regs[self.compare][-self.width//2:] if self.compare >= 0 else ()
        required = dict(store=v)
        if self.dest >= 0:
            required[self.dest, 1] = v[-1]
            if self.width == 4:
                required[self.dest, 0] = v[0]
        for r in self.saved:
            for j in range(2):
                required[r, j] = regs[r][j]
        for f, pred in zip("NZVC", cc(v, y)):
            if f in self.live:
                required[f] = pred
        return required


def cc(x, y=()):
    # MOVE and TST clear V and C. CMP leaves *four* different functions
    # of its two arguments; we do not collapse these to the sign of x.
    return tuple((f, x, y) if y or f in "NZ" else 0 for f in "NZVC")


def lookup(state, slot):
    if slot == "store":
        return state[1]
    if isinstance(slot, str):
        return state[2]["NZVC".index(slot)]
    return state[0][slot[0]][slot[1]]


def atoms(task):
    # (operation, source, destination, transfer bytes). Include partial
    # writes in long tasks. Never silently change memory access width.
    regs = range(task.regs)
    for r in regs:
        yield ("store", r, -1, task.width)
        yield ("reload", -1, r, task.width)
        yield ("swap", r, r, 4)
    for w in (2, 4):
        for r in regs:
            yield ("test", r, -1, w)
        for a, b in permutations(regs, 2):
            yield ("move", a, b, w)
            yield ("cmp", a, b, w)


def step(state, ins):
    regs, mem, _ = state
    op, a, b, w = ins
    # Only a single new cell exists, at entry pointer+0. A successful
    # store records its *value* and implies delta +w. A reload is from
    # -w(post) and never advances. Reject read-before-write or a second
    # store, even if it would leave the same register state.
    if op == "reload":
        if not mem or len(mem)*2 != w:
            return None
        value = mem
    elif op == "swap":
        value = regs[a][::-1]
    else:
        value = regs[a][-w//2:]
    if op == "store":
        if mem:
            return None
        mem = value
    elif op == "cmp":
        return regs, mem, cc(regs[b][-w//2:], value)
    elif op != "test":
        if op not in ("move", "reload", "swap"):
            raise ValueError(ins)
        update = regs[b][:2-len(value)]+value
        regs = regs[:b]+(update,)+regs[b+1:]
    return regs, mem, cc(value)


def execute(start, program):
    state = start
    for ins in program:
        state = step(state, ins)
        if state is None:
            break
    return state


def satisfies(state, need):
    return state is not None and all(lookup(state, k) == v for k, v in need.items())


def price(ins):
    op, _, _, w = ins
    if op == "store":
        return (8 if w == 2 else 12), 2
    if op == "reload":
        return (12 if w == 2 else 16), 4
    return (6 if op == "cmp" and w == 4 else 4), 2


def cost(code):
    return sum(price(x)[0] for x in code), sum(price(x)[1] for x in code)


def render(ins, addr):
    op, a, b, w = ins
    s = "w" if w == 2 else "l"
    return {"cmp": f"cmp.{s} %d{a},%d{b}", "move": f"move.{s} %d{a},%d{b}",
            "test": f"tst.{s} %d{a}", "swap": f"swap %d{a}",
            "store": f"move.{s} %d{a},(%a{addr})+",
            "reload": f"move.{s} -{w}(%a{addr}),%d{b}"}[op]


def backward(task, need, ins):
    """Return the exact input constraints for this suffix, or None.

    Use lane variables and substitute, including through a partial write.
    Split the two memory phases before this call (store present / absent).
    """
    op, a, b, w = ins
    before = bool(need["store"])
    if op == "store":
        if not before:
            return None
        before = False
    if op == "reload" and not before:
        return None
    regs = tuple(((r, 0), (r, 1)) for r in range(task.regs))
    mem = tuple(("m", j) for j in range(task.width//2)) if before else ()
    state = step((regs, mem, tuple("NZVC")), ins)
    result = {}

    def unify(pattern, expected):
        if (isinstance(pattern, tuple) and len(pattern) == 2 and
                (isinstance(pattern[0], int) or pattern[0] == "m")):
            return result.setdefault(pattern, expected) == expected
        if isinstance(pattern, tuple):
            return isinstance(expected, tuple) and len(pattern) == len(expected) and all(
                unify(p, e) for p, e in zip(pattern, expected))
        return pattern == expected

    for k, v in need.items():
        if not unify(lookup(state, k), v):
            return None
    result["store"] = tuple(result.pop(k) for k in mem)
    return result


def frozen(need):
    return frozenset(need.items())


def rigid(task):
    """Original two passes: save, reload, then set the requested flags."""
    w = task.width
    d = task.source if task.dest < 0 else task.dest
    left = (("store", task.source, -1, w),)
    right = (("reload", -1, d, w),)
    if task.live:
        right += (("cmp", task.compare, d, w) if task.compare >= 0 else ("test", d, -1, w),)
    return left, right


def directed(task, budget=3, stats=None, *, seed=(), match=None):
    """Work backwards from both consumers. Cache equal outstanding demands.

    One cheapest representative per *exact* demand at each length suffices
    here because no suffix will be reopened. This is terminal compilation.
    """
    if stats is None:
        stats = {}
    best = None
    for code in seed:
        if satisfies(execute(task.start, code), task.request()):
            best = min(best or (cost(code), code), (cost(code), code))
    alphabet = tuple(atoms(task))
    front = {frozen(task.request()): ()}
    for level in range(budget):
        nxt = {}
        for key, end in front.items():
            need = dict(key)
            for ins in alphabet:
                stats["attempts"] = stats.get("attempts", 0)+1
                code = (ins,)+end
                if best and cost(code) > best[0]:
                    continue
                req = backward(task, need, ins)
                if req is None:
                    continue
                if satisfies(task.start, req):
                    assert satisfies(execute(task.start, code), task.request())
                    if match is not None:
                        match(code)
                    best = min(best or (cost(code), code), (cost(code), code))
                else:
                    k = frozen(req)
                    if k in nxt:
                        stats["hits"] = stats.get("hits", 0)+1
                        if (cost(nxt[k]), nxt[k]) <= (cost(code), code):
                            continue
                    nxt[k] = code
        front = nxt
        if best and best[0][0] < 4+2*task.width+4*(level+1):
            # Any longer solution needs one store plus >=level+1 other
            # instructions, each costing at least four clocks.
            break
    return best[1] if best else None


@lru_cache(None)
def cheapest(task):
    result = directed(task)
    assert result and cost(result) <= cost(sum(rigid(task), ()))
    return result
