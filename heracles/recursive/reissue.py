"""Explicit one-time recovery of missing transports. Never replace an answer."""
import sys
from propose import DATA, load, records, run


def completed(name):
    before = {k:(j,r) for k,j,r in records(name)}
    if (DATA/(name+"-reissue")).exists():
        for k,j,r in records(name+"-reissue"):
            job,prev = before[k]
            assert "error" in prev and job==j and r["request_sha"]==prev["request_sha"]
            before[k]=(j,r)
    return before


if __name__=="__main__":
    name,*keys=sys.argv[1:]
    jobs=load(DATA/name/"plan.json")["jobs"]
    assert keys and all("ModelNotFoundError" in load(DATA/name/(k+".json"))["error"] for k in keys)
    run(name+"-reissue",{k:jobs[k] for k in keys})
