"""Run with python3; sources, sample selection and qualifications in elite.md.
Results are in engine perspective and round order, including repeated humans.
No external packages, engine calls, simulations or network access.
"""
from math import log10, sqrt, inf, comb
from statistics import mean

data = {}
def event(key, ratings, results):
    if isinstance(ratings, int):
        ratings = [ratings] * len(results)
    assert len(ratings) == len(results) and key not in data
    data[key] = list(zip(ratings, results))

event("blue96", 2775, "WLDDLL")
event("blue97", 2795, "LWDDDW")
event("anand98", 2795, "DL")
event("dortmund", [2702,2615,2755,2667,2770,2660,2762,2649,2743], "DWDDLDDLW")
event("vanWely", 2697, "WLWL")
event("sh6", 2553, "WL")
event("bahrain", 2807, "DLLDWWDD")
event("sh7", 2624, "WW")
event("bareev", 2729, "DDDD")
event("juniorNY", 2847, "LDWDDD")
event("x3d", 2830, "DWLD")
event("volkovDF", 2620, "WW")
# Bilbao: opponents indexed by year and program, not a full double round robin.
T, P, K = 2757, 2710, 2576
event("f04", [K,P,T,K], "WDWW")
event("j04", [T,K,P,T], "DLDD")
event("h04", [P,T,K,P], "WDWW")
event("sh8", 2568, "DD")
event("adams", 2737, "WDWWWW")
R, P, A = 2670, 2704, 2653
event("f05", [A,P,R,A], "WLDD")
event("j05", [P,R,A,P], "WDWD")
event("h05", [R,A,P,R], "WDWD")
event("bonn", 2750, "DWDDDW")
# Outside the core samples: time/color odds; later handheld; engine-engine.
event("ehlvest", 2629, "WDWWDD")
event("mercosur", [2406,2507,2453,2469,2522,2424,2357,2401,2342,2390], "WDWWWWWWWW")
event("vsShredder", 0, "WWDDDDWD")

def games(keys):
    assert len(keys.split()) == len(set(keys.split()))
    return [row for k in keys.split() for row in data[k]]

def logistic(d):
    return 1 / (1+10**(-d/400))

def summary(rows):
    ratings, outcomes = zip(*rows)
    w, d, l = [outcomes.count(x) for x in "WDL"]
    score = w+d/2
    # Invert the expectation and a working score test; for equal ratings
    # these bounds agree with transforming Wilson endpoints (fractional S).
    def solve(z):
        if w == len(rows) and z >= 0:
            return inf
        if l == len(rows) and z <= 0:
            return -inf
        lo, hi = -5000, 8000
        for _ in range(80):
            mid = (lo+hi)/2
            p = [logistic(mid-r) for r in ratings]
            if sum(p)-score < z*sqrt(sum(q*(1-q) for q in p)):
                lo = mid
            else:
                hi = mid
        return (lo+hi)/2
    return f"{w}/{d}/{l} {score:g}/{len(rows)} opp {mean(ratings):.1f}", [solve(z) for z in (0,-1.96,1.96)]

def show(label, rows):
    text, vals = summary(rows)
    print(f"{label:15s} {text:30s}", *(f"{v:.1f}" for v in vals))

groups = {
    "bil04": "f04 j04 h04", "bil05": "f05 j05 h05",
    "bilAll": "f04 j04 h04 f05 j05 h05",
    "bilF": "f04 f05", "bilJ": "j04 j05", "bilH": "h04 h05",
    "bilSoftware": "f04 j04 f05 j05", "hydra32": "adams h05",
    "hydraAll": "adams h04 h05", "df8": "x3d volkovDF",
    "shredder": "sh6 sh7 sh8", "champ": "bahrain juniorNY x3d bonn",
    "software": "bahrain juniorNY x3d bonn f04 j04 f05 j05",
    "noX3d": "bahrain juniorNY bonn f04 j04 f05 j05",
    "FritzCCRL": "f04 f05 bonn",
    "remote": "sh6 sh7 volkovDF sh8",
    "otherSoftware": "dortmund vanWely bareev sh6 sh7 volkovDF sh8",
}
for k, rows in data.items():
    show(k, rows)
for name, keys in groups.items():
    show(name, games(keys))

# Conditional model: human-performance intercept at the target list value
# plus b times each program's nominal distance from that target.
def conditional(label, refs, target, b):
    rows = [(r-b*(rating-target), outcome)
            for k,rating in refs.items() for r,outcome in data[k]]
    mu = sum(logistic(target-r) for r,_ in rows)
    show(f"{label} b={b}", rows)
    if b == 1:
        print(f"Expected points with no adjustment: {mu:.3f} / {len(rows)}")

fritz = dict(f04=2703, f05=2749, bonn=2842)
for b in (0,.25,.4,.5,.75,1):
    conditional("CCRL", fritz, 3300, b)
    conditional("Bonn", {"bonn":2842}, 3300, b)
    print("If 2775 maps to itself, expected total:", round(sum(
        logistic(2775+b*(c-2775)-r)
        for k,c in fritz.items() for r,_ in data[k]), 3))
for drop in fritz:
    conditional("omit "+drop, {k:r for k,r in fritz.items() if k!=drop},3300,1)
conditional("10.1", dict(fritz,bonn=2903),3300,1)
conditional("SSDF", dict(f04=2754,f05=2814),3300,1)
for r in (2775,2870,2900,3000,3050,3100,3150,3180,3200,3300):
    print(r,"vs 2775:", round(100*logistic(r-2775),2),"%")
print("90% vs 2775 needs",2775+400*log10(9))
for score in (43.5/55, 37.5/52, 35/56, 19.5/30, 31.5/42, 5.5/8):
    print(score,400*log10(score/(1-score)))

# If the mean score is p >= 1/2, P(W) is between 2p-1 and p.
# A score >= 5.5/6 requires either six wins, or five and one draw.
for r in (2850,2900,3000,3154,3300):
    p=logistic(r-2737)
    low=2*p-1
    print(r,"Hydra mean",p,"P(>=5.5) endpoints", p**6, low**6+6*(1-low)*low**5)
# A draw-agnostic upper bound: if a program really scores p against an
# opponent, P(nonwin) <= 2*(1-p); 4/6 with four draws requires >=4 nonwins.
for r in (3000,3100,3200,3300):
    q=min(1,2*(1-logistic(r-2750)))
    print(r,"Bonn P(>=4 nonwins) <=",sum(comb(6,j)*q**j*(1-q)**(6-j) for j in range(4,7)))
