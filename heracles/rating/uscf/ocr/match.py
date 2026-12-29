"""Match FIDE-rated US players (January list) with their USCF rating in the annual list printed the same month. Writes pairs.csv."""
import csv, glob, re, sys, collections, difflib, unicodedata
sys.path.insert(0, sys.path[0])
from fide_old import load
YEARS = [int(a) for a in sys.argv[1:]] or range(1986, 1992)
FIRST = {1986: 29, 1987: 31, 1988: 35, 1989: 32, 1990: 33, 1991: 73}
up = lambda s: re.sub(r"[^A-Z ,]", "", unicodedata.normalize("NFD", s).upper().replace("-", " ").replace(".", " "))
NICK = [("MICHAEL", "MIKE"), ("ROBERT", "BOB"), ("WILLIAM", "BILL"), ("JAMES", "JIM"), ("RICHARD", "RICK", "DICK"), ("THOMAS", "TOM"), ("DANIEL", "DAN", "DANNY"), ("DAVID", "DAVE"), ("STEVEN", "STEPHEN", "STEVE"),
        ("EDWARD", "ED", "EDDIE"), ("KENNETH", "KEN"), ("JOSEPH", "JOE"), ("GREGORY", "GREG"), ("CHARLES", "CHUCK"), ("JEFFREY", "JEFF"), ("RONALD", "RON"), ("DONALD", "DON"), ("ANTHONY", "TONY"), ("LAWRENCE", "LARRY"),
        ("CHRISTOPHER", "CHRIS"), ("NICHOLAS", "NICK"), ("ALEXANDER", "ALEX", "ALEKSANDR"), ("BENJAMIN", "BEN"), ("LEONID", "LEN"), ("PETER", "PETE"), ("VICTOR", "VIKTOR"), ("IGOR", "IGER"), ("GENNADY", "GENNADI"), ("MARK", "MARC")]
def first(a, b):
    a, b = a.split()[:1], b.split()[:1]
    if not a or not b: return False
    a, b = a[0], b[0]
    if a == b or (min(len(a), len(b)) >= 1 and (a.startswith(b) or b.startswith(a))): return True
    if len(a) > 3 and len(b) > 3 and difflib.SequenceMatcher(None, a, b).ratio() > .82: return True
    return any(any(a == x or (len(a) >= 4 and x.startswith(a)) for x in n) and any(b == x or (len(b) >= 4 and x.startswith(b)) for x in n) for n in NICK)
def rows(y):
    """(surname, given, state, rating, letter, page, list) with list 'M' for the masters' block"""
    out = []
    for f in sorted(glob.glob(f"/tmp/opencode/uscf/rows/{y}_*.tsv")):
        for l in open(f, encoding="utf-8"):
            c = l.rstrip("\n").split("\t")
            if len(c) < 8 or not c[5]: continue
            n = up(c[3].replace(".", ",", 1) if "," not in c[3] else c[3])
            s, _, g = n.partition(",")
            if not g: s, _, g = n.partition(" ")
            r = int(c[5]); out.append((s.replace(" ", ""), g.strip(), c[4], r, c[6], int(c[1])))
    return out
def main():
    w = csv.writer(open("/tmp/opencode/uscf/pairs.csv", "w")); w.writerow("year name title fide uscf n_read readings state provisional uscf_name status".split())
    for y in YEARS:
        U = rows(y); by = collections.defaultdict(list)
        for u in U: by[u[0][:3]].append(u)
        allp = [u for u in U if u[0]]
        st = collections.Counter()
        for name, title, fed, fr, inact in load("199901" if y == 1998 else f"{y}01"):
            if fed != "USA": continue
            s, _, g = up(name).partition(","); s = s.replace(" ", ""); g = g.strip()
            pool = by[s[:3]] + [u for u in allp if u[0][:3] != s[:3] and u[0][1:4] == s[1:4]]
            c = [u for u in pool if (u[0] == s or (len(s) >= 5 and len(u[0]) >= 5 and difflib.SequenceMatcher(None, u[0], s).ratio() >= .86)) and first(u[1], g)]
            ex = [u for u in c if u[0] == s]; c = ex or c
            hi = [u for u in c if u[3] >= 1900]
            # exact full first name beats an initial or a nickname
            fx = [u for u in hi if u[1].split()[:1] == g.split()[:1]]; hi = fx or hi
            r = collections.Counter(u[3] for u in hi)
            ppl = {(u[2]) for u in hi}
            if not hi: stt = "none"
            elif len(r) == 1: stt = "ok"
            elif max(r) - min(r) <= 0: stt = "ok"
            else: stt = "conflict"
            st[stt + ("2" if stt == "ok" and len(hi) > 1 else "")] += 1
            w.writerow([y, name, title, fr, hi[0][3] if stt == "ok" else "", len(hi), " ".join(f"{u[3]}{u[4]}@{u[5]}{u[2]}" for u in hi), "/".join(sorted(ppl)), int(any("/" in u[4] for u in hi)), hi[0][0] + "," + hi[0][1] if hi else "", stt])
        print(y, "list rows", len(U), "| FIDE USA:", dict(st))
main()
