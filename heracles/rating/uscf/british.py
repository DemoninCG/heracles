"""British grades <-> FIDE, 1994-97. ECF rating lists (July, three-figure grades, with FIDE IDs) against the FIDE list of the same July.

U = 600 + 8 x grade is the usual formula (Hallsworth's too), so usmap(...) - fide is the error of that formula.
"""
import csv, html, re, sys
import numpy as np
from equate import boot, fit, usmap

ECF, FIDE = "/home/corban/chessmaster/downloads/ecf/rating_list_%d-07-01.csv", sys.argv[1] if len(sys.argv) > 1 else "/home/corban/chessmaster/downloads/fide_lists_1983_99"
R = re.compile(r"^\s*(?:x|\d+=?)?\s*(\d{5,})\s+(.+?)\s{2,}([a-z]*)\s*([A-Z]{3})\s+(\d{4})\b(.*)$")


def fide(key):
    out = {}
    for l in open(f"{FIDE}/{key}.html", encoding="latin-1"):
        if 'href="player/' in l:
            m = R.match(html.unescape(re.sub(r"<[^>]+>", "", l)))
            if m:
                b = re.search(r"\b(19\d\d)\.\d\d\.\d\d", m[6]); g = re.match(r"\s*(?:[+-]?\d+)?\s+(\d+)\b", m[6])
                out[m[1]] = (m[2].strip(), int(m[5]), int(b[1]) if b else None, m[4], bool(re.match(r"^\s*x", l)))
    return out


def pairs(y, cats="AB", minage=20):
    F, out = fide(f"{y}07"), []
    for r in csv.DictReader(open(ECF % y, encoding="utf-8-sig")):
        f = F.get(r["FIDE_no"])
        if not f or not r["original_standard"] or r["standard_original_category"] not in cats or f[4]:
            continue
        a, b = r["full_name"].split(",")[0].lower(), f[0].split(",")[0].lower()
        if a[:4] != b[:4] or (f[2] and y - f[2] < minage):
            continue
        out.append((r["FIDE_no"], f[1], 600 + 8 * int(r["original_standard"]), f[2] is None, f[3]))
    return out


if __name__ == "__main__":
    at = (2000, 2100, 2200, 2300, 2400, 2500); P = {y: pairs(y) for y in (1994, 1995, 1996, 1997)}
    print("formula minus FIDE at true FIDE strength", at)
    for y, p in P.items():
        f = np.array([x[1] for x in p]); u = np.array([x[2] for x in p])
        t, d, e, _ = boot(f, u, 2000, 100, at)
        print(y, len(p), "players; FIDE min %d, below 2200: %d; plain mean %+.0f, sd %.0f |" % (f.min(), (f < 2200).sum(), (u - f).mean(), (u - f).std()), " ".join(f"{a:+.0f}+-{b:.0f}" for a, b in zip(d, e)))
    for lab, sel in (("all years", lambda x: True), ("ENG only", lambda x: x[4] == "ENG"), ("birth date known", lambda x: not x[3])):
        q = [x for p in P.values() for x in p if sel(x)]; f, u, g = (np.array([x[k] for x in q]) for k in (1, 2, 0))
        t, d, e, _ = boot(f, u, 2000, 150, at, group=g)
        print(f"{lab:17s} {len(q)} pairs, {len(set(g))} players |", " ".join(f"{a:+.0f}+-{b:.0f}" for a, b in zip(d, e)), "| w %.0f sF %.0f sU %.0f" % tuple(np.exp(t[[1, 4, 5]])))
    f, u, g = (np.array([x[k] for p in P.values() for x in p]) for k in (1, 2, 0))
    print("\nby grade (all years):  mean FIDE - formula")
    for lo in range(1950, 2700, 100):
        s = (u >= lo) & (u < lo + 100)
        if s.sum() > 10: print(f"  formula {lo}-{lo + 99}  n {s.sum():4d}  {(f - u)[s].mean():+.0f}")
