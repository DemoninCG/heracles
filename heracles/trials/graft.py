#!/usr/bin/env python3
"""Attribute fixed-work depth to old-turn TT scores versus within-turn reuse.

Offline post-mortem only. Compare the unmodified traces, a counterfactual
with old-turn scores disabled, and the repaired FE engine with just its path
guard bypassed. The latter is deliberately wrong and never plays games.
"""
import json
import statistics
import subprocess
import tempfile
from pathlib import Path

from build import HOME, OUT
from reference import GOLDEN, late_lines

N = 102400
SPENT = 937737911


def run(src, flags, lines, exe):
    subprocess.run(["gcc", "-std=c99", "-O3", "-DGRAFT_AUDIT", *flags,
                    "-I", src/"heracles/engine", HOME/"trials/probe.c", "-o", exe], check=True)
    return subprocess.check_output([exe, str(N)], input="\n".join(lines)+"\n", text=True).splitlines()


def main():
    late = json.loads((GOLDEN/"late.json").read_text())
    lines = late_lines([row.split() for row in late["moves"]])
    total = SPENT
    results = {}
    # A warm line is three successive decisions with two forced plies between.
    # Keep one unchanged first search per line to verify the ablation.
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        for arm in ("S", "Bsafe", "Sprint", "NoPath", "NoPathFresh"):
            src = OUT/("Bsafe" if arm.startswith("NoPath") else arm)
            recipe = json.loads((src/"manifest.json").read_text())
            flags = recipe["flags"]
            if arm == "S":
                flags.append("-DRELEASE_PROBE")
            if arm.startswith("NoPath"):
                flags.append("-DIGNORE_PATH")
            if arm != "NoPath":
                flags.append("-DWITHIN_TURN")
            ref = json.loads((src/"reference.json").read_text())["suites"][0]
            old = json.loads((src/"late-102400.json").read_text())
            assert old["rows"] == [row.split() for row in late["moves"]]
            assert ref["nodes"] == N and len(ref["host"]) == 56
            if arm == "NoPathFresh":
                offset = 56
            else:
                offset = 0 if arm == "NoPath" else 32
            assert total + (152-offset)*N <= 10**9
            timing = [] if offset == 56 else ref["lines"][offset:]
            out = run(src, flags, timing + lines, Path(tmp)/"graft")
            assert len(out) == 152 - offset
            total += sum(int(row.split()[-1]) for row in out)
            baseline = ref["host"] + old["host"]
            if arm == "NoPathFresh":
                baseline = results["NoPath"]["traces"]
            if arm != "NoPath":
                assert baseline[offset::3] == out[::3]
            observed = baseline[:offset] + out
            summary = {}
            for name, ix in [("cold", range(32)), ("warm", range(32, 56)), ("late", range(56, 152))]:
                if ix.start < offset:
                    continue
                def depths(rows):
                    n = 1 if name == "cold" else 3
                    return [round(statistics.mean(int(rows[i].split()[-2]) for i in ix[j::n]), 3)
                            for j in range(n)]
                changes = sum(observed[i].split()[-4] != baseline[i].split()[-4] for i in ix)
                summary[name] = dict(before=depths(baseline), after=depths(observed), changed=changes)
            results[arm] = dict(flags=flags, stats=summary, traces=observed[offset:])
            print(arm, summary, flush=True)
    print("extra", total-SPENT, "combined", total)
    (OUT/"grafts.json").write_text(json.dumps(dict(spent=total, results=results)))


if __name__ == "__main__":
    main()
