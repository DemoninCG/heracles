"""R20. Read-only R15 and R17 traces and an isolated build directory."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
DEPTH=HERE.parent/"depth"
OUT=HERE/"evidence"
sys.path.insert(0,str(DEPTH))
from depth_io import OLD, OUT as PRIOR, SOURCE, c_of, digest, edit, jobs, lab, load, mix, save, scope, seed

WORK=lab.WORK/"caller"
SEAL="95817da9f8324b881be3b1a7382495af2887fcd2758466f4cfa1b90c007d4873"
PLAN="094596b5fb9fbf9d836368ec51ced0c35f50368a527c55b76a8d538f84691e4a"


def pins():
    group=scope()
    cpu=Path("/sys/fs/cgroup"+group[3:])/"cpu.max"
    assert cpu.read_text().split()==["12000","20000"]
    lab.pins()
    assert digest(HERE/"R20.md")==PLAN and digest(DEPTH/"SHA256SUMS")==SEAL
    for row in (DEPTH/"SHA256SUMS").read_text().splitlines():
        h,p=row.split("  ",1)
        assert digest(DEPTH/p)==h,p
    WORK.mkdir(exist_ok=True,parents=True)
    OUT.mkdir(exist_ok=True)
    return {p.name:digest(p) for p in (HERE/"R20.md",HERE/"guard.py",HERE/"paths.py",
                                        DEPTH/"SHA256SUMS",DEPTH/"depth_io.py",HERE.parent/"cool.py")}


def choose(i,leg,entry):
    h=mix(seed(i,leg)^entry^0xc01dcafe)
    slot=(h&63)+1
    return slot+((h>>24) if slot==64 else 0),not (h&4032)
