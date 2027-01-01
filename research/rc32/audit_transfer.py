"""Independent recount of the held-out rank test and descriptive calibration checks.

No new labels or selections. Run after assess.py score. Uses Python integer
sorting and half-error units instead of the fit's matrix operations.
"""
from collections import defaultdict
import json
from frozen import OUT, sha


def main():
    work=OUT/"transfer"
    report=json.loads((work/"report.json").read_text())
    assert sha(work/"test.tsv").startswith("551167b82ab6ff19")
    assert sha(work/"test.labels").startswith("10b03a745330b7aa")
    by_group=defaultdict(list)
    with (work/"test.tsv").open() as src:
        for line in src:
            g,seq,d,beta,k,raw,base,fen,*scores=line.rstrip().split("\t")
            by_group[int(g),int(d)].append((int(seq),int(beta),int(k),fen,tuple(map(int,[base,*scores]))))
    disputed=[]
    profile=[[0]*7 for _ in range(3)]
    for (g,d),events in by_group.items():
        quota=sum(e[4][0]>=e[2] for e in events)
        cuts=[]
        for i in range(4):
            order=sorted(events,key=lambda e:(e[2]-e[4][i],e[0]))
            cuts.append({e[0] for e in order[:quota]})
        for seq,beta,k,fen,scores in events:
            flags=tuple(seq in selected for selected in cuts)
            old,new=scores[0]>=k,scores[2]>=k
            assert old==flags[0]
            delta=scores[2]-scores[0]
            values=(1,old,new,old and not new,new and not old,delta,abs(delta))
            profile[d]=list(map(sum,zip(profile[d],values)))
            if any(flags) and not all(flags):
                disputed.append(((g-1)//2,beta,fen,flags))
    positions=dict.fromkeys(r[2] for r in disputed)
    labels=dict(zip(positions,(work/"test.labels").read_text().splitlines(),strict=True))
    totals=[[0]*4 for _ in report["ids"]]
    votes=[[0]*4 for _ in range(5)]
    for family,beta,fen,flags in disputed:
        a,b,_=labels[fen].split()
        low=1 if a=="x" else int(int(a)<beta)+int(int(b)<beta)
        for i,flag in enumerate(flags):
            if flag: totals[family][i]+=low
            diff=flag-flags[2]
            votes[0][i]+=diff*low
            # Adversarially assign *unfinished* searches against context.
            votes[1][i]+=diff*low if a!="x" else min(0,2*diff)
            # Give both split and unfinished decisions their worst resolution.
            votes[2][i]+=diff*low if low!=1 else min(0,2*diff)
            # Ordinary sensitivity: each completed depth on its own.
            for depth,answer in enumerate((a,b),3):
                votes[depth][i]+=diff*(1 if answer=="x" else 2*int(int(answer)<beta))
    for family,row in enumerate(report["loss_by_family"]):
        assert totals[family]==[2*sum(r[i] for r in row) for i in range(4)]
    print("Verified",len(disputed),"disagreements across",len(totals),"families.")
    print("No volume matching: n, old cuts, context cuts, removed, added, mean delta/absolute cp")
    for d,values in enumerate(profile):
        print(d,*values[:5],*(round(x/values[0],3) for x in values[5:]))
    print("Fewer false cuts vs original, constant, self, permuted")
    for label,row in zip(("primary","unfinished worst","split + unfinished worst","depth 4","depth 5"),votes):
        print(label,[x/2 for x in row])


if __name__=="__main__": main()
