"""Infer the two continuation contracts of a stack-free, multiple-return leaf."""
import hashlib
from pathlib import Path
import re
import tempfile

from traffic import HERE, OUT, PLAYER, baseline, check, digest, guarded, load, ports, save
from lower_ports import clean

ARMS = ("clone", "route", "guard", "both")
BR = re.compile(r"(?:b(?:eq|ne|mi|ra)\.[sw] |dbra %d\d,)(\.\w+)")
LABEL = re.compile(r"\.\w+:")
LEAF = re.compile(r"(?:(?:moveq|move\.[bwl]|lea|and\.b|suba?\.w|subq\.w|add\.w) .+,%(?:a[0-6]|d[0-7])|ext\.w %d\d)")


def choose_guard(site, counts):
    """Enumerate zero-reject tests. The slow path still tests the entire original word."""
    flags = site["mask"]
    tests = site["tests"]
    def slow(v):
        return 12+16*(1+tests.index(v))+2 if v in tests else 12+16*len(tests)
    def split(mask):
        bit = mask.bit_count() == 1
        cycles = 10 if bit else 12
        def cost(v):
            return cycles+(8+slow(v) if v & mask else 10)
        return dict(mask=mask, bytes=6 if bit else 8,
                    saved=[sum(n*(slow(int(v))-cost(int(v))) for v, n in c.items()) for c in counts])
    menu = []
    mask = flags
    while mask:
        if all(v & mask for v in tests):
            menu.append(split(mask))
        mask = flags & (mask-1)
    menu.append(dict(mask=0, bytes=0, saved=[0]*len(counts)))
    menu.sort(key=lambda r: (-sum(r["saved"]), r["bytes"], r["mask"]))
    winner = menu[0]
    mask = winner["mask"]
    for word in range(65536):
        old = (word & flags) in tests
        new = (not mask or bool(word & mask)) and any((word & flags) == v for v in tests)
        assert old == new
    return dict(site=site, menu=menu, winner=winner)


def mask_plan(survey, symbol):
    results = []
    for i, site in enumerate(survey["inventory"]["masks"]):
        if site["symbol"] == symbol:
            values = [row["histograms"][i] for row in survey["suites"].values()]
            results.append(choose_guard(site, values))
    return results


def validate_leaf(body):
    """Admissible scanner: local graph, only scratch registers and read-only operands.

    A branch cannot enter a terminal halfway through the constant assignment.
    No store through SP or another register can observe a missing BSR frame.
    """
    labels = {op[:-1]: i for i, op in enumerate(body) if LABEL.fullmatch(op)}
    assert len(labels) == sum(op.endswith(":") for op in body)
    todo = [0]
    seen, exits = set(), []
    while todo:
        j = todo.pop()
        if j in seen:
            continue
        seen.add(j)
        op = body[j]
        assert "%sp" not in op and "%a7" not in op
        if op == "rts":
            m = re.fullmatch(r"moveq #(-?\d+),(%d\d)", body[j-1])
            assert m and -128 <= int(m[1]) <= 127
            exits.append(dict(index=j-1, reg=m[2], answer=int(m[1])))
            continue
        if m := BR.fullmatch(op):
            todo.append(labels[m[1]])
            if op.startswith("bra."):
                continue
        elif not LABEL.fullmatch(op):
            assert (LEAF.fullmatch(op) or op.startswith(("tst.b ", "cmp.b ", "cmp.w "))), op
            if "%pc" in op:
                name, = re.findall(r"(\.\w+)\(%pc,", op)
                assert body[labels[name]+1].startswith(".byte ")
        todo.append(j+1)
    assert len(exits) >= 2 and len({v["reg"] for v in exits}) == 1
    assert all(i in seen or op.startswith(".byte ") or op.endswith(":") for i, op in enumerate(body))
    return sorted(exits, key=lambda v: v["index"])


def killed(rows, j, reg, *, word=False, need_flags=True, fuel=16):
    """A bounded all-successor proof: old Dn and condition codes are dead.

    Only follow the straight register-definition and branch grammar below.
    A false negative declines a transform, never relaxes the requirement.
    """
    assert fuel > 0
    op = rows[j]
    def follow(pos, flags):
        return killed(rows, pos, reg, word=word, need_flags=flags, fuel=fuel-1)
    if LABEL.fullmatch(op):
        return follow(j+1, need_flags)
    if op.startswith(("beq.", "bne.", "bmi.")):
        assert not need_flags
        taken = rows.index(op.split()[1]+":")
        return [op, follow(taken, False), follow(j+1, False)]
    if op.startswith("movem.l (%sp)+,"):
        assert not need_flags and reg == "%d1" and rows[j+1] == "rts"
        return [op, "rts"]
    if re.fullmatch(r"(?:moveq #-?\d+|move\.l [^,]+),"+reg, op) and reg not in op.split(",")[0]:
        return [op]
    if re.fullmatch(r"move\.w %d\d,"+reg, op) and reg != op.split()[1].split(",")[0]:
        # Both programs wrote at most the low word. The high word is equal.
        assert word
        return [op]
    assert reg not in op, (reg, op)
    if op.startswith(("tst.l ", "subq.w ", "moveq ")):
        need_flags = False
    else:
        assert op.startswith("lea "), op
    return [op, *follow(j+1, need_flags)]


def guards(rows, plans):
    inserted = {}
    proof = []
    for i, plan in enumerate(plans):
        site, mask = plan["site"], plan["winner"]["mask"]
        if not mask:
            continue
        tmp = site["temp"]
        tail = [f"and.w #0x{site['mask']:04x},{tmp}"]
        for v in site["tests"]:
            tail.extend([f"cmp.w #0x{v:04x},{tmp}", "beq.s "+site["dest"]])
        j, = [p-1 for p in range(1, len(rows)) if rows[p:p+len(tail)] == tail]
        end = j+1+len(tail)
        move = rows[j]
        src, = re.findall(r"^move\.w (%d\d),"+tmp+"$", move)
        assert src != tmp
        # Miss changes tmp.w and ZNVC only. Both ways set X identically.
        witness = killed(rows, end, tmp, word=True)
        name = ".p10_clear"+str(i)
        test = ([f"btst #{mask.bit_length()-1},{src}"] if mask.bit_count() == 1 else
                [move, f"and.w #{mask},{tmp}"])
        inserted[j] = test+["beq.s "+name]
        inserted[end] = [name+":"]
        proof.append(dict(index=j, bypass=end, test=test, killed=witness))
    return [op for j, line in enumerate(rows) for op in (*inserted.get(j, []), line)], proof


def save_pair(body, restore):
    """A temporary in a volatile An is unnecessary if the caller reloads Dn."""
    regs = set(re.findall(r"%d\d", restore.replace("-", " ")))
    for lo, hi in re.findall(r"%d(\d)-%d(\d)", restore):
        regs.update("%d"+str(i) for i in range(int(lo), int(hi)+1))
    for op in body:
        if (m := re.fullmatch(r"move.l (%d\d),(%a[01])", op)) and m[1] in regs:
            inverse = "move.l "+m[2]+","+m[1]
            uses = [j for j, t in enumerate(body) if m[2] in t]
            if len(uses) < 2 or any(body[j] != inverse for j in uses[1:]):
                continue
            assert all(body[j+1].startswith("moveq ") and body[j+2] == "rts" for j in uses[1:])
            # No path reads the restored Dn or its flags before the epilogue.
            return uses
    return []


def bind(rows, j, body, exits, slot, specialize):
    prefix = f".p10_{slot}_"
    labels = {v[:-1]: prefix+v[1:-1] for v in body if v.endswith(":")}
    end = prefix+"after"
    caller, changes, erased = rows[j+1], {}, []
    kind, consumed, killed_paths = "opaque", 1, {}
    if specialize and caller.startswith("beq.s "):
        kind, consumed = "branch", 2
        zero = caller.split()[1]
        assert LABEL.fullmatch(rows[j+2])
        nonzero = rows[j+2][:-1]
        for target in (zero, nonzero):
            killed_paths[target] = killed(rows, rows.index(target+":"), exits[0]["reg"])
    elif specialize:
        kind, consumed = "return", 4
        step, reg = re.fullmatch(r"addq.l #([1-8]),(%d0)", caller).groups()
        assert reg == exits[0]["reg"]
        restore = rows[j+2]
        assert restore.startswith("movem.l (%sp)+,") and rows[j+3] == "rts" and "%d0" not in restore
        erased = save_pair(body, restore)
        changes.update({i: [] for i in erased})
    for exit_ in exits:
        i, v = exit_["index"], exit_["answer"]
        if kind == "opaque":
            replacement = [body[i], "bra.w "+end]
        elif kind == "branch":
            replacement = ["bra.w "+(zero if v == 0 else nonzero)]
        else:
            val = v+int(step)
            assert -128 <= val <= 127
            replacement = [f"moveq #{val},{reg}", restore, "rts"]
        changes[i], changes[i+1] = replacement, []
    result = []
    for i, op in enumerate(body):
        for t in changes.get(i, [op]):
            result.append(re.sub(r"\.\w+", lambda m: labels.get(m[0], m[0]), t))
    if kind == "opaque":
        result.append(end+":")
    certificate = dict(index=j, kind=kind, deleted=erased, kills=killed_paths, removed=rows[j:j+consumed],
                       terminals=[changes[v["index"]] for v in exits], labels=labels)
    return consumed, result, certificate


def inline(rows, leaf, specialize):
    head = rows.index(leaf+":")
    body, caller = rows[head:], rows[:head]
    exits = validate_leaf(body)
    labels = {v[:-1] for v in body if v.endswith(":")}
    uses = [j for j, op in enumerate(caller) if set(re.findall(r"\.\w+", op)) & labels]
    assert uses and all(caller[j] == "bsr.w "+leaf for j in uses)
    assert caller[-1].startswith("bra.")
    proof, fragments, widened = [], {}, []
    for slot, j in enumerate(uses):
        n, result, witness = bind(caller, j, body, exits, slot, specialize)
        fragments[j] = result
        for i in range(j+1, j+n):
            fragments[i] = []
        proof.append(witness)
    for i, op in enumerate(caller):
        if i not in fragments and (m := re.fullmatch(r"(b\w+)\.s (\.\w+)", op)):
            if m[2]+":" not in caller:
                continue
            target = caller.index(m[2]+":")
            if any(min(i, target) < u < max(i, target) for u in uses):
                fragments[i] = [m[1]+".w "+m[2]]
                widened.append(op)
    out = [v for i, op in enumerate(caller) for v in fragments.get(i, [op])]
    return out, dict(body=body, exits=exits, sites=proof, widened=widened)


def transform(src, key, plan):
    path = src/"mac/m68k_hot.S"
    text = path.read_text()
    name, leaf = plan["symbol"], plan["leaf"]
    a = text.index("\n"+name+":\n")+1
    b = text.index("\t.size\t"+name+",", a)
    old = text[a:b]
    rows = [op for s in old.splitlines() if (op := clean(s))]
    result = {}
    if key in ("guard", "both"):
        rows, result["guards"] = guards(rows, plan["guards"])
    if key != "guard":
        rows, result["leaf"] = inline(rows, leaf, key != "clone")
        assert len(result["leaf"]["sites"]) == len(plan["calls"])
    rendered = "".join(("" if line.endswith(":") or line.startswith("#") else "\t")+line+"\n" for line in rows)
    path.write_text(text[:a]+rendered+text[b:])
    return dict(result, before=hashlib.sha256(old.encode()).hexdigest(),
                after=hashlib.sha256(rendered.encode()).hexdigest())


def derive(survey):
    check(baseline(), survey)
    leaf, info = next((k, v) for k, v in survey["inventory"]["calls"].items() if not v["recursive"])
    return dict(leaf=leaf, **info, guards=mask_plan(survey, info["symbol"]))


def generate(survey):
    plan = derive(survey)
    proofs = {}
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        for k in ARMS:
            src, _ = ports.extract(PLAYER, "three", Path(tmp)/k)
            proofs[k] = transform(src, k, plan)
    return dict(plan=plan, proofs=proofs)


if __name__ == "__main__":
    guarded()
    data = generate(load(OUT/"traffic.json"))
    print(data["plan"]["leaf"], [x["winner"] for x in data["plan"]["guards"]])
    print(data["proofs"]["route"]["leaf"]["sites"])
    save(OUT/"plans.json", data)
