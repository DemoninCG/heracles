"""Bounded superoptimization of one-register bit operations.

A wire vector is a proof: for each output bit it names the input bit or
the constant zero. It covers every input word, not just the price suite.
One scratch Dn, no memory effects, CCR dead. Unmodelled operations cannot
enter this library. Costs are MC68000 register clocks and emitted bytes.
"""
from collections import defaultdict
from functools import lru_cache
from itertools import product

IDENTITY = bytes(range(32))              # bit 0 first
ZERO = b"\x20"


def op(name):
    if name == "swap":
        return IDENTITY[16:]+IDENTITY[:16], 4
    if name == "ext":
        return IDENTITY[:16]+IDENTITY[15:16]*16, 4
    if name == "add":
        return ZERO+IDENTITY[:-1], 8
    n = int(name[1:])
    wires = {"A": IDENTITY[n:]+IDENTITY[-1:]*n, "U": IDENTITY[n:]+ZERO*n,
             "S": ZERO*n+IDENTITY[:-n], "L": IDENTITY[-n:]+IDENTITY[:-n],
             "R": IDENTITY[n:]+IDENTITY[:n]}
    return wires[name[0]], 8+2*n


MC68 = {k: op(k) for k in ["swap", "ext", "add"]+[f"{t}{i}" for t in "AUSLR" for i in range(1, 9)]}
TOY = {k: (op(k)[0], 1) for k in ("L1", "L4", "L6", "R6")}


def paste(before, after):
    """Composition, including zero-fill (the extra constant wire)."""
    lookup = before+ZERO
    return bytes(lookup[i] for i in after)


def pareto(items, price):
    """One reproducible representative per nondominated cost vector."""
    best = float("inf")
    for item in sorted(items, key=lambda i: (price(i), i)):
        if price(item)[1] < best:
            yield item
            best = price(item)[1]


class Library:
    def __init__(self, isa, limit):
        self.isa = isa
        self.limit = limit
        self.words = [code for n in range(limit+1) for code in product(isa, repeat=n)]

    @lru_cache(None)
    def effect(self, code):
        if not code:
            return IDENTITY
        return paste(self.effect(code[:-1]), self.isa[code[-1]][0])

    def price(self, code):
        return sum(self.isa[i][1] for i in code), 2*len(code)

    @lru_cache(None)
    def index(self, live):
        """Index fresh replacements by the exact wires the suffix can see."""
        by_goal = defaultdict(list)
        for code in self.words:
            effect = self.effect(code)
            by_goal[bytes(effect[i] for i in live)].append(code)
        return by_goal

    def generate(self, goal, width):
        return self.index(tuple(range(width))).get(goal[:width], ())

    def retain(self, children, policy, k):
        if policy not in ("one", "pareto", "physical", "ends", "beam", "all", "suffix"):
            raise ValueError(policy)
        order = sorted(children, key=lambda c: (self.price(c), c))
        if policy == "all":
            return order
        if policy == "one":
            return order[:1]
        if policy == "beam":
            return order[:len(self.retain(order, "ends", k))]
        groups = defaultdict(list)
        for code in order:
            # The caller supplies one semantic goal. The physical key also
            # distinguishes the otherwise unspecified high bits.
            key = () if policy == "pareto" else (self.effect(code),)
            if policy == "suffix" and k:
                cut = max(0, len(code)-k)
                key += (code[cut:], self.effect(code[:cut]))
            elif policy == "ends" and k:
                cut = max(0, len(code)-k)
                key += (code[:k], code[cut:], self.effect(code[:cut]), min(len(code), 2*k))
            groups[key].append(code)
        return [c for group in groups.values() for c in pareto(group, self.price)]

    def retain_exposed(self, children, left, right):
        """Bound how many *original* instructions the ancestors can reopen.

        The middle survives every allowed repair. Its standalone effect must
        match even on inputs that the current prefix cannot produce. Keep
        overlapping ends verbatim: the two windows may share an instruction.
        """
        groups = defaultdict(list)
        for code in children:
            if len(code) < left+right:
                key = (code,)
            else:
                end = len(code)-right
                key = code[:left], self.effect(code[left:end]), code[end:]
            groups[key].append(code)
        return [c for group in groups.values() for c in pareto(group, self.price)]

    def retain_pair(self, children, consumer):
        """Two k=1 right joins. Only the first one-op consumer is known.

        A nonempty first repair shields the previous instruction from the
        second join. Equality at the full-register cut decides whether the
        empty repair is legal, even through a non-injective frozen prefix.
        """
        exposed, shielded = [], []
        for c in children:
            erases = paste(self.effect(c), self.isa[consumer][0]) == self.effect(c[:-1])
            (exposed if erases else shielded).append(c)
        return self.retain_exposed(exposed, 0, 2) + self.retain_exposed(shielded, 0, 1)

    def join(self, left, right, k, width, *, terminal=True):
        """One overlapping repair, or the unmodified join. Reprice the parent.

        The frozen prefix may have collapsed previously distinct wires.
        Matching through that map permits context-dependent repairs.
        """
        plain = left+right
        if not k:
            return [plain]
        prefix = left[:max(0, len(left)-k)]
        suffix = right[k:]
        cut = self.effect(prefix)
        window = left[len(prefix):]+right[:k]
        live = tuple(sorted(set(self.effect(suffix)[:width])-{32}))
        repairs = self.replacements(cut, self.effect(window), live, terminal)
        choices = {prefix+r+suffix for r in repairs} | {plain}
        goal = self.effect(plain)[:width]
        assert all(self.effect(c)[:width] == goal for c in choices)
        return list(pareto(choices, self.price)) if terminal else sorted(choices)

    @lru_cache(None)
    def replacements(self, cut, window, live, terminal):
        table = self.index(live)
        target = bytes(window[i] for i in live)
        if len(set(cut+ZERO)) == 33:  # injective: no extra equalities at the cut
            matches = table.get(target, ())
        else:
            target = paste(cut, target)
            matches = (code for output, codes in table.items()
                       if paste(cut, output) == target for code in codes)
        return tuple(pareto(matches, self.price)) if terminal else tuple(matches)

    def tree(self, leaves, k, width=16, policy="pareto", *, terminal=True, exposed=None):
        """Compile a binary expression, recomputing the contract at each cut.

        Interior nodes must still deliver the whole register. Only the final
        parent is allowed to discard bits. No assumed multi-join dominance.
        """
        if isinstance(leaves, str):
            return [(leaves,)]
        if policy == "depth" and not terminal and exposed is None:
            raise ValueError("need the remaining left/right exposure for a subtree")
        l, r = exposed or (0, 0)
        left = self.tree(leaves[0], k, 32, policy, terminal=False, exposed=(l, r+k))
        right = self.tree(leaves[1], k, 32, policy, terminal=False, exposed=(l+k, r))
        choices = {p for a, b in product(left, right)
                   for p in self.join(a, b, k, width, terminal=terminal)}
        if not terminal and policy == "depth":
            return self.retain_exposed(choices, l, r)
        return self.retain(choices, "pareto" if terminal else policy, k)
