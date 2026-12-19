"""Confirmation C: a package of switches against unchanged X01 (F1/F2 plans).

Each opening line plays package-vs-X01 once with each colour (the mirror
runner with the fixed row "every package switch on", whose opposite is X01).
Both sides search the design's node count. Decision: the tuning agent's
pentanomial SPRT (tune/sprt.py llr) on Elo bounds [elo0, elo1], alpha = beta =
0.05, capped at max_pairs; at the cap a 95% interval excluding zero counts
as positive (the tuning agent's amended rule).

Workers finish lines out of order, so the SPRT is evaluated only on the
longest complete prefix of lines. The stopping point is then reproducible;
pairs finished beyond it are kept in the ledger but do not count.

Use (under ../throughput/mguard.py, P12):
  python -B confirm.py run DESIGN.json OUT.jsonl
  python -B confirm.py decide DESIGN.json OUT.jsonl [RESULT.json]
"""
import json
import math
import multiprocessing as mp
import os
from pathlib import Path
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import factorial  # noqa: E402
from common import TUNE_DIR, book, digest  # noqa: E402

sys.path.insert(0, str(TUNE_DIR))
import sprt  # noqa: E402  (llr, elo_ci: the tuning agent's pentanomial SPRT)


def ledger(path):
    by = {}
    if path.exists():
        for s in path.read_text().splitlines():
            if s.strip():
                r = json.loads(s)
                by.setdefault(r[0], []).append(r)
    return {k: v for k, v in by.items() if len(v) == 2}


def state(design, pairs):
    """SPRT on the longest complete prefix of lines."""
    lo, hi = design["lines"]
    penta, n = [0]*5, 0
    llr, verdict = 0.0, None
    for line in range(lo, min(hi, lo+design["max_pairs"])):
        if line not in pairs:
            break
        s = sum(r[3] for r in pairs[line])   # package points in the pair, 0..2
        penta[int(round(s*2))] += 1
        n += 1
        llr = sprt.llr(penta, design["elo0"], design["elo1"])
        bound = (1-design["beta"])/design["alpha"]
        if llr >= math.log(bound):
            verdict = "H1"
            break
        if llr <= math.log(design["beta"]/(1-design["alpha"])):
            verdict = "H0"
            break
    if verdict is None and n >= design["max_pairs"]:
        elo, lo95, hi95, _ = sprt.elo_ci(penta)
        verdict = "cap-positive" if lo95 > 0 else "cap"
    return dict(pairs=n, penta=penta, llr=round(llr, 3), verdict=verdict)


def run(design_path, dest):
    from common import guarded
    design = json.loads(design_path.read_text())
    exe = design["engine"]
    assert digest(exe) == design["engine_sha256"], "engine differs from the design's pin"
    guarded()   # mguard (P12) or, for small jobs, the sealed single-slot guard
    monitor = os.getppid()
    pack = design["factors"]
    assert pack and "NODES" not in pack and set(pack) <= set(factorial.KNOWN)
    done = ledger(dest)
    dest.write_text("".join(json.dumps(r)+"\n" for k in sorted(done) for r in done[k]))
    lo, hi = design["lines"]
    hi = min(hi, lo+design["max_pairs"])
    fens = dict(zip(range(lo, hi), book(lo, hi)))
    todo = [(design, line, fens[line], [1]*len(pack)) for line in range(lo, hi) if line not in done]
    cpus = [int(c) for c in design.get("cpus", "").split(",") if c != ""]
    if state(design, done)["verdict"]:
        print("already decided", state(design, done), flush=True)
        return
    with tempfile.TemporaryDirectory(dir=os.environ.get("HERACLES_TMP")) as tmp:
        files, sums = factorial.prepare_heads(exe, Path(tmp))
        assert sums == design["head_checksums"], sums
        tic, n = time.monotonic(), 0
        with mp.Pool(design["workers"], factorial._worker_init, (exe, cpus, files, sums)) as pool, \
                dest.open("a", buffering=1) as out:
            for recs in pool.imap(factorial.pair_job, todo, chunksize=1):
                for r in recs:
                    out.write(json.dumps(r)+"\n")
                    done.setdefault(r[0], []).append(r)
                n += 1
                if os.getppid() != monitor:
                    pool.terminate()
                    raise SystemExit("guard monitor exited; stopping")
                if n % 25 == 0:
                    st = state(design, {k: v for k, v in done.items() if len(v) == 2})
                    print(f"{design['name']}: {st} after {time.monotonic()-tic:.0f} s", flush=True)
                    if st["verdict"]:
                        pool.terminate()
                        break
    print("final", state(design, ledger(dest)), flush=True)


def decide(design_path, path, dest=None):
    design = json.loads(design_path.read_text())
    st = state(design, ledger(path))
    elo, lo95, hi95, score = sprt.elo_ci(st["penta"])
    st.update(elo=round(elo, 2), ci95=[round(lo95, 2), round(hi95, 2)], package=design["factors"])
    print(json.dumps(st))
    if dest:
        Path(dest).write_text(json.dumps(st, indent=1)+"\n")
    return st


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "run":
        run(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
    elif len(sys.argv) >= 4 and sys.argv[1] == "decide":
        decide(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else None)
    else:
        raise SystemExit(__doc__)
