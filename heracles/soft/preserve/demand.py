"""P12. Follow caller demand for the physical register file after a private call.

One bit per independently overwritten part (low byte, high byte of the
word, upper word). Unknown instructions, calls and indirect jumps are
barriers. A store to memory is never a definition of its source.
"""
from collections import defaultdict, deque
import gzip
import json
from pathlib import Path
import re
import subprocess as sp
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"returns"))
from traffic import (PLAYER, PIN, baseline, digest, economy, guarded, lab, load,
                     mine, observe, ports, read, save)

OUT = lab.LAB/"build/soft/preserve"
REGS = tuple("d"+str(n) for n in range(2, 8))+("a2", "a3", "a4")
ALL = (1 << (3*len(REGS)))-1
FIELDS = dict(b=1, w=3, l=7)
PRIVATE = re.compile(r"jsr ([0-9a-f]+) <p8_regs_(\w+)>")
BCC = re.compile(r"b(ra|eq|ne|hi|ls|cs|cc|ge|gt|le|lt|vs|vc|mi|pl)[sw] ([\da-f]+) <[^>]+>")
DBCC = re.compile(r"db\w+ %d\d,([a-f\d]+) <[^>]+>")
REG = re.compile(r"%([ad][0-7])")
P9 = "c925d4edca5ddf59561c2560a2556d60274380745a7f2968ae88261f9bdafb59"


def bits(r, size="l"):
    return FIELDS[size] << (REGS.index(r)*3) if r in REGS else 0


def mentions(op, size="l"):
    value = 0
    for m in REG.finditer(op):
        value |= bits(m[1], size)
    return value


def expand(mask):
    result = []
    for piece in mask.replace("%fp", "%a6").split("/"):
        first, *last = piece.split("-")
        if last:
            assert first[:2] == last[0][:2] and len(last) == 1
            result += [first[1]+str(i) for i in range(int(first[-1]), int(last[0][-1])+1)]
        else:
            result.append(first[1:])
    assert len(set(result)) == len(result) and all(REG.fullmatch("%"+r) for r in result)
    return result


def bitmap(mask):
    return sum(1 << (int(r[1])+8*(r[0] == "a")) for r in mask)


def effect(text, raw):
    """Reads, kills or None. Only explicitly modelled full definitions may kill."""
    op, _, fields = text.partition(" ")
    word = int(raw[:4], 16)
    if op == "moveml":
        if fields.endswith(",%sp@-"):
            mask = expand(fields.split(",")[0])
            assert word == 0x48e7 and int(raw[4:8], 16) == int(f"{bitmap(mask):016b}"[::-1], 2)
            return sum(bits(r) for r in mask), 0
        if m := re.fullmatch(r"(?:%fp@\(-\d+\)|%sp@\+),(.+)", fields):
            mask = expand(m[1])
            assert word in (0x4cdf, 0x4cee) and int(raw[4:8], 16) == bitmap(mask)
            return 0, sum(bits(r) for r in mask)
        return None
    if op in ("movel", "moveb", "movew", "moveal", "moveaw", "moveq", "lea",
              "clrb", "clrw", "clrl", "sne", "seq", "slt", "sgt"):
        if op.startswith("clr") or op.startswith("s"):
            src, dst = "", fields
        else:
            src, _, dst = fields.rpartition(",")
        size = op[-1] if op[-1] in FIELDS and op != "lea" else "l"
        reads = mentions(src, size if REG.fullmatch(src) else "l")
        if not REG.fullmatch(dst):
            return reads | mentions(dst), 0
        r = dst[1:]
        reg = int(r[-1])
        if op.startswith("move") and op != "moveq":
            assert word >> 12 == {"b": 1, "l": 2, "w": 3}[size]
            assert (word >> 9) & 7 == reg and (word >> 6) & 7 == int(r[0] == "a")
        elif op in ("moveq", "lea"):
            assert (word >> 9) & 7 == reg
            assert (word & 0xf100 == 0x7000 if op == "moveq" else word & 0xf1c0 == 0x41c0)
        elif op.startswith("clr"):
            assert word == {"b": 0x4200, "w": 0x4240, "l": 0x4280}[size]+reg
        else:
            assert word & 0xf0ff == 0x50c0+reg
            size = "b"
        return reads, bits(r, "l" if r[0] == "a" else size)
    if re.fullmatch(r"(?:add[aiq]?|sub[aiq]?|and[i]?|or[i]?|eor[i]?|cmp[ai]?|tst|neg|not|"
                    r"ext|lsl|lsr|asr|asl|mul[us])[bwl]|swap|btst|bset|unlk|pea", op):
        # Conservative: make the entire old operand live, including the
        # old destination of any partial or read-modify-write operation.
        return mentions(fields), 0
    return None


def flow(block):
    """Least backwards demand; fail closed on any missing successor."""
    entries = {pc for pc, *_ in block}
    rules, reverse = {}, defaultdict(set)
    for i, (pc, text, raw) in enumerate(block):
        succ = [block[i+1][0]] if i+1 < len(block) else [None]
        assert len(raw) % 4 == 0
        if match := BCC.fullmatch(text):
            target = int(match[2], 16)
            assert int(raw[0], 16) == 6
            assert target == pc+2+int.from_bytes(bytes.fromhex(raw)[1 if len(raw) == 4 else 2:], "big", signed=True)
            succ = ([target] if match[1] == "ra" else [*succ, target])
            rw = 0, 0
        elif match := DBCC.fullmatch(text):
            target = int(match[1], 16)
            assert target == pc+2+int.from_bytes(bytes.fromhex(raw)[2:], "big", signed=True)
            succ.append(target)
            rw = mentions(text), 0
        else:
            rw = effect(text, raw)
        if rw is None or not set(succ) <= entries:
            rules[pc] = ALL, 0, []
        else:
            rules[pc] = *rw, succ
            for dest in succ:
                reverse[dest].add(pc)
    todo = deque(reversed(rules))
    demand = dict.fromkeys(rules, 0)
    while todo:
        pc = todo.popleft()
        needs, kills, succ = rules[pc]
        new = needs
        for dest in succ:
            new |= demand[dest] & ~kills
        if new != demand[pc]:
            assert new | demand[pc] == new
            demand[pc] = new
            todo.extend(reverse[pc])
    return demand, rules


def confirm(rules, pc, reg):
    """Independent forward may-use search on the same checked transitions."""
    todo = [(pc, bits(reg))]
    seen = set()
    while todo:
        pair = todo.pop()
        if pair in seen:
            continue
        seen.add(pair)
        i, live = pair
        read_mask, kills, succ = rules[i]
        if read_mask & live:
            return False
        if live & ~kills:
            todo.extend((j, live & ~kills) for j in succ)
    return True


def capture(d, profile, panel):
    economy.validate(d, profile)
    assert panel["build"]["disk"] == profile["disk"] == digest(d/"mac.dsk")
    code, _ = observe.sweep.dump(d)
    rows = defaultdict(list)
    for pc, s, op in code:
        rows[s].append((pc, op))
    starts = {int(m[1], 16): m[2] for _, _, op in code if (m := PRIVATE.fullmatch(op))}
    callers = sorted({s for _, s, op in code if PRIVATE.fullmatch(op)})
    assert len(starts) == 3 and set(callers) == {"ab_entry", "q_entry", "search_go"}
    elf = d/"heracles/build/cmake/Heracles.code.bin.gdb"
    symbols = {int(f[0], 16): f[-1][8:] for l in sp.check_output(["nm", "-n", elf], text=True).splitlines()
               if len(f := l.split()) == 3 and f[-1].startswith("p8_regs_")}
    assert starts == symbols
    bones = {}
    for s in (*callers, *starts.values(), "make_move_fast"):
        a, raw = lab.binary(d, s)
        seq = rows[s]
        assert seq[0][0] == a
        block = []
        for (pc, op), (end, _) in zip(seq, [*seq[1:], (a+len(raw), "")]):
            assert a <= pc < end <= a+len(raw)
            block.append([pc, op, raw[pc-a:end-a].hex()])
        bones[s] = block
    return dict(blocks=bones, callers=callers, elf=digest(elf), disk=profile["disk"],
                ticks=panel["ticks"] if "limit" not in profile["suites"]["ordinary"] else None)


def inspect(data, profile):
    assert profile["disk"] == data["disk"]
    blocks = data["blocks"]
    counts = [v["counts"] for v in profile["suites"].values()]
    def freq(pc, unit=None):
        result = []
        for c in counts:
            _, n, clocks = c.get(str(pc), [0, 0, 0])
            assert unit is None or n*unit == clocks
            result.append(n)
        return result
    def add(*rows):
        return list(map(sum, zip(*rows, strict=True)))
    sites, masks, ledger = [], {}, {}
    for s in data["callers"]:
        block = blocks[s]
        demand, rules = flow(block)
        for i, (pc, text, raw) in enumerate(block):
            if not (m := PRIVATE.fullmatch(text)):
                continue
            name = m[2]
            assert raw[:4] == "4eb9" and int(raw[4:], 16) == int(m[1], 16)
            start = block[i+1][0]
            assert start == pc+6
            dead = []
            for r in REGS:
                ok = not (demand[start] & bits(r))
                assert ok == confirm(rules, start, r)
                if ok:
                    dead.append(r)
            sites.append(dict(pc=pc, target=int(m[1], 16), caller=s, name=name, visits=freq(pc, 20),
                              dead=dead, demand=demand[start]))
    for name in sorted({v["name"] for v in sites}):
        inputs = [v for v in sites if v["name"] == name]
        target, = {v["target"] for v in inputs}
        body = blocks[name]
        blocks_used = [body]
        if name == "make_move_search":
            blocks_used.append(blocks["make_move_fast"])
        saves = [(pc, op, raw) for block in blocks_used for pc, op, raw in block
                 if op.startswith("moveml ") and op.endswith(",%sp@-")]
        restores = [(pc, op, raw) for block in blocks_used for pc, op, raw in block
                    if op.startswith("moveml %sp@+,")]
        assert len(saves) == len(blocks_used) and restores
        mask, = {tuple(expand(op.split()[1].split(",")[0])) for _, op, _ in saves}
        assert all(expand(op.split(",")[1]) == list(mask) for _, op, _ in restores)
        assert all(effect(op, raw) is not None for _, op, raw in saves+restores)
        assert mask and target <= saves[0][0]
        if target != saves[0][0]:
            assert name == "see_ge" and saves[0][0] == target+10
            assert "".join(v for pc, _, v in body if target <= pc < target+10) == "0800000b670470014e75"
            assert not any(freq(target+6))
        public = [freq(block[0][0]) for block in blocks_used]
        private = add(*(v["visits"] for v in inputs))
        entered = add(private, public[0])
        assert entered == freq(target)
        all_entries = add(private, *public)
        assert add(*(freq(pc, 8+8*len(mask)) for pc, *_ in saves)) == all_entries
        assert add(*(freq(pc, 12+8*len(mask)) for pc, *_ in restores)) == all_entries
        masks[name] = sorted(set(mask) & set(REGS))
        ledger[name] = dict(public=add(*public), private=private, mask=list(mask),
                            gross=(16*len(mask)+20)*sum(all_entries),
                            movable=16*len(masks[name])*sum(private))
        for v in inputs:
            v["dead"] = sorted(set(v["dead"]) & set(mask))
    return sites, ledger


def optimize(sites, field):
    groups = defaultdict(list)
    for site in sites:
        key = site["name"]
        if field:
            key += "/"+str(site[field])
        groups[key].append(site)
    result = {}
    for k, group in sorted(groups.items()):
        common = set.intersection(*(set(v["dead"]) for v in group))
        visits = list(map(sum, zip(*(v["visits"] for v in group), strict=True)))
        result[k] = dict(drop=sorted(common), visits=visits, clocks=[16*len(common)*n for n in visits])
    return dict(groups=result, total=sum(sum(r["clocks"]) for r in result.values()))


def score(data, profile):
    start = time.process_time_ns()
    sites, ledger = inspect(data, profile)
    levels = {name: optimize(sites, f) for name, f in (("kernel", None), ("caller", "caller"), ("site", "pc"))}
    ns = time.process_time_ns()-start
    print("CPU ns", ns, "private opportunities", ledger)
    for name, level in levels.items():
        print(name, level["total"], {k: v["drop"] for k, v in level["groups"].items()})
    prices = [v["total"] for v in levels.values()]
    assert prices == sorted(prices)
    return dict(ledger=ledger, levels=levels, sites=sites), ns


def run():
    guarded()
    OUT.mkdir(exist_ok=True)
    key = sys.argv[1]
    if key == "p8":
        profile = baseline()
        d = mine.OUT/(PLAYER+"-p1-P8-three")
        panel = read(ports, PLAYER+"-three-panel")["panel"]
    else:
        assert key == "p9"
        lock = load(OUT/"lock.json")
        assert all(digest(HERE/file) == h for file, h in lock["files"].items())
        folder = OUT.parent/"callers"
        assert digest(folder/"protocol.json") == P9
        d = folder/(PLAYER+"-p1-P9-77")
        assert digest(d/"prices.json") == load(folder/"prediction.json")["inputs"]["77"]
        assert digest(d/"short.json.gz") == load(d/"prices.json")["profile"]
        assert digest(d/"measured.json") == load(folder/"choice.json")["files"]["77"]
        profile = mine.delta.unpack(d/"short.json.gz")
        panel = load(d/"measured.json")["panel"]
    data = capture(d, profile, panel)
    report, ns = score(data, profile)
    result = dict(data=data, report=report, cpu_ns=ns)
    payload = gzip.compress(json.dumps(result, separators=(",", ":")).encode(), mtime=0)
    if sys.argv[2:] == ["freeze"]:
        path = OUT/(key+".json.gz")
        assert not path.exists()
        path.write_bytes(payload)
        if key == "p8":
            files = {f: digest(HERE/f) for f in ("plan.md", "demand.py")}
            save(OUT/"lock.json", dict(files=files, profile=PIN, parent=ports.HASH, p9=P9, p8=digest(path)))
            print("Locked", digest(OUT/"lock.json"))
    else:
        assert len(sys.argv) == 2 and key == "p8"


if __name__ == "__main__":
    run()
