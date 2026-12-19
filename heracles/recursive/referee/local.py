"""Pinned R20 experiments and the same restricted worker as R21–23."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
CALLER=HERE.parent/"caller"
sys.path.insert(0,str(CALLER))
from fit import FAMILIES, MASKS, MODEL, Trials, VALUES, code, fit_machine, ratio
from paths import OLD, OUT as SAMPLE, PRIOR, SOURCE, digest, edit, jobs, lab, load, save, scope
from limit import gentle

OUT=HERE/"evidence"
WORK=lab.WORK/"referee"
SEAL="da5c8012744101db578aa8aa4a1cd6a410ca85daf4a9e57a544872377be025ab"
PLANS={"R24.md":"f235f98c5ccbb6910e1c05264455cdf3d838eb538c119ce65881d0156e405803",
       "R25.md":"2356d2887821da522a8e1175f41bf2e9e6215def1c26f2a4ab243cfc38297ae7"}


def start():
    locked=gentle()
    for name,h in PLANS.items():
        assert digest(HERE/name)==h
    index=CALLER/"SHA256SUMS"
    assert digest(index)==SEAL
    for line in index.read_text().splitlines():
        h,p=line.split("  ",1)
        assert digest(CALLER/p)==h,p
    WORK.mkdir(exist_ok=True,parents=True)
    OUT.mkdir(exist_ok=True)
    return locked|PLANS|{"caller":SEAL,"local.py":digest(HERE/"local.py")}
