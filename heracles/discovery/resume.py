#!/usr/bin/env python3
"""D14b. Reissue only never-served anchor requests, preserving their first logs."""
from pathlib import Path
import sys

import diversity
from round import batch
from score import load


def resume(base):
    def recover(dst, prompts, jobs, note):
        if dst.name!="anchors":
            return batch(dst,prompts,jobs,note)
        old = base/"anchors"
        manifest = load(old/"manifest.json")
        assert manifest["inputs"]["jobs"]==list(map(list,jobs))
        assert all((old/(k+".txt")).read_text()==v for k,v in prompts.items())
        missing = [j for j in jobs if j[0]!="QS"]
        for key,_,_ in missing:
            assert "ModelNotFoundError" in load(old/(key+".json"))["error"]
        batch(dst,prompts,missing,"D14b. See transport.md. QS retained from first batch.")
        for key,_,_ in missing:
            name = key+".json"
            assert load(old/name)["request_sha"]==load(dst/name)["request_sha"]
        with (dst/"QS.json").open("xb") as f:
            f.write((old/"QS.json").read_bytes())

    diversity.batch = recover
    diversity.trial(base/"recovery")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    resume(Path(sys.argv[1]))
