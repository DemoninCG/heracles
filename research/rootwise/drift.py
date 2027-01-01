"""Does a reading order learned at the root stay good in tournament-size trees?

    python -B research/rootwise/drift.py
"""

import gzip
import json
import subprocess

import numpy as np

from make import NET, OUT, ROOT


def main():
    with gzip.open(ROOT / "research/live/pilot.jsonl.gz", "rt") as f:
        fens = [json.loads(s)["fen"] for s in f][:32]
    print("counts    order   lanes read at quiescence stand pats (of 224)   rms change of the score   moves equal to H")
    for cap in (16384, 65536, 163840):
        base = None
        for policy in ("H", "Q:400:2.5:0.7", "Q:400:3:0.7", "F:400:2.5:0.7"):
            text = "".join(f"new\n{x}\n" for x in fens)
            out = subprocess.run([OUT / "player.exe", NET, str(cap), policy], input=text, text=True,
                                 capture_output=True, check=True, creationflags=0x4000).stdout
            r = [json.loads(s) for s in out.splitlines() if s[0] == "["]
            if policy == "H":
                base = [x[0] for x in r]
                continue
            print(f"{cap:7d} {policy:>15s} {np.mean([x[4] for x in r]):10.1f} {np.mean([x[5] for x in r]):40.1f} cp"
                  f" {sum(x[0] == y for x, y in zip(r, base)):18d}/{len(r)}")


if __name__ == "__main__":
    main()
