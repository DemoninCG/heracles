"""Capture or replay the P22 discovery checkpoint; no new player or guest prices."""
import sys

from observe22 import HERE, OUT, b, digest, lab, load, observe, t
from contracts22 import run

REPORT = HERE/"report.json"


def report(contracts, observations):
    suites = observations["suites"].values()
    totals = {k: sum(r[k] for r in suites) for k in ("entries", "exits", "nonempty", "bad", "stale", "clear_clocks")}
    totals["consumers"] = [sum(v) for v in zip(*(r["consumers"] for r in suites), strict=True)]
    totals["clear_ticks"] = round(totals["clear_clocks"]/lab.TICK, 3)
    assert 0 < totals["stale"] < totals["bad"] and min(totals["consumers"]) > 0
    files = ("plan.md", "contracts22.py", "observe22.py", "check22.py")
    return dict(inputs={f: digest(HERE/f) for f in files}, totals=totals,
                contracts=contracts, observations=observations)


if __name__ == "__main__":
    b.weave.guarded()
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] == ["freeze"]:
        assert not REPORT.exists()
        result = report(load(OUT/"contracts.json"), load(OUT/"observations.json"))
        t.save(REPORT, result)
    else:
        assert not sys.argv[1:]
        result = report(run(), observe())
        assert result == load(REPORT)
    print(digest(REPORT), result["totals"])
