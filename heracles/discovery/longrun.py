#!/usr/bin/env python3
"""D10 long scoring: capture the actual five suites already run by handoff.check."""
from datetime import datetime, timezone
import io
from contextlib import redirect_stdout
from pathlib import Path
import subprocess
import sys
import time

from choose import PILOT, SLOTS, digest, load, save, seal
import handoff
from build import OUT
from timing import identity


def grade(slot, bench, result, decisions):
    start = time.monotonic()
    recorded = load(bench)
    name = recorded["name"]
    record = identity(name)
    assert all(record[k]==recorded[k] for k in record)
    record.update(started=datetime.now(timezone.utc).isoformat(),core="jit")
    if decisions:
        assert seal(decisions)==load(decisions/"seal.json")
        record["seal"] = digest(decisions/"seal.json")
    assert record["free"]>=4096 and recorded["slot"]==slot
    original = handoff.compare
    def capture(*args,**kwargs):
        suites = original(*args,**kwargs)
        record["ticks"] = {k:s["ticks"] for k,s in
                           zip(["ordinary","64","1024","16384","late"],suites,strict=True)}
        return suites
    # Retain the unmodified checker and exact run, including all its assertions.
    # Child C binaries print separately, and must also exit successfully.
    with io.StringIO() as text:
        handoff.compare = capture
        try:
            with redirect_stdout(text):
                handoff.check(name,"SprintAD",True)
        finally:
            handoff.compare = original
            print(text.getvalue(),end="")
        record["checks"] = text.getvalue().splitlines()
    assert len(record["ticks"]["late"])==96
    record["resources"] = load(OUT/name/"resources.json")
    record["seconds"] = round(time.monotonic()-start,3)
    assert recorded["disk"]==digest(OUT/name/"mac.dsk")
    save(result,record)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    slot = sys.argv[1]
    assert slot in SLOTS
    grade(slot,PILOT/f"bench-{slot}.json",Path(sys.argv[2]),PILOT/"choices")
