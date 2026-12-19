"""Tighten the individual research scope before executing a Python job.

Use as the child of control/thermal.py run. The existing monitor, slice
quota and sensor-loss behavior still apply, including during startup.
"""
from pathlib import Path
import os
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent/"control"))
from thermal import group


if __name__=="__main__":
    if len(sys.argv)<2 or not __debug__:
        raise SystemExit("use thermal.py run PYTHON -B cool.py SCRIPT [ARGS...]")
    unit=Path(Path("/proc/self/cgroup").read_text().strip()).name
    path=group(unit)
    if os.getpid() not in map(int,(path/"cgroup.procs").read_text().split()):
        raise RuntimeError("not inside the guarded worker")
    subprocess.run(["systemctl","--user","set-property","--runtime",unit,
                    "CPUQuota=60%","CPUQuotaPeriodSec=20ms"],check=True)
    quota=(path/"cpu.max").read_text().split()
    if quota!=["12000","20000"]:
        raise RuntimeError(f"unexpected worker quota: {quota}")
    os.environ["OPENBLAS_NUM_THREADS"]="1"
    print(f"{unit}: individual cpu.max = 12000 20000",flush=True)
    os.execv(sys.executable,[sys.executable,"-B",*sys.argv[1:]])
