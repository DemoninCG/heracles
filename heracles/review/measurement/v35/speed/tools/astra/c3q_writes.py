"""Check logical node, address, value and order of n_c3q evaluation-cache writes.

Set SUITES=$PWD/suites-c3q.json from build/fast35 and use the lab Python:
  python -B out/astra-checks/c3q_writes.py out/BUILD             # sample
  python -B out/astra-checks/c3q_writes.py out/BUILD --full -j 6

Needs ref37 and the c3q_cache.py snapshots. Only temporary copies of the
frozen C engine and emulator are instrumented. Each side's writes must
reconstruct its own final RAM. Both views of the cache are big endian.
"""
import argparse
import json
from multiprocessing import Pool
import os
from pathlib import Path
import shutil
import struct
import subprocess as sp
from tempfile import TemporaryDirectory
import zlib

from c3q_cache import MAIN, EXTRA, ROOT, REF, SIZE, HEADER, FLAGS, lab, digest
from check import replace
from writes import EVENT, instrument, runpart


def compile_reference(tmp, sources):
    eng = tmp / "engine"
    shutil.copytree(REF / "heracles-3.5/engine", eng)
    probe = tmp / "probe_1mb.c"
    shutil.copyfile(REF / probe.name, probe)
    assert sources == {f.name: digest(f) for f in [probe, *sorted(eng.iterdir())]
                       if f.is_file() and f.suffix in (".c", ".h")}
    assert digest(eng / "nnue_data_v33.h") == HEADER
    replace(eng / "eval.c", "EvalEntry g_eval_tt[EVAL_TT_SIZE];", """
EvalEntry g_eval_tt[EVAL_TT_SIZE];
static void log_entry(uint32_t offset, uint16_t key, uint16_t score);""")
    replace(eng / "eval.c", "        ee->score = (int16_t)sc;", """
        ee->score = (int16_t)sc;
        log_entry((ee - g_eval_tt) * sizeof(*ee), ee->key16, (uint16_t)ee->score);""")
    replace(probe, "int main(int argc, char **argv)", """
static void log_entry(uint32_t offset, uint16_t key, uint16_t score) {
    uint32_t n = node_count();
    const uint32_t words[] = {n, offset, key, n, offset + 2, score};
    if (fwrite(words, sizeof(words), 1, stderr) != 1) abort();
}
int main(int argc, char **argv)""")
    replace(probe, "        search_go(&b, &lim, &res);", """
        search_go(&b, &lim, &res);
        const uint32_t end[] = {UINT32_MAX, UINT32_MAX, UINT32_MAX};
        if (fwrite(end, sizeof(end), 1, stderr) != 1) abort();""")
    sp.run(["gcc", *FLAGS, "-I", eng, probe, "-o", tmp / "probe"], check=True)


def prepare(tmp, jobs, manifest):
    """Restart the shadow at a new root, carry it across played moves."""
    compile_reference(tmp, manifest["sources"])
    word = struct.Struct(">H")
    transfers = searches = 0
    for key in dict.fromkeys(g[0] for g in jobs):
        subset = [g for g in jobs if g[0] == key]
        cap, = {g[2] for g in subset}
        text = "".join(line + "\n" for g in subset for line in g[3])
        result = sp.run([tmp / "probe", str(cap)], input=text.encode(), capture_output=True, check=True)
        assert result.stdout.decode().splitlines() == [line for g in subset for line in g[4]]
        chunks = iter(result.stderr.split(b"\xff" * EVENT.size))
        for _, i, _, _, expected in subset:
            ram = bytearray(SIZE)
            for j, line in enumerate(expected):
                data = next(chunks)
                assert len(data) % (2 * EVENT.size) == 0
                previous, total = 0, int(line.split()[-1])
                for node, offset, value in EVENT.iter_unpack(data):
                    assert previous <= node <= total and offset % 2 == 0
                    word.pack_into(ram, offset, value)
                    previous = node
                name = f"{key}-{i}-{j}.z"
                ref = ROOT / "cache" / name
                assert digest(ref) == manifest["snapshots"][name]
                assert ram == zlib.decompress(ref.read_bytes()), name
                (tmp / name).write_bytes(zlib.compress(data, 1))
                transfers += len(data) // EVENT.size
                searches += 1
        assert list(chunks) == [b""]
    print(f"Frozen C: {searches:,} traces, {transfers:,} transfers; all snapshots reconstructed", flush=True)
    return searches, transfers


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("build", type=Path)
    p.add_argument("--full", action="store_true", help="interpreter on all selected searches")
    p.add_argument("--set", choices=("all", "original", "heldout"), default="all")
    p.add_argument("-j", type=int, choices=range(1, 7), default=1)
    args = p.parse_args()
    if not __debug__ or Path(os.environ.get("SUITES", "")).resolve() != MAIN.resolve():
        p.error(f"Enable assertions and set SUITES to {MAIN}")
    ref = json.loads((ROOT / "cache/manifest.json").read_text())
    assert ref["flags"] == FLAGS
    assert ref["metadata"] == dict(ordinary_and_special=digest(MAIN), heldout=digest(EXTRA), weights=HEADER)
    original, extra = [json.loads(f.read_text()) for f in (MAIN, EXTRA)]
    suites = {"all": original + extra, "original": original, "heldout": extra}[args.set]
    lab.suites = lambda: suites
    keys = [s["key"] for s in suites]
    groups = lab.groups(keys)
    groups.sort(key=lambda g: -len(g[4]) * g[2])
    if not args.full:
        groups = [next(g for g in groups if g[0] == k) for k in keys]
    with TemporaryDirectory(dir=ROOT) as work:
        tmp = Path(work)
        want = prepare(tmp, groups, ref)
        instrument(tmp, args.j)
        tasks = [(tmp, args.build.resolve(), tmp, groups[i::args.j], False) for i in range(args.j)]
        with Pool(args.j) as pool:
            counts = pool.map(runpart, tasks)
        searches, writes, nodes, ticks = map(sum, zip(*counts))
        assert (searches, writes) == want and writes > 0
        print(f"{args.build.name}: {searches:,} exact, {nodes:,} nodes, {ticks:,} ticks, "
              f"{writes:,} transfers identical (node, byte offset, word and order)")


if __name__ == "__main__":
    main()
