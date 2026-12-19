"""Render a compact numerical appendix from the scored evidence."""
from local import HERE, OUT, load, start


def interval(v):
    return "{:+.2f} [{:+.2f}, {:+.2f}]".format(*v)


def row(*fields):
    return "| "+" | ".join(map(str,fields))+" |"


def header(*fields):
    return [row(*fields),row("---",*["---:"]*(len(fields)-1))]


def two(v):
    return " / ".join("{:+d}".format(sum(v[i:i+2])//2) for i in (0,2))


def appendix():
    rules=load(OUT/"rules.json")
    lines=["# R24–25 · Numerical appendix","",
           "[Interpretation and methods](README.md) · [R24](R24.md) · [R25](R25.md) · [generator](tables.py)",
           "","## Fit optima","",
           "Absolute net caller corrections at +1,+2 and extra suffix counts vs X01. "
           "P = ordinary, U = no reductions at this caller. PS fits P, US fits U, "
           "RS maximizes the lower total. The last column counts wirings where "
           "the P-only optimum already earns at least as much on U as on P. "
           "For each such wiring the robust floor is proved by the P-only solution, "
           "though tie breaking may change the returned table.","",
           *header("Family","PS: P / U / work","US: P / U / work","RS: P / U / work","U ≥ P on PS")]
    bases=("curve","history","state","HS","HK")
    for f in bases:
        wires=rules["menu"]["PS-"+f]
        totals=[]
        for prefix in ("PS","US","RS"):
            p=rules["programs"][prefix+"-"+f]
            totals.append(" / ".join(f"{p[k]:+,}" for k in ("P","U","extra")))
        lines.append(row(f,*totals,f"{sum(x[1]>=x[0] for x in wires)}/{len(wires)}"))
    for split in ("check","tune","fit"):
        out=load(OUT/(split+"-score.json"))
        lines.extend(["","## "+split.title(),"",
            f"[Scores](evidence/{split}-score.json): {out['opportunities']:,} opportunities; "
            f"{out['disputes']:,} disputes; {out['groups']} opening groups.",
            "","### R24 · What the judges did","",
            "Total counts from caller entry **on disputes only**. "
            "Reach, reduction and retries refer to the target in P. "
            "A/B gives the number of cutoffs unique to A, then unique to B.","",
            *header("h","P reach","Reduced","Retried","P / F","P / U","P counts","F counts","U counts")])
        judges=out["stats"]["judges"]
        p=judges["P"]
        for i in range(4):
            diff=out["stats"]["disagreements"]
            lines.append(row(i+1,p["reach"][i],p["reduced"][i],p["retried"][i],
                *(f"{a[i]} / {b[i]}" for a,b in (diff["F/P"][::-1],diff["P/U"])),
                *(f"{judges[k]['work'][i]:,}" for k in "PFU")))
        lines.extend(["","### R24 · Attribution","",
            "Net changes in agreement vs X01, counts of decisions averaged over "
            "+1,+2 then +3,+4. Each column is a total, not a change from the previous "
            "column. ‘Caller vs C’ deliberately judges the caller with the move's vote.","",
            *header("Rule","Child vs C","Caller vs C","T","J","F","P","U")])
        for name,entry in out["table"].items():
            if name!="X" and not name.startswith(("US-","RS-")):
                lines.append(row(name,*map(two,entry["net"])))
        lines.extend(["","### R24 · Judge contrasts","",
            "Change in net caller credit per 10,000 opportunities with pointwise 95% "
            "intervals. The program itself is held fixed.","",
            *header("Rule","Judge change","h=1,2","h=3,4")])
        for name in ("CS-state","PS-curve"):
            for k in ("F/P","U/P"):
                lines.append(row(name,k.replace("/"," − "),*map(interval,out["steps"][name][k])))
        lines.extend(["","### R25 · Candidate contrasts","",
            "Paired differences per 10,000 opportunities. Primary comparisons are "
            "the first three rows at +3,+4 on check. The cost columns give relative "
            "work changes in percent over all sampled opportunities.","",
            *header("First / second","P +1,+2","U +1,+2","P +3,+4","U +3,+4","Child %","Suffix %")])
        for name,entry in out["contrasts"].items():
            if name.split("/")[0] in rules["programs"]:
                lines.append(row(name,*(interval(entry[k][i]) for i in (0,1) for k in "PU"),
                                 *map(interval,entry["work"])))
    return "\n".join(lines)+"\n"


if __name__=="__main__":
    start()
    text=appendix()
    with (HERE/"tables.md").open("x") as f:
        f.write(text)
