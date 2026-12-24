"""Discover internal calls and masked decisions; collect value histograms in a private core."""
from collections import Counter
from contextlib import closing
from pathlib import Path
import re
import sys
import tempfile
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/name) for name in ("ports", "compose")]
import restore_ports as ports
from restore_compose import PLAYER, WIDE, digest, load, read
import mine
from mine import guarded, lab, delta, economy, save
import observe

OUT = mine.OUT.parent/"returns"
PROFILES = ports.HERE/"profiles"
PIN = "c44c8a33609fa8404d2cf59205841e01b5c33e98af6217c2459e82517581e854"


def baseline():
    file = PROFILES/"three-pc.json.gz"
    assert digest(PROFILES/"hashes.json") == PIN
    assert digest(file) == load(PROFILES/"hashes.json")[file.name]
    r = delta.unpack(file)
    assert r["disk"] == read(ports, PLAYER+"-three")["result"]["jit"]["disk"]
    return r


def candidates(r):
    code = economy.identify(r)
    def weight(pc):
        return [v["counts"].get(str(pc), (0, 0))[1] for v in r["suites"].values()]
    jumps, decisions = {}, []
    for pc, (s, text, _) in sorted(code.items()):
        if m := re.fullmatch(r"(?:bsr[swl]?|jsr) ([\da-f]+) <([\w.]+)>", text):
            addr = int(m[1], 16)
            if addr in code and code[addr][0] == s:
                leaf = jumps.setdefault(m[2], dict(symbol=s, pc=addr, calls=[], recursive=s == m[2]))
                leaf["calls"].append(dict(pc=pc, weights=weight(pc)))
        if not (m := re.fullmatch(r"andiw #(-?\d+),(%d\d)", text)):
            continue
        mask, tmp = int(m[1]) & 65535, m[2]
        if mask.bit_count() > 8:
            continue
        tests, addr = [], pc+4
        while addr in code and addr+4 in code:
            cmp = re.fullmatch(r"cmpiw #(-?\d+),"+tmp, code[addr][1])
            cond = re.fullmatch(r"beqs ([\da-f]+) <([\w.]+)>", code[addr+4][1])
            if not cmp or not cond or (tests and cond[2] != dest):
                break
            dest = cond[2]
            tests.append(int(cmp[1]) & 65535)
            addr += 6
        if tests and all(v & mask == v for v in tests):
            decisions.append(dict(pc=pc+4, symbol=s, mask=mask, temp=tmp, tests=tests,
                                  dest=dest, weights=weight(pc+4)))
    for row in jumps.values():
        row["visits"] = sum(sum(v["weights"]) for v in row["calls"])
    return dict(calls=dict(sorted(jumps.items(), key=lambda a: -a[1]["visits"])), masks=decisions)


def instrument(tmp, sites, slide):
    # Probe the operand *after* AND and before the first comparison.
    # The P6 counters also run so the entire reached PC stream can be checked.
    hook = "\n".join(f"        if (p6_pc == {slide+site['pc']}) ++p10[{i}][V_regs.regs[{site['temp'][-1]}] & 65535];"
                     for i, site in enumerate(sites))
    declaration = f"unsigned p10[{len(sites)}][65536];\n"
    control = """
        } else if (strcmp(cmd, "MASKS") == 0) {
            extern unsigned p10[NUM][65536];
            printf("@@");
            for (unsigned i=0; i<NUM; ++i)
                for (unsigned j=0; j<65536; ++j)
                    if (p10[i][j]) printf(" %u:%u:%u", i, j, p10[i][j]);
            memset(p10, 0, sizeof p10);
            printf("\\n");
            fflush(stdout);
""".replace("NUM", str(len(sites)))
    edit = observe.edit
    def update(path, old, new):
        if "unsigned p6_pc =" in new:
            new += "\n        if (p6_active) {\n"+hook+"\n        }"
        edit(path, old, new)
    with patch.multiple(observe, COUNT=declaration+observe.COUNT, CONTROL=control+observe.CONTROL, edit=update):
        meta = observe.build(tmp)
    return dict(meta, sampler=digest(HERE/"traffic.py"))


def check(r, trial):
    assert trial["inventory"] == candidates(r) and trial["disk"] == r["disk"]
    assert trial["meta"]["inputs"] == r["metadata"]["inputs"]
    assert trial["meta"]["sampler"] == digest(HERE/"traffic.py")
    for j, (suite, old) in enumerate(r["suites"].items()):
        t = trial["suites"][suite]
        assert t["trace"] == old["trace"]
        for site, values in zip(trial["inventory"]["masks"], t["histograms"], strict=True):
            assert sum(values.values()) == site["weights"][j]
            assert all(int(v) & site["mask"] == int(v) for v in values)
            pc = site["pc"]
            n = site["weights"][j]
            for v in site["tests"]:
                assert old["counts"].get(str(pc), [0, 0])[1] == n
                cost = old["counts"].get(str(pc+4), [0, 0, 0])[2]
                assert cost == n*8+values.get(str(v), 0)*2
                n -= values.get(str(v), 0)
                pc += 6


def run():
    lab.disks.inputs()
    parent = baseline()
    inventory = candidates(parent)
    print(inventory, flush=True)
    d = mine.OUT/(PLAYER+"-p1-P8-three")
    assert digest(d/"mac.dsk") == parent["disk"]
    assert digest(d/"probe") == read(ports, PLAYER+"-three-panel")["panel"]["host"]
    economy.validate(d, parent)
    slide, = {row["live"] for row in parent["suites"].values()}
    suites = {}
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        path = Path(tmp)
        meta = instrument(path, inventory["masks"], slide)
        with closing(lab.bench.guest.HeraclesMacWorker(str(d/"mac.dsk"), maxplus_path=str(path/"maxplus"),
                                                       core="interp")) as worker:
            assert worker.tt_bytes == 2097152 and slide in observe.origin(worker, d)
            for suite, n, lines in lab.panel():
                ref = parent["suites"][suite]
                rows = lab.bench.trace(d/"probe", n, lines)
                assert lab.hash_rows(rows) == ref["trace"]
                lab.bench.guest.REF[suite] = rows
                assert worker._cmd("OBSERVE") == "@@ OK"
                ticks = lab.bench.guest.drive(worker, suite, n, lines)
                result = worker._cmd("COUNTS").split()
                assert result[0] == "@@"
                live = {str(a-slide): [op, k, c] for a, op, k, c in (map(int, s.split(":")) for s in result[1:])}
                lo, hi = min(map(int, parent["code"])), max(map(int, parent["code"]))
                assert {a: v for a, v in live.items() if lo <= int(a) <= hi} == ref["counts"]
                masks = worker._cmd("MASKS").split()
                assert masks[0] == "@@"
                histograms = [{} for _ in inventory["masks"]]
                for line in masks[1:]:
                    i, value, count = line.split(":")
                    histograms[int(i)][value] = int(count)
                suites[suite] = dict(trace=ref["trace"], ticks=ticks, histograms=histograms)
                print(suite, histograms, flush=True)
    result = dict(meta=meta, disk=parent["disk"], inventory=inventory, suites=suites)
    check(parent, result)
    save(OUT/"traffic.json", result)


if __name__ == "__main__":
    guarded()
    OUT.mkdir(exist_ok=True)
    assert not (OUT/"traffic.json").exists()
    run()
