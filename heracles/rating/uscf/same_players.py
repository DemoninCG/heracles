"""The same players on the FIDE lists of January 1986 and January 1998, by age (birth dates from the later lists). Change = drift of the scale + ageing;
it cannot separate the two, but players of 28 to 38 bracket the peak and should lose little by ageing.   python same_players.py"""
import re, html, sys
import numpy as np
D = "/home/corban/chessmaster/downloads/fide_lists_1983_99/%s.html"
R = re.compile(r"^\s*(?:x|\d+=?)?\s*(?:\d{5,}\s+)?(\S.*?)\s{2,}([a-z]*)\s*([A-Z]{3})\s+(\d{4})\b(.*)$")


def load(k):
    out = {}
    for l in open(D % k, encoding="latin-1"):
        if 'href="player/' not in l: continue
        pid = re.search(r'href="player/([^"]+)"', l)[1]; m = R.match(html.unescape(re.sub(r"<[^>]+>", "", l)))
        if m:
            b = re.search(r"\b(1[89]\d\d)\.\d\d\.\d\d", m[5]); out[pid] = (m[1].strip(), int(m[4]), int(b[1]) if b else None, "f" in m[2] or " w" in m[5][:6])
    return out


if __name__ == "__main__":
    A, B = load("198601"), load(sys.argv[1] if len(sys.argv) > 1 else "199801"); C = {}
    for k in ("199501", "199601", "199701", "199801", "199901"):
        for p, v in load(k).items():
            if v[2]: C[p] = v[2]
    P = np.array([(A[p][1], B[p][1], 1986 - C[p]) for p in A if p in B and p in C], float); print(len(A), len(B), "both, with birth date:", len(P))
    s = P[:, 0] >= 2250; P = P[s]; d = P[:, 1] - P[:, 0]
    for lo, hi in ((10, 18), (18, 23), (23, 28), (28, 33), (33, 38), (38, 43), (43, 50), (50, 60)):
        m = (P[:, 2] >= lo) & (P[:, 2] < hi); print(f"age in 1986 {lo}-{hi - 1}: n {m.sum():4d}  change {d[m].mean():+.0f} +- {d[m].std() / max(1, m.sum()) ** .5:.0f}  | rated 2400+ then: n {(m & (P[:, 0] >= 2400)).sum()}  {d[m & (P[:, 0] >= 2400)].mean():+.0f}")
