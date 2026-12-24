"""Automatic follow-up: synthesize cheaper cuts around real ANDI.L sites.

Bounded one-register repairs on either side of an unchanged body. An
earlier zero producer must not alter even an indexed address or an opaque
input. The rest of the original block can make some byte or flag changes
unobservable. All registers and flags must agree at the end of the proof.
"""
from collections import Counter, defaultdict
from dataclasses import replace
from functools import lru_cache
import re
import resource
import sys
import time

import context
from lab_next import HERE, OUT, PLAYER, WIDE, build, digest, directory, init, load, save, screen
from gates import wins
import pass68
from restore_next import SEALED

RADII = (0, 1, 2, 4, 8)
ARCHIVE = HERE/"masks.json"
PIN = "131a5edd7b11b478211da1d66ba575e17db36c58c8d85328114aa3df1627366a"


def decode(pc, text):
    node = context.decode(pc, text)
    if m := re.fullmatch(r"andi([bwl]) #(-?\d+),%d([0-7])", text):
        assert node.dst == int(m[3])
        n = int(m[2]) % (1 << (8*node.width))
        node = replace(node, op="mask", src=n, reads=(), pure=True)
    return node


def masked(x, k):
    if isinstance(x, int) or not k:
        return x & k if k else 0
    if k == 255:
        return x
    if x[0] == "mask":
        return masked(x[1], k & x[2])
    return ("mask", x, k)


def step(state, node):
    if node.op != "mask":
        return context.step(state, node)
    regs, _ = state
    d, w = node.dst, node.width
    cells = tuple(masked(x, k) for x, k in zip(regs[d][-w:], node.src.to_bytes(w, "big")))
    # Use the same conservative NZVC representation as MOVE and TST.
    regs = regs[:d]+(regs[d][:-w]+cells,)+regs[d+1:]
    return regs, (cells[0], tuple(x for x in cells if x != 0), 0, 0)


def name(op, d, mask):
    tag, price = op, 4
    if op == "zero":
        tag = "moveq #0,"
    elif op.startswith("andi"):
        bits = 8 if op == "andib" else 16
        top = 1 << (bits-1)
        n = ((mask+top) % (2*top))-top
        tag, price = f"{op} #{n},", 8
    else:
        tag += " "
    return price, tag+"%d"+str(d)


def render(ins):
    return re.sub(r"^(andi|clr|tst)([bwl]) ", r"\1.\2 ", ins)


@lru_cache(None)
def menu(d, mask):
    """Up to three instructions on the working register. Drop exact
    duplicate standalone effects, including NZVC, at equal or higher price.
    """
    start = context.ENTRY
    choices = {start: (0, ())}
    alphabet = ("zero", "swap", "clrb", "clrw", "tstb", "tstw", "tstl", "andib", "andiw")
    for _ in range(3):
        for state, (cycles, code) in tuple(choices.items()):
            for op in alphabet:
                n, text = name(op, d, mask)
                if cycles+n >= 16:
                    continue
                out = step(state, decode(-1, text))
                pair = cycles+n, code+(text,)
                choices[out] = min(choices.get(out, pair), pair)
    return [(n, tuple(decode(-1, t) for t in code)) for n, code in sorted(choices.values())]


def advance(old, new, node):
    if any(old[0][r] != new[0][r] for r in node.reads):
        return None
    return step(new, node)


def inputs(seq, orig, cut, stats):
    # Enumerate insertion points, dropping equal input contracts.
    yield orig[cut], None
    seen = {orig[cut]}
    zero = decode(-1, name("zero", seq[cut].dst, 0)[1])
    for i in reversed(range(cut)):
        stats["early"] += 1
        new = step(orig[i], zero)
        for j in range(i, cut):
            new = advance(orig[j], new, seq[j])
            if new is None:
                break
        if new is not None and new not in seen:
            seen.add(new)
            yield new, i


def repair(seq, cut, stats):
    node = seq[cut]
    assert node.op == "mask" and node.width == 4
    orig = [context.ENTRY]
    for x in seq:
        orig.append(step(orig[-1], x))
    best, result = 16, None
    for mid, early in inputs(seq, orig, cut, stats):
        for n, tail in menu(node.dst, node.src):
            price = n+(0 if early is None else 4)
            if price >= best:
                break
            stats["compared"] += 1
            new = mid
            for ins in tail:
                new = step(new, ins)
            end = cut+1
            while new != orig[end] and end < len(seq):
                new = advance(orig[end], new, seq[end])
                if new is None:
                    break
                end += 1
            if new == orig[end]:
                best, result = price, (early, [x.text for x in tail], end)
                break
    return best, result


def prove(cert):
    seq = [decode(p, t) for p, t in cert["program"]]
    i, k = cert["cut"], cert["early"]
    node = seq[i]
    assert node.op == "mask" and node.width == 4 and cert["pc"] == node.pc
    assert k is None or 0 <= k < i
    old = new = context.ENTRY
    for j, ins in enumerate(seq):
        if j == k:
            new = step(new, decode(-1, name("zero", node.dst, 0)[1]))
        if j == i:
            for t in cert["replacement"]:
                op = decode(-1, t)
                assert op.pure and op.op in ("clr", "swap", "tst", "move", "mask")
                new = step(new, op)
        else:
            new = advance(old, new, ins)
            assert new is not None
        old = step(old, ins)
    assert old == new
    clocks, solved = repair(seq, i, Counter())
    assert solved == (k, cert["replacement"], len(seq))
    assert clocks == cert["clocks"] < 16


def scan(folder):
    data, targets = context.dump(folder)
    runs, seq, prior = [], [], None
    for pc, sym, text in data:
        node = decode(pc, text)
        if not node or pc in targets or sym != prior:
            seq = []
        if node:
            if not seq:
                runs.append((sym, seq))
            seq.append(node)
        prior = sym
    return runs


def find(folder):
    runs = scan(folder)
    start = time.process_time_ns()
    stats, rings = Counter(), {}
    recipe, locate = pass68.mapper(folder)
    for radius in RADII:
        count, changes, total = 0, 0, 0
        for sym, seq in runs:
            for i, node in enumerate(seq):
                if node.op != "mask" or node.width != 4:
                    continue
                count += 1
                lo = max(i-radius, 0)
                price, solved = repair(seq[lo:i+radius+1], i-lo, stats)
                if solved:
                    changes += 1
                    total += 16-price
        rings[str(radius)] = dict(sites=count, improved=changes, static_clocks=total)
    assert count
    # Do not take credit for overlapping proofs twice. Re-solve from
    # scratch at each earlier accepted exit. Skip any ambiguous assembly.
    certs = []
    for sym, seq in runs:
        previous = 0
        for i, node in enumerate(seq):
            if node.op != "mask" or node.width != 4 or i < previous:
                continue
            lo = max(i-max(RADII), previous)
            price, solved = repair(seq[lo:i+max(RADII)+1], i-lo, stats)
            if not solved:
                continue
            early, tail, end = solved
            # Shorten the proof without changing its price.
            while lo < i:
                p, retry = repair(seq[lo+1:lo+end], i-lo-1, stats)
                if p != price:
                    break
                lo += 1
                early, tail, end = retry
            program = [[x.pc, x.text] for x in seq[lo:lo+end]]
            match = locate(sym, program)
            if not match:
                stats["unmapped"] += 1
                continue
            unit, lines, _ = match
            cert = dict(pc=node.pc, symbol=sym, program=program, cut=i-lo, clocks=price,
                        early=early, replacement=tail)
            prove(cert)
            certs.append(cert)
            item = dict(pc=node.pc, line=lines[i-lo], code=list(map(render, tail)))
            if early is not None:
                item["insert"] = [lines[early], name("zero", node.dst, 0)[1]]
            recipe[unit]["applied"].append(item)
            previous = lo+end
    return dict(rings=rings, stats=stats, recipe=recipe, proofs=certs, cpu_ns=time.process_time_ns()-start,
                rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def linked(original, changed, record):
    """Require exact edited streams and match every proof in linked code."""
    for unit, r in record["recipe"].items():
        path = f"heracles/build/cmake/pass_{unit}.s"
        lines = (original/path).read_text().splitlines()
        assert digest(original/path) == r["input"]
        for item in sorted(r["applied"], key=lambda e: -e["line"]):
            n = item["line"]
            lines[n-1:n] = item["code"]
            if "insert" in item:
                i, text = item["insert"]
                lines.insert(i-1, text)
        assert lines == (changed/path).read_text().splitlines()
    by_pc = {}
    wanted = set()
    for cert in record["proofs"]:
        d = decode(*cert["program"][cert["cut"]]).dst
        key = cert["pc"]
        for j, (p, t) in enumerate(cert["program"]):
            assert p not in by_pc
            ops = [t] if j != cert["cut"] else cert["replacement"]
            if j == cert["early"]:
                ops = [name("zero", d, 0)[1]]+ops
            by_pc[p] = [(op, key) for op in ops]
    before, after = defaultdict(list), defaultdict(list)
    for p, sym, t in context.dump(original)[0]:
        before[sym].extend(by_pc.get(p, [(t, None)]))
    record["metadata"] = []
    new, targets = context.dump(changed, metadata=record["metadata"])
    for p, sym, t in new:
        after[sym].append((p, t))
    for sym, ops in before.items():
        for (text, key), (p, actual) in zip(ops, after[sym], strict=True):
            if key is not None:
                # A relocated absolute symbol can change its numerical address.
                def canonical(s):
                    return re.sub(r"\b[0-9a-f]+ (?=<)", "", s)
                assert canonical(text) == canonical(actual), (sym, key, text, actual)
                if key in wanted and p in targets:
                    edges = [(hex(pc), f, t) for pc, f, t in new if f"{p:x} <" in t]
                    raise AssertionError((sym, hex(p), actual, edges, next(c for c in record["proofs"] if c["pc"] == key)))
                wanted.add(key)
    assert wanted == {cert["pc"] for cert in record["proofs"]}


def audit(row):
    used = set()
    edits = {e["pc"]: e for r in row["recipe"].values() for e in r["applied"]}
    for cert in row["proofs"]:
        prove(cert)
        change = edits[cert["pc"]]
        assert change["code"] == list(map(render, cert["replacement"]))
        assert ("insert" in change) == (cert["early"] is not None)
        if "insert" in change:
            d = decode(*cert["program"][cert["cut"]]).dst
            assert change["insert"][1] == name("zero", d, 0)[1]
        for pc, _ in cert["program"]:
            assert pc not in used
            used.add(pc)
    assert set(edits) == {c["pc"] for c in row["proofs"]}
    assert row["rings"]["8"]["improved"] >= len(row["proofs"])
    assert row["cpu_ns"] < 120*10**9 and row["rss_kib"] < 256*1024
    # An early clear cannot change an indexed address, and the sign set
    # by a byte load is not the sign of the zero-extended long result.
    for ins, cost in (("moveb %a0@(0,%d0:w),%d0", 16), ("moveb %a0@,%d0", 8)):
        seq = [decode(0, ins), decode(4, "andil #255,%d0")]
        assert repair(seq, 1, Counter())[0] == cost
        if cost == 8:
            assert repair(seq+[decode(10, "tstl %d1")], 1, Counter())[0] == 4


def trial(player):
    original = directory(player, "pass-control")
    base = pass68.control(player)
    row = find(original)
    print(player, row["rings"], row["stats"], len(row["proofs"]), flush=True)
    audit(row)
    install = lambda src: pass68.transform(src, row["recipe"])
    build(player, "masks", install)
    linked(original, directory(player, "masks"), row)
    row.update(control=base, panel=screen(player, "masks", install))
    return row


if __name__ == "__main__":
    if sys.argv[1:] == ["run"]:
        init()
        save(OUT/"masks.json", {player: trial(player) for player in (WIDE, PLAYER)})
    else:
        freeze = sys.argv[1:] == ["freeze"]
        assert freeze or not sys.argv[1:]
        if freeze:
            init()
        else:
            from player import guarded
            guarded()
            assert digest(ARCHIVE) == PIN
        rows = load(OUT/"masks.json" if freeze else ARCHIVE)
        controls = load(SEALED/"panels.json")
        assert set(rows) == {PLAYER, WIDE}
        for player, row in rows.items():
            audit(row)
            base = controls[player]["control"]
            assert row["control"]["application"] == base["build"]["application"]
            r = row["panel"]
            assert all(r[k] == base[k] for k in ("inputs", "host", "rom", "maxplus", "s3", "retro68"))
            assert r["suites"].keys() == base["suites"].keys()
            assert all(t == dict(base["suites"][k], ticks=t["ticks"]) for k, t in r["suites"].items())
            assert r["ticks"] == sum(s["ticks"] for s in r["suites"].values())
            if freeze:
                changed = directory(player, "masks")
                assert digest(changed/"mac.dsk") == r["build"]["disk"]
                assert digest(changed/"changes.patch") == r["build"]["patch"]
                linked(directory(player, "pass-control"), changed, row)
            assert not wins(r, base)
            print(player, len(row["proofs"]), r["ticks"], "below threshold")
        if freeze:
            assert not ARCHIVE.exists()
            save(ARCHIVE, rows)
