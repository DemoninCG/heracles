"""Reproduce model.md with Python 3, standard library only. No engines or downloads."""

from math import comb, log, log10, sqrt
from statistics import mean


def score(gap):
    return 1 / (1 + 10 ** (-gap / 400))


def elo(p):
    return 400 * log10(p / (1 - p))


def inverse(fn, target):
    lo, hi = 0, 5000
    for _ in range(64):
        mid = (lo + hi) / 2
        if fn(mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


# First 100 ranked rows, https://www.olimpbase.org/Elo/Elo199601e.html.
# Counts include all titles, break ties by the site's order, omit unranked x.
jan = {2775: 2, 2770: 1, 2735: 2, 2725: 1, 2700: 2, 2690: 1, 2675: 1,
       2670: 2, 2665: 2, 2660: 3, 2655: 1, 2650: 3, 2645: 4, 2640: 1,
       2635: 5, 2630: 4, 2625: 4, 2620: 2, 2615: 8, 2610: 7, 2605: 4,
       2600: 5, 2595: 6, 2590: 9, 2585: 12, 2580: 8}
ranked = sorted((r for r, count in jan.items() for _ in range(count)), reverse=True)
assert (len(ranked), sum(ranked)) == (100, 262340)


def pool(h, n=100):
    return mean(score(h - r) for r in ranked[:n])


def binomial(n, i, p):
    return comb(n, i) * p**i * (1 - p)**(n - i)


def worst_tail(n, points, p):
    """Upper bound on P(points or fewer). Assumes independence, each mean >= p >= .5.

    At fixed mean p every WDL law mixes W/L and W/D. Multilinearity makes
    a vertex worst over differing draw probabilities. Enumerate m W/D games
    with D prob 2q and n-m W/L with L prob q, where q=1-p.
    """
    assert .5 <= p <= 1
    q = 1 - p
    return max(sum(binomial(m, d, 2*q) * binomial(n-m, l, q)
                   for d in range(m + 1) for l in range(n-m + 1)
                   if 2*l + d >= 2*(n-points)) for m in range(n + 1))


def iid_tail(n, points, p, draws):
    w, l = p - draws/2, 1 - p - draws/2
    assert min(w, l, draws) >= -1e-12
    return sum(comb(n, i) * comb(n-i, j) * w**i * draws**j * l**(n-i-j)
               for i in range(n+1) for j in range(n+1-i) if i + j/2 <= points)


def davidson(h, k=2.37, d0=.29):
    u = 10**(k*h/400)
    v = 2*d0/(1-d0) * sqrt(u)
    return (u + v/2) / (u + v + 1)


def ols(x, y):
    a, b = mean(x), mean(y)
    slope = sum((i-a)*(j-b) for i, j in zip(x, y))/sum((i-a)**2 for i in x)
    return b - slope*a, slope


# Data sources and caveats in model.md. All estimates here are conditional.
kas = 2775
claim = 3300
p0 = score(claim - kas)
target = kas + elo(.9)
bonn = 2750 + elo(4/6)
ccrl_fritz = 2842

# SSDF 2023 (machine list) and project ratings, same row order as the local
# SSDF_to_Anchor_Scale_13Dec2026.md lines 52-66. Project ratings are rounded.
ssdf = [1497, 1555, 1640, 1745, 1726, 1698, 1749, 1834, 1931, 1900, 1977,
        1911, 2097, 2102, 2145]
project = [1805, 1866, 1818, 1929, 1936, 1931, 1986, 2017, 2080, 2071,
           2127, 2109, 2242, 2345, 2301]
x0, h0 = mean(ssdf[-3:]), mean(project[-3:])
xa = 2845 + mean([2896-2781, 3055-2909])  # guessed SSDF coordinate of Bonn


def machine(c):
    return 3196 + (c-3205)*(3318-3196)/(3343-3205)


def through_two(c=3300, x=xa, h=bonn, low=h0, shift=0):
    return h + (h-low) * (machine(c) + shift - x) / (x - x0)


def rybka(material_change):
    odds = [(2, 50), (2, 500 + material_change), (4, 450 + material_change)]
    return inverse(lambda h: sum(n*score(h-2705-handicap) for n,handicap in odds), 3.5)


if __name__ == "__main__":
    print("H vs Jan Kasparov, July Kasparov, Jan 2700/2600/2500, Jan top 10/100 (%)")
    for h in (3300, 3213, 3387, 3200, target, 3100, through_two(), 3000, 2900, 2800, 2775):
        print(f"{h:7.2f}", *(f"{s*100:6.3f}" for s in
              [score(h-r) for r in (2775, 2785, 2700, 2600, 2500)] + [pool(h,10),pool(h)]))
    for s in (.5, .6, .65, .7, .75, .8, .85, .9, .95):
        print("score, H, overstatement", s, kas+elo(s), claim-kas-elo(s))
    print("90% top 10/100", *(inverse(lambda h: pool(h,n), .9) for n in (10,100)))
    print("draw caps", *(2*(1-score(h-kas)) for h in (3300, target, 3100, 3000)))
    print("draw floors and corresponding maximum H", [(d, kas+elo(1-d/2)) for d in (.1,.2,.3,.4,.5)])
    print("early and late rates", (3109-2846)*log(3)/log(10), 3180-3109)
    print("machine time cases", [3180+71*log(t/30,3)*k for t,k in ((180,.5),(180,1),(360,1))])
    print("human references", kas+elo(2/6), 2795+elo(3.5/6), bonn)
    print("Bonn +/- half point", *(2750+elo(s/6) for s in (3.5,4,4.5)))
    print("Bonn +/- one point", *(2750+elo(s/6) for s in (3,5)))
    print("Crafty score vs odds", elo(.865), 400*log10(78/5), elo(.865)/2.37, 400*log10(78/5)/2.37)
    print("Davidson", davidson(100), elo(davidson(100)), .71*2.37, 1/(.71*2.37))
    x1 = machine(claim)
    a,b = ols(ssdf,project)
    print("OLS and extrapolation", a,b,a+b*x1,a+b*xa)
    print("two-anchor inputs; slope and multiplier", x0,h0,xa,bonn,x1,(bonn-h0)/(xa-x0),(x1-x0)/(xa-x0))
    for c in (3180,3238,3296,3300,3341):
        print("two-anchor", c,machine(c),through_two(c),claim-through_two(c),score(through_two(c)-kas))
    for delta in (-100, 100):
        print("sensitivity: delta, Bonn X, port X, Bonn H, vintage H", delta,
              through_two(x=xa+delta),through_two(shift=delta),through_two(h=bonn+delta),through_two(low=h0+delta))
    print("Bonn +/- half point two-anchor", [through_two(h=2750+elo(s/6)) for s in (3.5,4.5)])
    print("two-anchor proxy alternatives", [(x,through_two(x=x)) for x in (2896,2960,2991,3055)])
    print("upper slope needed", [(t,(t-bonn)/(x1-xa)) for t in (3000,3100,target,3200,3300)])
    print("direct CCRL b, H at net discount 0/100/200; net discount at H=3300/3200/90%/3100/3000/tie")
    for b in (.5,.65,.82,1):
        print(b, *(round(bonn+b*(claim-ccrl_fritz-u),2) for u in (0,100,200)), ";",
              *(round(claim-ccrl_fritz-(t-bonn)/b,2) for t in (3300,3200,target,3100,3000,kas)))
    print("p0",p0)
    for n,points in [(6,4.5),(6,5),(10,7.5),(10,8),(10,8.5),(10,9),(20,16.5),(20,17),(50,44.5),(50,45)]:
        print("n, cutoff, worst, no draws, max draws",n,points,worst_tail(n,points,p0),
              iid_tail(n,points,p0,0),iid_tail(n,points,p0,2*(1-p0)))
    for h in (3000,3100,target):
        p = score(h-kas)
        print("power at H, d=0/max; n 6/10/20/50", h,
              [(round(iid_tail(n,t,p,0),4),round(iid_tail(n,t,p,2*(1-p)),4))
               for n,t in [(6,4.5),(10,7.5),(20,16.5),(50,44.5)]])
    print("Rybka odds, material adjustment -100/0/+100", [rybka(m) for m in (-100,0,100)])
    print("port via Rybka, X adjustment 0/50/100",
          [rybka(0)+(bonn-h0)/(xa-x0)*(x1-3188-dx) for dx in (0,50,100)])
    for h in (3000,3100,target,claim):
        p = score(h-kas)
        print("H, P(win 6-game match), d=0/max", h, *(1-iid_tail(6,3,p,d) for d in (0,2*(1-p))))
