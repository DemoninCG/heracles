"""Lower the per-job quota after the standard preflight, including for its children."""
from pathlib import Path
import subprocess as sp

from paths import HERE, digest, pins, scope


def gentle():
    locked=pins()
    worker=Path("/sys/fs/cgroup"+scope()[3:])
    sp.run(["systemctl","--user","set-property","--runtime",worker.name,
            "CPUQuota=35%","CPUQuotaPeriodSec=20ms"],check=True)
    caps=[(p/"cpu.max").read_text().strip() for p in (worker,worker.parent)]
    assert caps[0]=="7000 20000"
    print(worker.name,"worker and shared cpu.max:",caps,flush=True)
    return locked|{"limit.py":digest(HERE/"limit.py"),"caps":caps}
