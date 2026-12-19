#!/usr/bin/env python3
"""Narrow launch adapter for the pinned X01 build_mac.sh."""
import os
from pathlib import Path
import re
import sys


def scope():
    v=Path("/proc/self/cgroup").read_text().strip()
    assert re.fullmatch(r"0::/[\w@./-]+/heracles-recursive\.slice/heracles-recursive-job-\d+\.scope",v)
    quota=Path("/sys/fs/cgroup"+v[3:]).parent/"cpu.max"
    maximum,period=quota.read_text().split()
    assert int(maximum)<=int(period)
    return v


if __name__=="__main__":
    assert __debug__
    group=scope()
    run,*args=sys.argv[1:]
    assert run=="run" and args[-4:-1]==["ghcr.io/autc04/retro68","bash","-c"]
    assert args[-1].count("make -j$(nproc)")==1
    # Fail closed even if a runtime moves its child after the preflight.
    args[-1]=f"""test "$(cat /proc/self/cgroup)" = '{group}' || exit 98
echo 'verified before compilation: {group}'
"""+args[-1].replace("make -j$(nproc)","make -j1")
    exe=os.environ["R13_PODMAN"]
    os.execv(exe,[exe,run,"--pull=never","--network=none","--cgroups=disabled","--cgroupns=host",*args])
