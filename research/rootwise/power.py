"""How precisely could each match behind the current plan see what it was asked?

Recounts the published records (audit/, envelope/) and this directory's games.
Prints the half-width of each 95% interval and the pairs a +20 Elo effect needs.

    python -B research/rootwise/power.py
"""

import json
import math

from make import ROOT


def main():
    print("match                       pairs   Elo    +-    pairs needed to tell +20 from 0 (80% power)")
    for name in ("audit/corr_matches.jsonl", "audit/matches.jsonl", "envelope/matches.jsonl"):
        for line in (ROOT / "research" / name).read_text().splitlines():
            r = json.loads(line)
            w, d, l = r["wdl"]
            n = r["pairs"]
            assert w+d+l == 2*n
            assert abs((w+d/2)/(2*n)-r["score"]) < 1e-3
            half = (r["hi"]-r["lo"])/2
            need = n*(2.8/1.96*half/20)**2
            print(f"{r['tag'][:26]:26s} {n:6d} {r['elo']:+6.0f} {half:5.0f} {math.ceil(need/50)*50:12,d}")


if __name__ == "__main__":
    main()
