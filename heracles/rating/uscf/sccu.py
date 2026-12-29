"""British grades <-> FIDE in 1983 and 1984: Southern Counties grading lists (OCR text from BritBase) against the FIDE lists around them."""
import difflib, re, sys
import numpy as np
from equate import boot, usmap
sys.path.insert(0, "/home/corban/heracles/heracles/rating/uscf/ocr")
from fide_old import load
D = "/home/corban/heracles/heracles/rating/uscf/ocr/"
N = str.maketrans({"*": "4", "O": "0", "I": "1", "l": "1", "S": "5"})
ROW = re.compile(r"(?:^|\s)J?\s?[AYQO0]\s?([12I][\dO*IlS]\s?[\dO*IlS])\s+([A-Z][A-Z0-9'\- ]*?[A-Z0-9])\s{1,}([A-Z][A-Za-z]{0,4})\b\s(.{0,45})")
W = lambda s: re.sub(r"[^A-Z]", "", s.upper().replace("0", "O").replace("1", "I"))


def grades(y):
    out = []
    for l in open(f"{D}sccu{y}.txt", encoding="utf-8", errors="replace"):
        for m in ROW.finditer(l):
            g = int(re.sub(r"\s", "", m[1]).translate(N))
            if 185 <= g <= 260: out.append((W(m[2]), m[3].upper().replace("0", "O"), g, l.strip()[:130]))
    return out


def sim(a, b):
    t = str.maketrans("OCQ", "DGD"); return difflib.SequenceMatcher(None, a.translate(t), b.translate(t)).ratio()


def same(q, ini, name):
    """second initials must agree when both lists print one; a spelled-out first name (JOHN H) must be the FIDE one"""
    full = re.search(r"\b[A-Z0]{4,} ([A-Z0]{4,})\b(?: ([A-Z]) )?", q[3]) if len(q[1]) > 3 else None
    if len(q[1]) > 3: return W(name.partition(",")[2])[:4] == W(q[1])[:4]
    return len(q[1]) < 2 or len(ini) < 2 or sim(q[1][1], ini[1]) > .9


rows, seen = [], []
for y, keys in ((1983, ("198307", "198401")), (1984, ("198407", "198501"))):
    G = grades(y); F = {}
    for k in keys:
        for n, t, fed, r, x in load(k):
            if fed in ("ENG", "SCO", "WLS", "IRL") and not x: F.setdefault(n, []).append(r)
    k = 0
    for n, r in F.items():
        s, _, g = n.partition(","); s, g = W(s), W(g)
        ini = "".join(w[0] for w in re.sub(r"[^A-Za-z ]", " ", n.partition(",")[2]).upper().split())
        c = [q for q in G if sim(q[0], s) >= .86 and q[1][:1] == g[:1] and same(q, ini, n)]
        if len({q[2] for q in c}) == 1: rows.append((n, y, np.mean(r), 600 + 8 * c[0][2], c[0][2], c[0][3])); k += 1
        elif c: seen.append((n, r, [(q[0], q[1], q[2]) for q in c]))
    print(y, "graded 185+ read:", len(G), "| FIDE British:", len(F), "| matched:", k)
if "-v" in sys.argv:
    for r in sorted(rows): print(r[1], r[0], r[2], r[4], f"{r[3] - r[2]:+.0f}", "|", r[5][:110])
    print("ambiguous", seen)
f, u, g = (np.array([r[i] for r in rows]) for i in (2, 3, 0))
print(f"{len(rows)} pairs, plain mean formula - FIDE {np.mean(u - f):+.0f}, median {np.median(u - f):+.0f}, sd {np.std(u - f):.0f}")
for lo in range(2150, 2600, 50):
    s = (u >= lo) & (u < lo + 50)
    if s.sum() > 2: print(f"  formula {lo}: n {s.sum()}, FIDE - formula {np.mean((f - u)[s]):+.0f}")
t, d, e, at = boot(f, u, 2200, 150, group=g)
print("formula - FIDE at", at, "|", " ".join(f"{a:+.0f}+-{b:.0f}" for a, b in zip(d, e)))
