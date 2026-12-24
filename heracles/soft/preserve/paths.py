"""P12c. Record execution from each actual private return to the next barrier."""
from collections import Counter
import json
from pathlib import Path
import re
import struct
import sys
import tempfile
from unittest.mock import patch

import demand as d
from demand import HERE, OUT, PLAYER, digest, lab, load, observe, save
sys.path.insert(0, str(HERE.parent/"callers"))
import restore_callers as parent
import factor

FILES = ("paths.md", "paths.py", "demand.py", "relax.py")
JMP = "jmp %a0@"


def pilot():
    records = parent.RECORDS
    assert digest(records/"hashes.json") == parent.HASH
    checksums = load(records/"hashes.json")
    def checked(name):
        assert digest(records/name) == checksums[name]
        return records/name
    assert digest(checked("protocol.json")) == d.P9
    profile = d.mine.delta.unpack(checked("77-pc.json.gz"))
    build = load(checked(PLAYER+"-77-built.json"))["build"]
    assert profile["disk"] == build["disk"]
    return profile, build


def rules(row):
    transitions, ops, targets, calls = {}, {}, set(), {}
    blocks = row["data"]["blocks"]
    for name in row["data"]["callers"]:
        block = blocks[name]
        _, graph = d.flow(block)
        transitions.update(graph)
        for i, (pc, text, raw) in enumerate(block):
            assert pc not in ops
            ops[pc] = text
            if m := d.PRIVATE.fullmatch(text):
                assert block[i+1][0] == pc+6
                calls[pc] = m[2]
            if text == JMP:
                assert name == "ab_entry" and raw == "4ed0"
                assert block[i-1][1:] == ["moveal %fp@(-484),%a0", "206efe1c"]
            if name == "ab_entry" and (m := re.fullmatch(r"movel #(\d+),%fp@\(-(?:450|484)\)", text)):
                target = int(m[1])
                if target in graph:
                    assert raw[:12] == f"2d7c{target:08x}"
                    targets.add(target)
    assert len(targets) == 8 and list(ops.values()).count(JMP) == 13
    assert set(calls) == {v["pc"] for v in row["report"]["sites"]}
    return transitions, ops, sorted(targets), calls


def instrument(tmp, row, slide):
    graph, ops, _, calls = rules(row)
    lo, hi = min(ops), max(ops)
    # 3 = stop the old record and arm a new one; 2 = opaque;
    # 1 = follow; 0 = outside the callers (including Mac interrupts).
    actions = [0]*((hi-lo)//2+1)
    for pc, (_, _, succ) in graph.items():
        actions[(pc-lo)//2] = 3 if pc in calls else 1 if succ or ops[pc] == JMP else 2
    decl = """
static const unsigned char p12_action[] = {ACTIONS};
unsigned p12_trace[1<<24], p12_n, p12_return, p12_live;
static inline void p12_put(unsigned x) {
    if (p12_n == (1<<24)) abort();
    p12_trace[p12_n++] = x;
}
static inline void p12_step(unsigned pc, unsigned result) {
    if (pc < LOW || pc > HIGH) return;
    unsigned action = p12_action[(pc-LOW)>>1];
    if (!action) return;
    if (p12_return == pc) {
        p12_live = 1;
        p12_return = 0;
        p12_put(result != 0);
    }
    if (p12_live) {
        p12_put(pc-SLIDE);
        if (action >= 2) {
            p12_put(~0u);
            p12_live = 0;
        }
    }
    if (action == 3) {
        if (p12_return) abort();
        p12_put(pc-SLIDE);
        p12_return = pc+6;
    }
}
""".replace("ACTIONS", ",".join(map(str, actions))).replace("LOW", str(lo+slide)).replace(
        "HIGH", str(hi+slide)).replace("SLIDE", str(slide))
    control = """
            extern unsigned p12_trace[], p12_n, p12_return, p12_live;
            static unsigned p12_suite;
            if (p12_live || p12_return || p12_suite >= 3 || sizeof(unsigned) != 4) abort();
            char output[4096];
            snprintf(output, sizeof output, "DIRECTORY/%u.trace", p12_suite++);
            FILE *dest = fopen(output, "wb");
            if (!dest || fwrite(p12_trace, 4, p12_n, dest) != p12_n || fclose(dest)) abort();
            p12_n = 0;
"""
    edit = observe.edit
    def change(path, old, new):
        if "unsigned p6_pc =" in new:
            new += "\n        if (p6_active) p12_step(p6_pc, V_regs.regs[0]);"
        edit(path, old, new)
    assert str(tmp).isascii() and '"' not in str(tmp) and "%" not in str(tmp)
    command = observe.CONTROL.replace("p6_active = 0;", control.replace("DIRECTORY", str(tmp))+"p6_active = 0;")
    with patch.multiple(observe, edit=change, COUNT=decl+observe.COUNT, CONTROL=command):
        return observe.build(tmp)


def paths(raw):
    assert sys.byteorder == "little"
    chunks = raw.split(b"\xff"*4)
    assert chunks.pop() == b""
    result = []
    for part, count in sorted(Counter(chunks).items()):
        pc, flag, *path = struct.unpack("<"+"I"*(len(part)//4), part)
        assert flag in (0, 1) and path[0] == pc+6
        result.append([pc, flag, path, count])
    return result


def run():
    d.guarded()
    factor.init()
    profile, build = pilot()
    p9 = factor.folder(PLAYER, "77")
    row = d.mine.delta.unpack(OUT/"p9.json.gz")
    assert row["data"] == d.capture(p9, profile, load(p9/"screen.json"))
    assert not (OUT/"trace.json").exists()
    protocol = dict(parent=parent.HASH, input=digest(OUT/"p9.json.gz"),
                    files={f: digest(HERE/f) for f in FILES})
    factor.fixed(OUT/"paths-lock.json", protocol)
    print("Protocol", digest(OUT/"paths-lock.json"), flush=True)
    slide, = {v["live"] for v in profile["suites"].values()}
    with tempfile.TemporaryDirectory(dir=OUT) as directory:
        tmp = Path(directory)
        meta = instrument(tmp, row, slide)
        assert meta["inputs"] == profile["metadata"]["inputs"]
        data = factor.capture(p9, tmp/"maxplus", meta, build)
        assert json.loads(json.dumps(data)) == dict(profile, metadata=meta)
        summaries = {}
        for i, (name, ref) in enumerate(profile["suites"].items()):
            file = tmp/f"{i}.trace"
            result = paths(file.read_bytes())
            visits = Counter()
            for pc, _, _, count in result:
                visits[pc] += count
            assert all(visits[t["pc"]] == t["visits"][i] for t in row["report"]["sites"])
            summaries[name] = dict(trace=ref["trace"], ticks=ref["ticks"], stream=digest(file), paths=result)
            print(name, len(result), "paths", sum(visits.values()), "calls", flush=True)
        save(OUT/"trace.json", dict(protocol=protocol, meta=meta, suites=summaries))


if __name__ == "__main__":
    assert not sys.argv[1:]
    run()
