"""Finish the experiments interrupted on 28 December. Safe to stop and restart:
completed matches and files are skipped, an interrupted one starts again.

    python -B research/rootwise/resume.py            # everything, in order of importance
    python -B research/rootwise/resume.py --list
"""

import os
import subprocess
import sys

from make import HERE, OUT, ROOT

NOISE = [("N60", "I:1:0.5:7:60"), ("N120", "I:1:0.5:7:120"), ("N30", "I:1:0.5:7:30")]
USES = [("U1-node", "I:1:0:1"), ("U2-futility", "I:1:0:2"), ("U4-stored", "I:1:0:4")]
REST = [("I2g0", "I:2:0"), ("R25", "R:400:2.5:0.7"), ("F25", "F:400:2.5:0.7")]
TREE = ("tree-H112", "tree-threats", "both-threats", "games-threats", "games-H112")


def match(name, policy, *extra, judge=None):
    env = dict(os.environ, **({"ROOTWISE_JUDGE": str(judge)} if judge else {}))
    return (HERE/"matches"/f"{name}.jsonl.gz", ["match.py", name, policy, *extra, "-j", "6"], env)


def main():
    env = dict(os.environ)
    jobs = [match(n, p, "--n", "128") for n, p in NOISE]
    jobs += [(OUT/"trees+games.bin", ["where.py", "--collect", "-j", "6"], env),
             (OUT/"both-threats.envnet", ["where.py", "--train"], env),
             (None, ["where.py", "-j", "6"], env)]
    jobs += [match("all-"+n, "W:0:0", "--n", "256", judge=OUT/f"{n}.envnet") for n in TREE]
    jobs += [match(n, p, "--n", "128") for n, p in USES+REST]
    jobs += [match("I1g05deep", "I:1:0.5", "--cap", "65536", "--n", "64", "--first", "128"),
             (HERE/"matches/corrhist-98304-0.json.gz", ["replicate.py", "--cap", "98304", "--n", "200", "-j", "6"], env)]
    for target, command, e in jobs:
        if target and target.exists():
            continue
        print(">", " ".join(command), flush=True)
        if "--list" not in sys.argv:
            subprocess.run([sys.executable, "-B", HERE/command[0], *command[1:]], cwd=ROOT, env=e, check=True)


if __name__ == "__main__":
    main()
