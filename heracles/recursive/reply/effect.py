"""Additional R11 descriptive contrasts. Paired within a search, clustered by opening."""
from collections import Counter

from base import OUT, digest, load, save
from details import interval


def analyze(split):
    src=OUT/f"follow-{split}.json.gz"
    forks=load(src)["rows"]
    old={tuple(r[:3]):r[6] for r in load(OUT/f"{split}.json.gz")["rows"]}
    result={k:Counter() for k in ("targets","paired","controls","unmatched")}
    groups=[]
    contrasts={k:[] for k in ("move","score","depth","any","stable")}
    for i,leg,j,pairs,row in forks:
        base=row[0]
        data={v[0]:v for v in row[5:]}
        def describe(idx):
            v=data[idx]
            e=old[i,leg,j][idx][0]
            changes=[a!=b for a,b in zip(v[10],base,strict=True)]
            stable=len({r[1]>=e[8] for r in v[4:10]})==1
            return dict(n=1,move=changes[0],score=changes[1],depth=changes[2],counts=changes[3],
                        any=any(changes),only_score=changes==[False,True,False,False],
                        stable=stable,stable_move=stable and changes[0],interrupted=v[11] is None)
        for x,y in pairs:
            a=describe(x)
            c=result["targets"]
            c.update(a)
            e,_,normal,swap,_=old[i,leg,j][x]
            if swap[1]>=e[8]:
                first,missed=swap[0]==e[18],normal[5]==0
            else:
                first,missed=normal[0]==e[17],swap[4]==0
            c["cut_by_priority"]+=first
            c["unsearched_in_other"]+=missed
            c["direct_skip"]+=first and missed
            if y is None:
                result["unmatched"].update(a)
                continue
            b=describe(y)
            result["paired"].update(a)
            result["controls"].update(b)
            groups.append(i)
            for k in contrasts:
                contrasts[k].append(int(a[k])-int(b[k]))
    delta={k:interval(v,groups) for k,v in contrasts.items()}
    print(split,{k:dict(r) for k,r in result.items()},delta["move"])
    return dict(source=digest(src),groups=len(set(groups)),counts=result,delta=delta)


if __name__=="__main__":
    save(OUT/"effects.json",{s:analyze(s) for s in ("tune","check")})
