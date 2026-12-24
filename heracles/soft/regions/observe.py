"""PC-level counters in a private interpreter copy. No guest instrumentation."""
from contextlib import closing
import gzip
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"contracts"))
from arena import LAB, OUT as P3, PLAYER, WIDE, base, digest, edit, lab, load, save, sweep
from player import guarded

OUT = LAB/"build/soft/regions"
ROOT = LAB.parent
COUNT = """
unsigned p6_hits[1<<21];
unsigned long long p6_cost[1<<21];
unsigned short p6_opcode[1<<21];
unsigned p6_active;
static inline void p6_count(unsigned pc, unsigned op, long long clocks)
{
    if (p6_active && pc < 4194304) {
        pc >>= 1;
        ++p6_hits[pc];
        p6_opcode[pc] = op;
        p6_cost[pc] += clocks / kCycleScale;
    }
}
"""
CONTROL = """
        } else if (strcmp(cmd, "OBSERVE") == 0) {
            extern unsigned p6_hits[1<<21], p6_active;
            extern unsigned long long p6_cost[1<<21];
            memset(p6_hits, 0, sizeof p6_hits);
            memset(p6_cost, 0, sizeof p6_cost);
            p6_active = 1;
            printf("@@ OK\\n");
            fflush(stdout);
        } else if (strcmp(cmd, "COUNTS") == 0) {
            extern unsigned p6_hits[1<<21], p6_active;
            extern unsigned long long p6_cost[1<<21];
            extern unsigned short p6_opcode[1<<21];
            p6_active = 0;
            printf("@@");
            for (unsigned i=0; i<(1<<21); ++i)
                if (p6_hits[i]) printf(" %u:%u:%u:%llu", i*2, p6_opcode[i], p6_hits[i], p6_cost[i]);
            printf("\\n");
            fflush(stdout);
"""


def build(tmp):
    for name in ("src", "third_party/minem", "third_party/m68k_jit"):
        shutil.copytree(ROOT/name, tmp/name)
    shutil.copyfile(ROOT/"Makefile", tmp/"Makefile")
    inputs = {str(p.relative_to(tmp)): digest(p) for p in sorted(tmp.rglob("*")) if p.is_file()}
    f = tmp/"third_party/minem/src/MINEM68K.c"
    decl = "GLOBALVAR long long CM_ninsn = 0;"
    edit(f, decl, COUNT+decl)
    # Fast and corrected paths both execute here; the next instruction
    # may never start even after DecodeNextInstruction. Charge this one.
    site = "\t\tV_regs.CurDecOpY = y;"
    edit(f, site, site+"""
        unsigned p6_pc = m68k_getpc()-2, p6_op = CM_cur_op;
        long long p6_start = (long long)V_MaxCyclesToGo + V_regs.MoreCyclesToGo + Cycles;""")
    charge = "p6_count(p6_pc, p6_op, p6_start - V_MaxCyclesToGo - V_regs.MoreCyclesToGo);"
    site = "\t\t\tCM_ninsn++;\n\t\t\tDecodeNextInstruction"
    edit(f, site, "\t\t\tCM_ninsn++;\n\t\t\t"+charge+"\n\t\t\tDecodeNextInstruction")
    site = "\t\tDecodeNextInstruction(&d, &Cycles, &y);\n\n\t} while"
    edit(f, site, "\t\t"+charge+"\n"+site)
    site = '        } else if (strcmp(cmd, "TIME") == 0) {'
    edit(tmp/"src/main.c", site, CONTROL+site)
    sp.run(["make", "-s", "-j1"], cwd=tmp, check=True)
    return dict(inputs=inputs, instrument=digest(HERE/"observe.py"), executable=digest(tmp/"maxplus"))


def origin(worker, folder):
    pc, body = lab.binary(folder, "see_ge")
    raw = b"".join(worker._peek_bytes(i, 4096) for i in range(0, 4194304, 4096))
    # See_ge begins with 72 bytes of position-independent code. Match
    # additional independent anchors to exclude stale copies of a segment.
    anchor = body[:64]
    origins = []
    start = 0
    while (at := raw.find(anchor, start)) >= 0:
        origins.append(at-pc)
        start = at+2
    assert origins
    for symbol in ("nnue_eval_m68k", "nnue_refresh_m68k"):
        address, body = lab.binary(folder, symbol)
        origins = [b for b in origins if raw.startswith(body[:22], b+address)]
    assert origins
    return origins


def profile(folder, worker, player):
    bench = lab.bench
    original, panel = base(player)
    data, entries = sweep.dump(folder)
    indexed = {pc: (name, text) for pc, name, text in data}
    assert len(indexed) == len(data)
    lo, hi = min(indexed), max(indexed)
    anchors = origin(worker, folder)
    pc, _ = lab.binary(folder, "see_ge")
    record = {}
    engine = {}
    for suite, n, lines in lab.panel():
        rows = bench.trace(folder/"probe", n, lines)
        assert lab.hash_rows(rows) == panel["suites"][suite]["trace"]
        bench.guest.REF[suite] = rows
        assert worker._cmd("OBSERVE") == "@@ OK"
        ticks = bench.guest.drive(worker, suite, n, lines)
        counts = worker._cmd("COUNTS").split()
        assert counts[0] == "@@"
        seen = {a: (op, k, c) for a, op, k, c in (map(int, s.split(":")) for s in counts[1:])}
        delta, = [b for b in anchors if pc+b in seen]
        hits = {a-delta: v for a, v in seen.items() if lo <= a-delta <= hi}
        # Keep the raw measurements on a range failure. Adjudicate
        # outliers against the linked instruction in economy.py.
        assert all(k > 0 for _, k, c in hits.values())
        for a, (op, k, c) in hits.items():
            if not 4*k <= c <= 200*k:
                print("outside envelope", suite, hex(a), hex(op), k, c, indexed.get(a), flush=True)
        unpriced = sorted(hits.keys()-indexed.keys())
        for addr, (op, _, _) in hits.items():
            if addr in indexed:
                name, insn = indexed[addr]
                if addr not in engine:
                    engine[addr] = [name, insn, op]
                assert engine[addr][2] == op
        see = hits[pc][1]
        if player == PLAYER:
            assert see == load(HERE.parent/"paths/evidence/demand.json")["stats"][suite]["see"]
        clocks = sum(v[2] for v in hits.values())
        print(player, suite, "ticks", ticks, "live", hex(delta), "see", see, "PCs", len(hits),
              "unmatched", len(unpriced), "clocks", clocks, "share", clocks/(ticks*lab.TICK), flush=True)
        record[suite] = dict(ticks=ticks, trace=panel["suites"][suite]["trace"], live=delta,
                             unmatched=unpriced, clocks=clocks, counts=hits)
    return dict(player=player, disk=original["jit"]["disk"], suites=record, code=engine,
                targets=sorted(entries.intersection(engine)))


def run(player):
    lab.disks.inputs()
    OUT.mkdir(exist_ok=True)
    folder = P3/(player+"-p1-P3-base")
    ref = base(player)[0]["jit"]
    assert digest(folder/"tournament.dsk") == ref["disk"]
    assert digest(folder/"probe") == ref["host"] and lab.bench.application(folder) == ref["application"]
    path = OUT/(player+"-pc.json.gz")
    assert not path.exists()
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        source = Path(tmp)
        metadata = build(source)
        with closing(lab.bench.guest.HeraclesMacWorker(
                str(folder/"tournament.dsk"), maxplus_path=str(source/"maxplus"), core="interp")) as worker:
            assert worker.tt_bytes == 2097152
            data = profile(folder, worker, player)
    path.write_bytes(gzip.compress(json.dumps(dict(metadata=metadata, **data), separators=(",", ":")).encode(),
                                   mtime=0))
    print(path, digest(path))


if __name__ == "__main__":
    guarded()
    assert sys.argv[1:] in (["64"], ["112"])
    run(PLAYER if sys.argv[1] == "64" else WIDE)
