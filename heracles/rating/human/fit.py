"""Human (FIDE) rating as a function of SSDF rating, from machines that played rated humans at classical controls.

Data: FILES below (AEGON 1991-95; one 1999 match; matches and opens 1997-2009); AEGON 1996-97 and three 1995-97 events
(research_notes/Carlini against humans in 1996/period-games.csv; only opponents with a January FIDE rating);
the dedicated machines' human-game ratings used by the anchor pool (fit_27nov_human_b priors).
Model: H = a + b (S - 2500) + u, S = SSDF rating + k log2(speed ratio), u ~ N(0, tau) per program and event.
S is the raw-score refit (ssdf_refit.json); pass `published` to see what the published list would have given.
"""
import collections, csv, json, re, sys
from pathlib import Path
import numpy as np
from scipy.optimize import minimize

HERE = Path(__file__).resolve().parent
REFIT = json.loads((HERE / "ssdf_refit.json").read_text())
PERIOD = HERE.parents[2] / "research_notes/Carlini against humans in 1996/period-games.csv"
FILES = ["games_1991_95.csv", "games_selective_search.csv", "games_1997_2009.csv"]
COL = "published" if "published" in sys.argv else "refit"
C = np.log(10) / 400
P90, MMX = "Pentium 90 MHz", "P200 MHz MMX"
# AEGON label -> (SSDF row, speed of the event's PC relative to that row). 1996: P166; 1997: Pentium Pro 200. Builds that were
# experimental or cannot be matched to a row are left out.
AEGON = {
    1996: {"HIARCS": ("Hiarcs 4 " + P90, 1.84), "GENIUS": ("Genius 4 DOS " + P90, 1.84), "REBEL 7": ("Rebel 7 " + P90, 1.84),
           "MCHESS PRO": ("MChess Pro 5 " + P90, 1.84), "FRITZ": ("Fritz 4 " + P90, 1.84), "NIMZO": ("Nimzo 3 " + P90, 1.84),
           "WCHESS": ("WChess 1.06 " + P90, 1.84), "KALLISTO": ("Kallisto 1.98 " + P90, 1.84), "SHREDDER": ("Shredder 1 " + P90, 1.84),
           "MEPHISTO GENIUS": ("Mephisto Genius 68030 33 MHz", 1), "TASC R30": ("TASC R30 v. 2.5 ARM6 30 MHz", 1),
           "MEPHISTO BERLIN PRO": ("Mephisto Berlin Pro 68020 24 MHz", 1), "SAITEK BRUTE FORCE": ("Saitek Kasparov Brute Force H8 10 MHz", 1)},
    1997: {"HIARCS": ("Hiarcs 6 49MB " + MMX, 1.1), "GENIUS": ("Genius 5 DOS 46MB " + MMX, 1.1), "M CHESS PRO": ("MChess Pro 6 41MB " + MMX, 1.1),
           "FRITZ": ("Fritz 4 " + P90, 2.5), "NIMZO": ("Nimzo 3.5 " + P90, 2.5), "CHESSMASTER 5000": ("Chessmaster 5000 " + P90, 2.5),
           "W CHESS": ("WChess 1.06 " + P90, 2.5), "SHREDDER": ("Shredder 1 " + P90, 2.5), "GANDALF": ("Gandalf 3 64MB " + MMX, 1.1),
           "COMET": ("CometA90 64MB " + MMX, 1.1), "CHESS SYSTEM TAL": ("Chess System Tal 64MB P200 MMX", 1.1),
           "MEPHISTO GENIUS": ("Mephisto Genius 68030 33 MHz", 1), "TASC R30": ("TASC R30 v. 2.5 ARM6 30 MHz", 1),
           "MEPHISTO BERLIN PRO": ("Mephisto Berlin Pro 68020 24 MHz", 1), "MEPHISTO ATLANTA": ("Mephisto Atlanta SH7034 20 MHz", 1),
           "MEPHISTO MILANO PRO": ("Mephisto Milano Pro SH7034 20 MHz", 1), "NOVAG SAPPHIRE": ("Novag Sapphire H8/325 10 MHz", 1)}}
OTHER = {("Bad Godesberg", "Fritz 3"): ("Fritz 3 " + P90, 1), ("Ottawa", "HIARCS 6"): ("Hiarcs 6 49MB " + MMX, 1),
         ("Efimov", "MChess Pro 6"): ("MChess Pro 6 41MB " + MMX, 1)}


def games():
    """(group, year, published SSDF row, log2 speed, opponent FIDE, score, weight)"""
    out, miss = [], collections.Counter()
    for r in (r for f in FILES for r in csv.DictReader(open(HERE / f))):
        row = re.sub(r" \(nearest version\)", "", r["ssdf_row"])
        if row not in REFIT or not r["speed_ratio"]:
            miss[r["program"], row] += 1; continue
        out.append(((r["event"], r["program"], r["year"]), int(r["year"]), row, np.log2(float(r["speed_ratio"])), float(r["opp_rating"]),
                    float(r["points"]), r["confidence"]))
    for r in csv.DictReader(open(PERIOD)):
        y = int(r["year"])
        m = AEGON.get(y, {}).get(r["machine"]) if r["event"] == "AEGON" else OTHER.get((r["event"], r["machine"]))
        if not m or not r["january_fide"]:
            continue
        assert m[0] in REFIT, m
        if (r["event"], y, r["machine"]) and r["event"] in ("Ottawa", "Efimov"):
            pass
        out.append(((r["event"], r["machine"], str(y)), y, m[0], np.log2(m[1]), float(r["january_fide"]), {"W": 1, "D": .5, "L": 0}[r["result"]], "med"))
    return out, miss


def dedicated():
    """(anchor, SSDF row, human rating, sd): the pool's human priors for machines on the list."""
    f = json.load(open("/home/corban/chessmaster/eval/runs/anchor_rr_chess/fit_27nov_human_b/ratings.json"))
    pr = dict(zip(f["anchors"], zip(f["prior_mean"], f["prior_sd"])))
    want = {"supercon": 1640, "fexcelp": 1745, "cforteb": 1726, "cexpert": 1698, "sfortea": 1749, "amsterd": 1834, "dallas32": 1931,
            "fdes2265": 1900, "alm32": 1977, "diablo68": 1911, "risc2500": 2097, "montreux": 2102, "port32t": 2145}
    out = []
    for a, p in want.items():
        rows = [n for n, v in REFIT.items() if v["published"] == p and re.search(KEY[a], n, re.I)]
        assert len(rows) == 1, (a, p, rows, [n for n, v in REFIT.items() if re.search(KEY[a], n, re.I)])
        out.append((a, rows[0], *pr[a]))
    return out


KEY = dict(supercon="super const", fexcelp="par excell|excel", cforteb="forte b", cexpert="expert", sfortea="forte a|expert a", amsterd="amsterdam",
           dallas32="dallas", fdes2265="mach iii", alm32="almeria", diablo68="diablo", risc2500="risc", montreux="montreux", port32t="portorose")


def build(use=lambda g: True, ded=True):
    G, miss = games()
    G = [g for g in G if use(g)]
    keys = {k: i for i, k in enumerate(dict.fromkeys(g[0] for g in G))}
    j = np.array([keys[g[0]] for g in G]); S = np.array([REFIT[g[2]][COL] for g in G]); L = np.array([g[3] for g in G])
    R = np.array([g[4] for g in G]); y = np.array([g[5] for g in G])
    D = dedicated() if ded else []
    d = np.array([[REFIT[r][COL], h, s] for _, r, h, s in D]) if D else np.zeros((0, 3))
    return dict(j=j, S=S, L=L, R=R, y=y, keys=keys, d=d, G=G, D=D)


node, wt = np.polynomial.hermite_e.hermegauss(15); wt = wt / wt.sum()


def nll(t, m, ded_sd=40.0):
    """a, b, k, log tau. Priors: k 65 +- 10 Elo per doubling, b 0.9 +- 0.3, tau about 60. A shared 40 Elo sd on the level of the priors of
    the dedicated machines (national scales) is integrated out."""
    a, b, k, lt = t
    tau = np.exp(lt)
    mu = a + b * (m["S"] + k * m["L"] - 2500) - m["R"]
    z = C * (mu[:, None] + tau * node[None, :])
    ll = m["y"][:, None] * -np.logaddexp(0, -z) + (1 - m["y"][:, None]) * -np.logaddexp(0, z)
    tot = np.zeros((len(m["keys"]), len(node))); np.add.at(tot, m["j"], ll)
    top = tot.max(1); out = -np.sum(top + np.log(np.exp(tot - top[:, None]) @ wt))
    if len(m["d"]):
        s, h, sd = m["d"].T
        V = np.diag(sd ** 2 + tau ** 2) + ded_sd ** 2; r = h - a - b * (s - 2500)
        out += 0.5 * r @ np.linalg.solve(V, r) + 0.5 * np.linalg.slogdet(V)[1]
    return out + 0.5 * ((k - 65) / 10) ** 2 + 0.5 * ((b - 0.9) / 0.3) ** 2 + 0.5 * ((lt - np.log(60)) / 0.5) ** 2


def fit(m):
    o = minimize(nll, [2550, 0.9, 65, 4], args=(m,), method="Nelder-Mead", options=dict(maxiter=8000, maxfev=8000, xatol=1e-4, fatol=1e-7))
    h = np.array([3, 0.01, 1, 0.05]); e = np.diag(h)
    H = np.array([[(nll(o.x + e[i] + e[j], m) - nll(o.x + e[i] - e[j], m) - nll(o.x - e[i] + e[j], m) + nll(o.x - e[i] - e[j], m)) / (4 * h[i] * h[j])
                   for j in range(4)] for i in range(4)])
    return o.x, np.linalg.inv(H)


def show(label, m):
    x, V = fit(m)
    at = lambda s: (x[0] + x[1] * (s - 2500), float(np.array([1, s - 2500]) @ V[:2, :2] @ np.array([1, s - 2500])) ** 0.5)
    print(f"{label:34s} n {len(m['y']):4d}+{len(m['d'])}  a {x[0]:.0f} b {x[1]:.2f}+-{V[1,1]**.5:.2f} k {x[2]:.0f} tau {np.exp(x[3]):.0f}   " +
          "  ".join(f"H({s})={at(s)[0]:.0f}+-{at(s)[1]:.0f}" for s in (2000, 2300, 2500, 2700, 2900)))
    return x, V


if __name__ == "__main__":
    m = build()
    print("scale:", COL, "; left out:", dict(games()[1]))
    x, V = show("all", m)
    show("games only", build(ded=False))
    show("before 1991-95 AEGON was added", build(lambda g: not (g[0][0] == "AEGON" and g[1] < 1996)))
    show("1991-1994", build(lambda g: g[1] <= 1994, False)); show("1995-1997", build(lambda g: 1995 <= g[1] <= 1997, False)); show("1998-2001", build(lambda g: 1998 <= g[1] <= 2001, False)); show("2002-2009", build(lambda g: g[1] >= 2002, False))
    show("without low-confidence rows", build(lambda g: g[6] != "low"))
    show("opponents under 2400", build(lambda g: g[4] < 2400)); show("opponents 2400+", build(lambda g: g[4] >= 2400))
    if COL == "refit":
        (HERE / "fit.json").write_text(json.dumps(dict(x=x.tolist(), cov=V.tolist()), indent=1) + "\n")
