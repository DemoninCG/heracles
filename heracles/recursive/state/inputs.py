"""R15. Isolated synthesis lab. Prior inventories are read-only."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
OUT=HERE/"evidence"
COST=HERE.parent/"cost"
REPLY=HERE.parent/"reply"
SYS=HERE.parent/"control"
sys.path[:0]=[str(COST),str(REPLY)]
from guarded_podman import scope
from base import BASE, SOURCE, digest, driver, edit, install, lab, load, save

WORK=lab.WORK/"state"
LEDGER=REPLY/"evidence/turns.json.gz"
MODEL=OUT/"machines.json"


def guard():
    scope()
    pins=lab.pins()
    locks={COST/"SHA256SUMS":"7ed589c3cd69562bd7787ff8e779be89404111cfd68194af4ef9bb72ac8a33bd",
           HERE/"R15.md":"1dff91d47f34e8774713ddd656698434e04aff5e550fa3ec043fb54ec3b60227",
           lab.HERE/"trace.c":"1802f02c3536b7045ba7414b7450cf501b2678709e3ef3bc441230973fd6c0d9",
           LEDGER:"b67deade3fc921b297eb58fcc70560fb82670891bc86b59e2cadc8ff982bf044",
           REPLY/"evidence/programs.json":"3eea0e53a57f41e11839c45ff20bbf28631e1811aa3fa4b14589c63413457d05"}
    for p,h in locks.items():
        assert digest(p)==h,p
    for parent in (COST,REPLY):
        for line in (parent/"SHA256SUMS").read_text().splitlines():
            h,p=line.split("  ",1)
            assert digest(parent/p)==h,p
    WORK.mkdir(exist_ok=True,parents=True)
    OUT.mkdir(exist_ok=True)
    return pins | {p.name:h for p,h in locks.items()} | {"inputs.py":digest(HERE/"inputs.py")}


def jobs(split):
    for commands,rows in lab.histories(split):
        if len(rows)>=7:
            i,leg,j=rows[6][:3]
            assert j//2==8
            yield (i,leg,j),"".join(commands.split("*\n")[:7])+"*\n"


def overlap():
    d=load(LEDGER)
    assert d["keys"][0]=="X"
    return {tuple(row[:3]):row[3][1][0][0][:4] for row in d["rows"]}


def c_of(word):
    c=0
    for letter in word:
        if letter==".":
            c=(abs(c)//4)*(-1 if c<0 else 1)
        else:
            depth=ord(letter.lower())-96
            assert 1<=depth<=9
            mag=min(depth*depth*16,1200)
            c=max(-8000,min(8000,c+(mag if letter.islower() else -mag)-((c*mag)>>13)))
    return c
