"""Fixed-information choice trial. Keep IDs, business logic and fits separate."""
import sys

import numpy as np

from base import OUT, load, save
from ask import INTRO, run
from synthesize import MODEL, Data


def prepare():
    menu=load(MODEL)["menu"]
    scores=[load(OUT/(split+"-scores.json"))["stats"] for split in ("fold","tune")]
    cols={}
    for split in ("fit","tune"):
        d=Data(split)
        for k,p in menu.items():
            cols[k]=cols.get(k,b"")+d.action(p).astype(np.uint8).tobytes()
    entries=[]
    for k in ("always","pair","general","seed","joint","grow","refit","S","L"):
        if k in menu and all(cols[x]!=cols[k] for x in entries):
            entries.append(k)
    jobs={}
    maps=[]
    for i in range(2):
        order=entries[i:]+entries[:i]
        ids=dict(zip(["M7","C9","N2","A4","S5","B8","Y3","U6","W1"][:len(order)],order,strict=True))
        if i:
            # An old ID now belongs to another wiring. Every wiring moves.
            assert all(maps[0][name]!=k for name,k in ids.items())
        maps.append(ids)
        lines=[INTRO,"""
Select one ordering policy most likely to improve play versus the
unmodified engine. Conditional swaps only. 'All' means always exchange
when B wins. 'Pair' is an unrestricted Boolean function of two signals;
'General' uses a learned unordered code on x,y and a Boolean function
of that code and z. 'Rank' uses the numerical comparison above; the last
one or two features specify the threshold. 'Grow' freezes an earlier
three-input model's rank table before fitting context thresholds.
Mean payoff = saved counts/(sum counts+8), plus one for recovering the
referee's cutoff classification, minus one if lost. Fit uses grouped
folds also used for feature search. Tune is separate. Local single-site
replays at 16384 counts. Deployment will act at ALL disagreements.
ID type features fold_pay tune_pay tune_swap% tune_counts_saved% tune_repaired tune_damaged"""]
        for label,k in ids.items():
            p=menu[k]
            a,b=[v[k] for v in scores]
            style=dict(always="All",pair="Pair",general="General",grow="Grow").get(k,"Rank")
            f=",".join(p.get("features",["-"]))
            lines.append(f'{label} {style} {f} {a["pay"]:.6f} {b["pay"]:.6f} '
                         f'{100*b["exchanges"]/b["n"]:.3f} {100*b["saved"]/b["work"]:.3f} '
                         f'{b["recovered"]+b["removed"]} {b["suppressed"]+b["spurious"]}')
        for arm in ("D","G2","L"):
            jobs[f"{arm}-{i}"]=dict(arm=arm,text="\n".join(lines),choices=list(ids),
                      instruction="Which one policy is most likely to improve actual chess play?")
    save(OUT/"menu.json",dict(maps=maps,fold=max(entries,key=lambda k:scores[0][k]["pay"])))
    run("routes",jobs)


if __name__=="__main__":
    if sys.argv[1:] == ["retry"]:
        jobs=load(OUT/"routes/plan.json")["jobs"]
        failed={k:j for k,j in jobs.items() if "ModelNotFoundError" in load(OUT/f"routes/{k}.json").get("error","")}
        assert failed
        run("routes-transport",failed)
    else:
        prepare()
