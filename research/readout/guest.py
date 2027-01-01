"""Measure an actual boot and verify the readout, accelerators and submissions."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from model import HERE, OUT, ROOT, original, packed, read
from compile import EXE

sys.path.insert(0, str(ROOT))
from floppy.check import Worker, APPL_ZONE, lab
from research.simple import check as reference


def hash_data(data):
    return hashlib.sha256(data).hexdigest()


def get_image(name):
    metadata = OUT / name / "guest.json"
    info = json.loads(metadata.read_text())
    disk = metadata.with_suffix(".dsk").read_bytes()
    assert len(disk) == 819200 and hash_data(disk) == info["disk_sha256"]
    return info, disk


def mirror(name, model):
    info, disk = get_image(name)
    bias, table, folds = packed(*(original() if not model else read(model)))
    if model:
        assert hash_data(model.read_bytes()) == info["model"]
    addresses = info["extra"]
    smoke = []
    with gzip.open(HERE.parent / "live/pilot.jsonl.gz", "rt") as f:
        positions = [lab.START] + [json.loads(line)["fen"] for line in f]
    env = dict(os.environ)
    if model:
        env["HERACLES_READOUT"] = str(model)
    commands = "".join(f"ucinewgame\nposition fen {fen}\neval\ngo nodes 4096\n" for fen in positions)
    host = subprocess.run([EXE, "--trace"], input=commands+"quit\n", text=True, env=env,
                          capture_output=True, check=True)
    values = [int(line.split()[1]) for line in host.stdout.splitlines() if line.startswith("eval ")]
    expected = [l.split()[-4:] for l in host.stderr.splitlines()]
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        path = folder / "test.dsk"
        for core in ("jit","interp"):
            path.write_bytes(disk)
            with closing(Worker(str(path), core=core)) as w:
                picture = w.screen(folder / "board.pbm")
                assert w.tt_bytes == 1048576
                edge, captures = (w.long(addresses[k]) for k in ("edge_bank","capture_bank"))
                # Third way follows 192 16-byte tags and 128 448-byte rows.
                third = w.long(captures + 192*16 + 128*448)
                assert edge and captures and third
                a = addresses["g_nnue_lut"]
                got = b"".join(w._peek_bytes(a+i, 4096) for i in range(0,len(table),4096))
                assert w._peek_bytes(addresses["NNUE_B1"], 16) == bias
                assert w._peek_bytes(addresses["g_nnue_b1"], 16) == bias
                assert got == table
                data = dict(core=core, screen=hash_data(picture), tt=w.tt_bytes,
                            heap_free=w.long(w.long(APPL_ZONE)+12), ready=w.ready, table=hash_data(got),
                            edge=edge, capture=captures, third=third)
                smoke.append(data)
                w.new_game()
                assert w.perft(4)[0] == 197281
                for i, (fen, v, exp) in enumerate(zip(positions, values, expected, strict=True)):
                    w.reset_snapshot()
                    w.new_game()
                    w.set_fen(fen)
                    assert w.eval_pos() == v, (i, fen, v)
                    r = w.search(0,0,max_nodes=4096)
                    got_move = [str(r[k]) for k in ("move","score","depth","nodes")]
                    assert got_move == exp, (i, fen, got_move, exp)
                data.update(positions=len(positions), scores=values, moves=expected)
                print(name, core, "free / ready / exact", data["heap_free"], w.ready, len(positions), flush=True)
    assert smoke[0]["screen"] == smoke[1]["screen"]
    return dict(name=name, disk=info["disk_sha256"], bytes_free=info["free_bytes"], folds=folds, smoke=smoke)


def suite(name, core, threads):
    """Original-score disks only: compare every result to the release suite."""
    info, disk = get_image(name)
    jobs = sorted(lab.groups(lab.MAIN+lab.SPECIAL), key=lambda g: -g[2]*len(g[4]))

    def partition(jobs):
        results = {}
        with TemporaryDirectory() as temp:
            path = Path(temp) / "test.dsk"
            path.write_bytes(disk)
            with closing(Worker(str(path),core=core)) as w:
                for key, i, cap, commands, expected in jobs:
                    results[key,i] = lab.drive(w,cap,commands,expected)
        return results

    rows = {}
    with ThreadPoolExecutor(threads) as pool:
        for segment in pool.map(partition, [jobs[i::threads] for i in range(threads)]):
            rows.update(segment)
    subsets, totals = lab.summary(rows)
    assert totals["searches"] == 299
    print(name, core, totals)
    return dict(name=name, core=core, disk=info["disk_sha256"], subsets=subsets, totals=totals,
                ticks={f"{k}/{i}":[t[-1] for t in v] for (k,i),v in sorted(rows.items())})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("name")
    p.add_argument("--model", type=Path)
    p.add_argument("--suite", choices=("jit","interp"))
    p.add_argument("--host-control",action="store_true")
    p.add_argument("-j", type=int, default=2)
    p.add_argument("--save", type=Path)
    args = p.parse_args()
    if args.host_control:
        reference.ENGINE = EXE
        os.environ["HERACLES_READOUT"] = str(OUT / "original.lut")
        os.environ["EXPECT_IDENTITY"] = "1"
        reference.main()
        del os.environ["EXPECT_IDENTITY"]
        del os.environ["HERACLES_READOUT"]
    if args.suite:
        results = suite(args.name, args.suite, args.j)
    else:
        results = mirror(args.name, args.model)
    if args.save:
        with args.save.open("xb") as stream:
            stream.write(gzip.compress(json.dumps(results, separators=(",",":")).encode(), mtime=0))
