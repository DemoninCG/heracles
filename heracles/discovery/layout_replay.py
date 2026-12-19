#!/usr/bin/env python3
"""Run the frozen D05/06 checker against fresh build records with new HFS timestamps."""
import argparse
from pathlib import Path
import shutil
import tempfile

import checklayouts
from history import FE, HERE
from round import save
from score import load


def replay(kind,work,checkpoint):
    # The historical checker looks beside itself for pilot/K.json. Bind
    # it to the actual image that layouts.py just measured, not a stale
    # disk digest. The unpadded resource fork must still match the archive.
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        (path/"pilot").mkdir()
        for name in ("updates.c","paircheck.c"):
            shutil.copyfile(HERE/name,path/name)
        for k in {kind,"G"}:
            old = load(HERE/"pilot"/f"{k}.json")
            new = load(work/f"{k}.json")
            for field in ("kind","application","tt","free","rows","network","asm","nnue","search"):
                assert old[field]==new[field],(k,field)
            for suite in ("bench","ordinary"):
                assert new[suite]["host"]==old[suite]["host"]
            save(path/"pilot"/f"{k}.json",new)
        checklayouts.HERE = path
        try:
            info = checklayouts.check(kind,work/("layout-"+kind),checkpoint)
        finally:
            checklayouts.HERE = HERE
    old = load(HERE/"pilot"/f"{kind}-check.json")
    for field in ("application","pc","macro","proof","updates","score_bound"):
        assert info[field]==old[field],(kind,field)
    save(work/f"{kind}-check.json",info)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind",choices=list("GRTUXY"))
    p.add_argument("work",type=Path,help="scratch root used by the reproduction guide")
    p.add_argument("--checkpoint",type=Path,default=FE)
    a = p.parse_args()
    replay(a.kind,a.work.resolve(),a.checkpoint)
