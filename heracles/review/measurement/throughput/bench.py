"""Throughput benchmark: replay recorded D1 games with W worker processes.

Every replayed game must equal its record exactly (same seats, heads, opening
and fixed counts), so the benchmark doubles as a determinism check: running
games side by side, or under another power profile, must not change one move.

Use (only under mguard.py):
  python -B bench.py OUT.jsonl SECONDS STAGE CPUS
  STAGE  mid  = 1,200 recorded 16,384-count games (descent mid + calib-mid)
         deep = 640 recorded 98,304-count games (descent deep + calib-deep)
  CPUS   comma list of logical CPUs, one pinned worker each, or "any:W" for
         W unpinned workers

Writes one JSON header line, then one line per finished game:
  [worker, cpu, job, record, row, colours, t0, t1, cpu_seconds, counts, identical]
Games still running at the deadline are killed and not recorded. If the
guard's monitor (this process's parent) disappears, all workers are killed:
no temperature monitor, no work.
"""
import gzip
import json
import os
import random
import signal
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DESCENT = HERE.parent/"descent"
sys.path.insert(0, str(HERE.parent/"resolution"))
import chess  # noqa: E402
from searches import compile_seats, setup  # noqa: E402
from matches import play  # noqa: E402
from mguard import PROFILE, inside  # noqa: E402

SOURCES = {"mid": (("mid.json.gz", "packages.json.gz"), ("calib-mid.json.gz", "calib.json.gz")),
           "deep": (("deep.json.gz", "packages.json.gz"), ("calib-deep.json.gz", "calib.json.gz"))}


def load(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def jobs(stage):
    out, count, x = [], set(), None
    for record, heads in SOURCES[stage]:
        d = load(DESCENT/record)
        arms = load(DESCENT/heads)["arms"]
        x = x or arms["X"]["head"]
        assert arms["X"]["head"] == x, "X heads differ between files"
        count.add(d["count"])
        for k, other, row, moves, pair in d["matches"]:
            assert other == "X"
            for colours, game in zip(((k, "X"), ("X", k)), pair):
                out.append((record, row, colours, moves, game, arms))
    assert len(count) == 1
    random.Random(20261219).shuffle(out)
    return out, count.pop()


def replay(seats, job, n):
    record, row, colours, moves, game, arms = job
    live = [setup(seats, arms, a, c) for c, a in enumerate(colours)]
    got = json.loads(json.dumps(play(live, moves, (n, n))))
    return got == game, sum(t[3] for t in got[2])


def worker(i, cpu, offset, todo, seats, n, deadline, path):
    if cpu is not None:
        os.sched_setaffinity(0, {cpu})
    with path.open("w", buffering=1) as out:
        j = offset
        while time.monotonic() < deadline:
            job = todo[j % len(todo)]
            t0, c0 = time.monotonic(), time.process_time()
            same, counts = replay(seats, job, n)
            t1, c1 = time.monotonic(), time.process_time()
            out.write(json.dumps([i, cpu, j % len(todo), job[0], job[1], list(job[2]),
                                  round(t0, 4), round(t1, 4), round(c1-c0, 4), counts, same])+"\n")
            j += 1


def main(dest, seconds, stage, cpus):
    assert not dest.exists()
    ceiling = inside()
    monitor = os.getppid()
    if cpus.startswith("any:"):
        pins = [None]*int(cpus[4:])
    else:
        pins = [int(c) for c in cpus.split(",")]
        assert len(set(pins)) == len(pins) and all(0 <= c < os.cpu_count() for c in pins)
    todo, n = jobs(stage)
    with tempfile.TemporaryDirectory(dir=os.environ.get("HERACLES_TMP")) as tmp:
        seats, builds = compile_seats(Path(tmp))
        same, _ = replay(seats, todo[0], n)  # preflight: the first job must reproduce
        assert same, "preflight replay differs from its record"
        start = time.monotonic()
        deadline = start+seconds
        parts, children = [], []
        for i, cpu in enumerate(pins):
            part = dest.with_suffix(f".w{i}.part")
            parts.append(part)
            pid = os.fork()
            if pid == 0:
                code = 1
                try:
                    worker(i, cpu, i*len(todo)//len(pins), todo, seats, n, deadline, part)
                    code = 0
                finally:
                    os._exit(code)  # never run the parent's cleanup in a child
            children.append(pid)
        orphaned = False
        while time.monotonic() < deadline and not orphaned:
            time.sleep(min(1.0, max(0.0, deadline-time.monotonic())))
            orphaned = os.getppid() != monitor
        for pid in children:  # games still running at the deadline are discarded
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        for pid in children:
            os.waitpid(pid, 0)
        if orphaned:
            raise SystemExit("guard monitor exited; workers killed")
    header = dict(stage=stage, count=n, jobs=len(todo), seconds=seconds, cpus=cpus,
                  workers=len(pins), ceiling_cpus=ceiling, start=round(start, 4),
                  deadline=round(deadline, 4), builds=builds, chess=chess.__version__,
                  profile_end=PROFILE.read_text().strip())
    rows = 0
    with dest.open("x") as out:
        out.write(json.dumps(header)+"\n")
        for part in parts:
            for line in part.read_text().splitlines():
                try:
                    json.loads(line)
                except ValueError:
                    continue  # a line cut by the deadline kill
                out.write(line+"\n")
                rows += 1
            part.unlink()
    print(f"{dest.name}: {rows} games from {len(pins)} workers", flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]), float(sys.argv[2]), sys.argv[3], sys.argv[4])
