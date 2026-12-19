"""Private X01 research. R01–03 remain immutable inputs."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
import lab
from lab import X, digest, load, save

OUT=ROOT/"evidence"
TMP=lab.WORK/"control"
REVIEW=lab.HERE.parent/"review/recursive"
REPORT=REVIEW.parents[2]/"docs/RECURSIVE_REVIEW.md"
SOURCE=X/"heracles/engine"


def pins():
    locks=lab.pins()
    assert digest(REPORT)=="f81936916bfbaaaba98b391208a83ac4491a3a450b90ad9165d8be37f0e64c9c"
    for line in (lab.HERE/"SHA256SUMS").read_text().splitlines():
        want,name=line.split("  ",1)
        assert digest(lab.HERE/name)==want,name
    locks.update({p.name:digest(p) for p in [REPORT,lab.HERE/"SHA256SUMS",ROOT/"R04.md",ROOT/"common.py"]})
    TMP.mkdir(parents=True,exist_ok=True)
    return locks
