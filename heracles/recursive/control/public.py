"""Minimal X01 first-turn and exclusion inputs for the portable reader."""
import gzip
import json

from common import OUT, ROOT, digest, lab, load, pins, save
import panel


def extract():
    pins()
    earlier,locks=panel.prior()
    assert locks==load(panel.PANEL)["excluded"]
    first=[]
    with gzip.open(lab.ARCHIVE) as stream:
        for i,r in enumerate(map(json.loads,stream)):
            assert r["idx"]==i and sorted(g["white"] for g in r["games"])==[0,1]
            legs=[[g["white"],[t["move"] for t in g["turns"][:2]]] for g in r["games"]]
            first.append([r["prefix"],legs])
    assert len(first)==1024
    return dict(script=digest(ROOT/"public.py"),source=digest(lab.ARCHIVE),
                first=first,excluded=locks,keys=sorted(earlier))


if __name__=="__main__":
    path=OUT/"public.json.gz"
    data=extract()
    if path.exists():
        assert load(path)==data
    else:
        save(path,data)
