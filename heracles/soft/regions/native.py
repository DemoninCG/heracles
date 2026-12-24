"""Replay and compare the chronological stream of all stage entries and yields."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

import numpy as np

from observe import HERE, LAB, OUT, PLAYER, WIDE, base, digest, guarded, lab, load, save
from arena import PARENT, extract
import p6_resume as resume


def trace(root, exe, panel, states):
    results = {}
    for suite, n, lines in lab.panel():
        out = sp.check_output([exe, str(n)], input="\n".join(lines)+"\n", text=True, cwd=root)
        assert lab.hash_rows(out.splitlines()) == panel["suites"][suite]["trace"]
        log = root/"transitions.bin"
        rows = np.memmap(log, dtype=np.uint16, mode="r").reshape(-1, 15)
        assert (rows[:, 1] < len(states)).all()
        hist = np.bincount(rows[:, 0], minlength=100)
        inner, outer = int(sum(hist[:99])), int(hist[99])
        assert len(rows) == inner+outer and not hist[len(states):99].any()
        results[suite] = dict(sha=digest(log), inner=inner, outer=outer, counters=hist[:len(states)].tolist(),
                              maxima=rows[:, 7:12].max(axis=0).tolist())
        if panel["build"]["player"] == PLAYER:
            sites = load(OUT/(PLAYER+"-economy.json"))["sites"]
            dispatch, = (v for k, v in sites.items() if k.startswith("dispatch/ab_entry/"))
            assert dispatch[tuple(lab.PANEL).index(suite)] == inner
        del rows
        log.unlink()
    return results


def run(player, keys):
    guarded()
    OUT.mkdir(exist_ok=True)
    path = OUT/(player+"-native.json")
    reference = None
    reports = {}
    for k in ("base", *keys):
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)
            src, flags = extract(player, PARENT, root/"source")
            data = resume.install(src, k, log=True)
            exe = root/"probe"
            sp.run(["gcc", "-O3", "-std=gnu11", "-DRELEASE_PROBE", "-DP6_NATIVE", *flags,
                    "-I", src/"engine", LAB/"trials/probe.c", "-o", exe], check=True)
            report = trace(root, exe, base(player)[1], data["states"])
            if reference is None:
                reference = dict(graph=data, traces=report)
                print(reference, flush=True)
            assert reference == dict(graph=data, traces=report)
            reports[k] = digest(exe)
            print(k, "matches", reports[k][:12], flush=True)
    result = dict(**reference, probes=reports, generator=digest(HERE/"p6_resume.py"))
    if not path.exists():
        save(path, result)
    assert load(path) == result


if __name__ == "__main__":
    assert sys.argv[1:] in (["64"], ["112"])
    if sys.argv[1] == "64":
        run(PLAYER, resume.ARMS)
    else:
        run(WIDE, load(OUT/"choice.json")["transfer"])
