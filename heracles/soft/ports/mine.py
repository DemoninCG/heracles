"""Mine register-entry opportunities at C → assembly edges of a linked player."""
from pathlib import Path
import re
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"regions"))
import delta
import economy
from observe import LAB, OUT as P6, PLAYER, WIDE, base, digest, guarded, lab, load, save
from arena import extract

OUT = LAB/"build/soft/ports"
CALL = re.compile(r"(?:jsr|bsr[swl]?) [a-f\d]+ <(\w+)>")
PUSH = re.compile(r"(?:move|clr)([wl]) .*%sp@-$")
SUITES = tuple(lab.PANEL)


def declarations(src):
    """Recover only ordinary, non-variadic Retro68 prototypes."""
    assembly = (src/"mac/m68k_hot.S").read_text()
    primitives = re.findall(r"^\s*\.type\s+(\w+),\s*@function", assembly, re.M)
    proto = re.compile(r"(?m)^\s*(?:extern )?(\w+)\s+("+"|".join(primitives)+r")\s*\(([^{}();]+)\)\s*;")
    declarations = {}
    for path in sorted((src/"engine").glob("*.[ch]")):
        for result, name, args in proto.findall(path.read_text()):
            words = []
            for arg in args.split(","):
                arg = " ".join(arg.split())
                m = re.fullmatch(r"((?:const )?\w+)((?:\s*\*)*)\s*(\w*)", arg)
                if not m:
                    break
                ty = (m[1]+" "+m[2].replace(" ", "")).strip()
                size = 4 if "*" in ty or ty in ("int", "int32_t", "uint32_t") else (
                    2 if ty in ("int16_t", "uint16_t", "HMove", "Score") else None)
                if size is None:
                    break
                words.append([ty, size])
            else:
                r = dict(result=result, args=words)
                assert name not in declarations or declarations[name] == r
                declarations[name] = r
    return primitives, declarations


def site_map(src, name):
    """Only C call expressions. Reject declarations and definitions."""
    result = {}
    for file in sorted((src/"engine").glob("*.c")):
        text = file.read_text()
        clean = re.sub(r"/\*.*?\*/|//[^\n]*", lambda m: "\n"*m[0].count("\n"), text, flags=re.S)
        lines = [i for i, line in enumerate(clean.splitlines(), 1)
                 if re.search(r"\b"+name+r"\s*\(", line)
                 and not re.match(r"^\s*(?:(?:static|extern|inline)\s+)*(?!return\b)\w+\s+"+name+r"\s*\(", line)]
        if lines:
            result[file.name] = lines
    return result


def recover(code, idx, args, counts):
    """Reverse through one executed straight-line prefix. Require identical
    dynamic counts and argument widths. Never count a shared cleanup twice."""
    pc, caller, _, _ = code[idx]
    calls = [s.get(str(pc), [0]*3)[1] for s in counts]
    context = []
    pushes = []
    for prev, sym, text, _ in reversed(code[max(idx-24, 0):idx]):
        if sym != caller or re.match(r"^(?:b(?!tst|set|clr|chg)|db|jmp|jsr|rts)", text):
            break
        if [s.get(str(prev), [0]*3)[1] for s in counts] != calls:
            break
        m = PUSH.fullmatch(text)
        size = (4 if m[1] == "l" else 2) if m else 4 if text.startswith("pea ") else 0
        if not size:
            if "%sp@+" in text or "%sp@-" in text or text.endswith(",%sp"):
                break
            continue
        pushes.append(size)
        if size != args[len(pushes)-1][1]:
            break
        old = sum(s.get(str(prev), [0]*3)[2] for s in counts)
        # Estimate a register destination, retaining the source EA.
        # Favor neither move elimination nor spilling in the caller.
        replaced = max(4*sum(calls), old-(8 if size == 4 else 4)*sum(calls))
        context.append([prev, text, old, replaced])
        if len(pushes) == len(args):
            break
    if len(context) != len(args):
        return dict(caller=caller, pc=pc, calls=calls, partial=pushes)
    size = sum(pushes)
    cleanup = 0
    for post, sym, text, _ in code[idx+1:idx+5]:
        if sym != caller or text.startswith(("b", "db", "jmp", "jsr", "rts")):
            break
        if [s.get(str(post), [0]*3)[1] for s in counts] != calls:
            break
        if text in (f"addql #{size},%sp", f"lea %sp@({size}),%sp"):
            cleanup = sum(s.get(str(post), [0]*3)[2] for s in counts)
            break
        if "%sp@+" in text or "%sp@-" in text or text.endswith(",%sp"):
            break
    return dict(caller=caller, pc=pc, calls=calls, stack=context, cleanup=cleanup,
                savings=cleanup+sum(a-b for _, _, a, b in context))


def loads(code, key, args, counts):
    """Recognize constant-frame reads and follow a direct entry stub.
    Prices are ranking features only. Later uses may require transport."""
    off = 4
    slots = []
    for ty, n in args:
        slots.append((off, off+n))
        off += n
    entry = [(i, item) for i, item in enumerate(code) if item[1] == key]
    if not entry:
        return {}
    start = entry[0][0]
    index = {a: i for i, (a, _, _, _) in enumerate(code)}
    syms, frame, reads, temporary = [key], 0, [], None
    for ix in range(640):
        if start+ix >= len(code):
            break
        pc, sym, text, _ = code[start+ix]
        if sym != syms[-1]:
            break
        if ix < 4 and (m := re.fullmatch(r"bra[swl]? ([a-f\d]+) <[^>]+>", text)):
            dest = index.get(int(m[1], 16))
            if dest is not None and code[dest][1] != sym:
                syms.append(code[dest][1])
                start = dest-ix-1
                continue
        if text.startswith("moveml ") and text.endswith(",%sp@-"):
            if frame:
                break
            mask = text.split(",")[0].replace("%fp", "%a6")
            frame = 4*sum(1+int(v[-1])-int(v[0]) if len(v) == 2 else 1
                          for x in mask.split("/") for v in [re.findall(r"\d", x)])
        elif m := re.fullmatch(r"movel (%[da]\d),%sp@-", text):
            if temporary is not None:
                break
            temporary = (m[1], [s.get(str(pc), [0]*3)[1] for s in counts])
        elif m := re.fullmatch(r"movel %sp@\+,(%[da]\d)", text):
            if temporary != (m[1], [s.get(str(pc), [0]*3)[1] for s in counts]):
                break
            temporary = None
        elif text.startswith(("pea ", "jsr ", "bsr")) or "%sp@-" in text or text.endswith(",%sp"):
            break
        if temporary is None and (m := re.match(r"^\w+ (?:#-?\d+,)?%sp@\((\d+)\)", text)):
            rel = int(m[1])-frame
            hits = [j for j, (a, b) in enumerate(slots) if a <= rel < b]
            if not hits:
                continue
            n = sum(s.get(str(pc), [0]*3)[1] for s in counts)
            cost = sum(s.get(str(pc), [0]*3)[2] for s in counts)
            reads.append(dict(pc=pc, ins=text, slot=hits[0], offset=rel-slots[hits[0]][0],
                              site=n, each=cost//n))
    return dict(via=syms, reads=reads, frame=frame)


def mine(src, record):
    code = [(pc, *data) for pc, data in sorted(economy.identify(record).items())]
    counts = [record["suites"][s]["counts"] for s in SUITES]
    primitives, proto = declarations(src)
    choices = {}
    for name in primitives:
        sites = [(i, c) for i, c in enumerate(code) if (m := CALL.fullmatch(c[2])) and m[1] == name]
        if not sites:
            choices[name] = dict(skip="no executed direct call")
            continue
        if name not in proto:
            choices[name] = dict(skip="no supported prototype")
            continue
        args = proto[name]["args"]
        calls = [recover(code, i, args, counts) for i, c in sites]
        good = [r for r in calls if "stack" in r]
        total = [sum(r["calls"][j] for r in good) for j in range(3)]
        c = loads(code, name, args, counts)
        saving = sum(r["savings"] for r in good)
        # A single unguarded reload per argument at four clocks after
        # transport. Do not profit twice from multiple loads of a slot.
        seen = set()
        for load_ in c.get("reads", ()):
            slot = load_["slot"]
            if slot not in seen:
                saving += min(sum(total), load_["site"])*max(0, load_["each"]-4)
                seen.add(slot)
        source = site_map(src, name)
        problems = []
        if len(good) != len(sites):
            problems.append("incomplete call prefix")
        if len(seen) != len(args):
            problems.append("missing consumer")
        if "search.c" not in source:
            problems.append("outside search.c")
        if re.search(r"^\s*jmp\s+\w+", (src/"mac/m68k_hot.S").read_text().split("\n"+name+":", 1)[1].split(".size", 1)[0], re.M):
            problems.append("external tail")
        if any(c["caller"] not in ("ab_entry", "q_entry", "search_go") for c in calls):
            problems.append("unmapped caller")
        if sum("*" in ty for ty, _ in args) > 2 or sum("*" not in ty for ty, _ in args) > 2:
            problems.append("register budget")
        choices[name] = dict(**proto[name], calls=calls, total=total, source=source, callee=c,
                             estimate=saving, problems=problems)
    rank = sorted((k for k, r in choices.items() if not r.get("skip") and not r["problems"]),
                  key=lambda k: (-choices[k]["estimate"], k))
    return dict(choices=choices, rank=rank)


def route(player, path):
    record = delta.unpack(path)
    assert record["disk"] == base(player)[0]["jit"]["disk"]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, _ = extract(player, "local", Path(tmp)/"input")
        result = mine(src, record)
    print(player, result["rank"])
    for k, v in result["choices"].items():
        if "skip" not in v:
            print(k, v["total"], v["estimate"], v["source"], v["problems"])
    return dict(result, profile=digest(path), disk=record["disk"])


if __name__ == "__main__":
    guarded()
    OUT.mkdir(exist_ok=True)
    assert sys.argv[1:] == ["64"]
    save(OUT/"routing.json", route(PLAYER, P6/(PLAYER+"-pc.json.gz")))
