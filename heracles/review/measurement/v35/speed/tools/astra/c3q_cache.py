"""Compare n_c3q search results and every cache byte to frozen C.

From build/fast35 with SUITES=$PWD/suites-c3q.json and the lab Python:
  python -B out/astra-checks/c3q_cache.py --record
  python -B out/astra-checks/c3q_cache.py out/BUILD --set heldout -j 1

Reference generation needs ref37 from oracle37.py. The 299 and 2,000
search suites and their frozen traces are never modified. Recording does
not run the guest. Testing needs only the two suites and saved snapshots.
"""
import argparse
from array import array
import hashlib
import json
from multiprocessing import Pool
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
import zlib

from check import FAST, HERE, lab

sys.path.insert(0, str(HERE.parent / "astra-heldout"))
import heldout

MAIN = FAST / "suites-c3q.json"
EXTRA = HERE.parent / "heldout-c3q/suites.json"
ROOT = HERE.parent / "astra-c3q-cache"
REF = FAST / "ref37"
HEADER = "8d78d2a14d4ac7bcf8f4cf0abbfebefca71179d7443b984ef129294b093143cd"
FLAGS = ["-O3", "-std=c99", "-DRELEASE_PROBE", "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31"]
SIZE = 524288


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compile_probe(tmp):
    eng = tmp / "engine"
    shutil.copytree(REF / "heracles-3.5/engine", eng)
    assert digest(eng / "nnue_data_v33.h") == HEADER
    probe = REF / "probe_1mb.c"
    text = probe.read_text()
    point = "        search_go(&b, &lim, &res);"
    assert text.count(point) == 1
    # Leave the trace on stdout unchanged. stderr carries successive raw
    # host tables. Any diagnostic text will also trip the length check.
    src = tmp / "probe.c"
    src.write_text(text.replace(point, point + """
        _Static_assert(sizeof(g_eval_tt) == 524288 && sizeof(EvalEntry) == 4, "cache layout");
        if (fwrite(g_eval_tt, sizeof(g_eval_tt), 1, stderr) != 1) return 7;"""))
    sp.run(["gcc", *FLAGS, "-I", eng, src, "-o", tmp / "probe"], check=True)
    return {f.name: digest(f) for f in [probe, *sorted(eng.iterdir())]
            if f.is_file() and f.suffix in (".c", ".h")}


def record(suites, metadata):
    ROOT.mkdir(exist_ok=True)
    target = ROOT / "cache"
    if target.exists():
        raise SystemExit(f"Already recorded: {target}. Will not replace an existing reference.")
    with TemporaryDirectory(dir=ROOT) as work:
        tmp = Path(work)
        sources = compile_probe(tmp)
        output = tmp / "cache"
        output.mkdir()
        checks = {}
        live = 0
        for s in suites:
            proc = sp.run([tmp / "probe", str(s["nodes"])], capture_output=True, check=True,
                          input=("\n".join(s["lines"]) + "\n").encode())
            assert proc.stdout.decode().splitlines() == s["expected"], s["key"]
            assert len(proc.stderr) == SIZE * len(s["expected"])
            offset = 0
            for key, i, cap, lines, expected in lab.groups([s["key"]]):
                for j, _ in enumerate(expected):
                    # Keys and scores are two separate words. Preserve
                    # their order when converting to the big-endian guest.
                    words = array("H", proc.stderr[offset:offset+SIZE])
                    assert words.itemsize == 2
                    if sys.byteorder == "little":
                        words.byteswap()
                    data = words.tobytes()
                    keys = data[1::4]
                    assert keys.translate(heldout.KEY_OK).count(1) == len(keys)
                    live += len(keys) - keys.count(0)
                    name = f"{key}-{i}-{j}.z"
                    path = output / name
                    path.write_bytes(zlib.compress(data, 1))
                    checks[name] = digest(path)
                    offset += SIZE
            assert offset == len(proc.stderr)
        assert len(checks) == 2299
        (output / "manifest.json").write_text(json.dumps(dict(
            metadata=metadata, sources=sources, flags=FLAGS, live_entries=live,
            snapshots=checks), sort_keys=True, indent=2) + "\n")
        output.rename(target)
    print(f"{len(checks):,} frozen C traces matched; 512 KiB snapshots saved, {live:,} live entries")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("build", nargs="?", type=Path)
    p.add_argument("--record", action="store_true")
    p.add_argument("--set", choices=("all", "original", "heldout"), default="all")
    p.add_argument("--core", choices=("jit", "interp"), default="jit")
    p.add_argument("-j", type=int, choices=range(1, 7), default=1)
    p.add_argument("--json", type=Path)
    a = p.parse_args()
    if not __debug__ or a.record == bool(a.build) or a.record and (a.set != "all" or a.json):
        p.error("Enable assertions and supply either --record or a build folder")
    if Path(os.environ.get("SUITES", "")).resolve() != MAIN.resolve():
        p.error(f"Set SUITES to {MAIN}")
    original, extra = [json.loads(p.read_text()) for p in (MAIN, EXTRA)]
    assert [sum(len(s["expected"]) for s in group) for group in (original, extra)] == [299, 2000]
    suites = original + extra
    assert len({s["key"] for s in suites}) == len(suites)
    lab.suites = lambda: suites
    meta = dict(ordinary_and_special=digest(MAIN), heldout=digest(EXTRA), weights=HEADER)
    if a.record:
        record(suites, meta)
        return
    heldout.CACHE = ROOT / "cache"
    marker = heldout.CACHE / "manifest.json"
    reference = json.loads(marker.read_text())
    assert reference["metadata"] == meta, "reference inputs changed"
    group = {"all": suites, "original": original, "heldout": extra}[a.set]
    groups = lab.groups([s["key"] for s in group])
    for key, i, cap, lines, expected in groups:
        for j in range(len(expected)):
            name = f"{key}-{i}-{j}.z"
            assert digest(heldout.CACHE / name) == reference["snapshots"][name], name
    groups.sort(key=lambda x: -x[2] * len(x[4]))
    tasks = [(a.build.resolve(), a.core, False, groups[i::a.j]) for i in range(a.j)]
    rows, errors, live = {}, [], 0
    with Pool(a.j) as pool:
        for subset, entries, failures in pool.map(heldout.part, tasks):
            rows.update(subset)
            errors.extend(failures)
            live += entries
    assert len(rows) == len(groups)
    by_suite, total = lab.summary(rows)
    assert total["searches"] == sum(len(s["expected"]) for s in group)
    print(f"{a.set}: {total['searches']:,} exact, {total['nodes']:,} nodes, {total['ticks']:,} ticks; "
          f"512 KiB snapshots vs frozen C: {live:,} live entries, {len(errors)} mismatches")
    if a.json:
        result = dict(reference=digest(marker), candidate=digest(a.build / "mac.dsk"), core=a.core,
                      total=total, by_suite=by_suite, live_entries=live, cache_errors=errors,
                      rows={f"{k}/{i}": v for (k, i), v in sorted(rows.items())})
        with a.json.open("x") as f:
            json.dump(result, f, indent=1)
            f.write("\n")
    if errors:
        raise AssertionError(errors[:15])
    if a.set == "all":
        assert live == reference["live_entries"]


if __name__ == "__main__":
    main()
