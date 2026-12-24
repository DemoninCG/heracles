"""Replay the complete D31 experiments; charge dispatch separately."""
import shutil
import sys
import tempfile
from pathlib import Path

from compare import compare, stable
from library import (HERE, OUT, P1, PLAYER, WIDE, catalog, digest, guarded, key, lane_solve, load,
                     save, tag, visits)
import steps

DATA = HERE/"evidence"
HASH = "6ea2c4bb24ef00ae22f761ba57336367fcebd9d1b933a237a80756c4da1e8c3d"


def hashes(root):
    return {p.name: digest(p) for p in sorted(root.iterdir()) if p.name != "hashes.json"}


def inputs():
    return dict(grammar=digest(lane_solve.DATA/"nomination.json"),
                files={f: digest(HERE/f) for f in ("plan.md", "library.py", "solve.py", "compare.py", "steps.py")},
                visits={p: digest(P1/(p+"-match-visits.json")) for p in (PLAYER, WIDE)})


def charge(root, player, menu):
    hist, default, denominator = visits(player)
    ref = load(root/(tag(player, False)+".json"))
    options = load(root/(tag(player, False)+"-result.json"))["trials"]["suffix"]["front"]
    assert options[-1][0] == ref["minimum"]
    # Leave the old inline instruction stream available for free. Allow
    # any subset of sites to call a faster specialized body instead.
    def gain(bins, name):
        return sum(n*(old-new) for n, old, new in zip(bins, default, menu[name]["cost"], strict=True))

    def fees(allowed):
        return sum(max(0, max(gain(v, k) for k in allowed)-34*sum(v)) for v in hist.tolist())

    pairs = hist.tolist()
    n = sum(map(sum, pairs))
    best = options[-1][-1]
    savings = [max(gain(v, k) for k in best) for v in pairs]
    assert sum(savings) == ref["original"]-ref["minimum"]
    assert all(x >= 0 for x in savings)
    assert fees(best) == fees([k for k, _, _ in ref["menu"]])
    gate = next((b for c, b, _ in options if 500*(ref["original"]-c) >= denominator), None)
    return dict(sites=len(pairs), visits=n, free=sum(savings), pct=ref["ceiling_pct"],
                most_per_visit=round(max(s/sum(v) for s, v in zip(savings, pairs, strict=True)), 6),
                calls_all=34*n, calls_optional=fees(best), least_bytes_for_gate=gate)


def audit(root):
    compare(root, True)
    trial = load(root/"steps.json")
    assert key(trial["tests"]) == key(steps.challenge())
    assert stable(trial["runs"]) == stable(steps.measure(root))
    menu = catalog()
    costs = {p: charge(root, p, menu) for p in (PLAYER, WIDE)}
    print("Dispatch", costs, flush=True)
    return costs


if __name__ == "__main__":
    guarded()
    if sys.argv[1:] == ["freeze"]:
        assert not DATA.exists()
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)/"evidence"
            root.mkdir()
            for p in (PLAYER, WIDE):
                for e in (True, False):
                    for suffix in (".json", "-result.json"):
                        name = tag(p, e)+suffix
                        shutil.copyfile(OUT/name, root/name)
            shutil.copyfile(OUT/"steps.json", root/"steps.json")
            save(root/"inputs.json", inputs())
            save(root/"charge.json", audit(root))
            save(root/"hashes.json", hashes(root))
            root.rename(DATA)
            print("Manifest", digest(DATA/"hashes.json"))
    elif len(sys.argv) == 1:
        assert digest(DATA/"hashes.json") == HASH and hashes(DATA) == load(DATA/"hashes.json")
        assert load(DATA/"inputs.json") == inputs()
        assert load(DATA/"charge.json") == audit(DATA)
    else:
        raise SystemExit("usage: audit.py [freeze]")
