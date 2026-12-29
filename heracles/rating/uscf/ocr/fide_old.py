"""OlimpBase FIDE lists 1985-95: [(name, title, fed, rating, inactive)]. IDs are printed from 1990-91 on only."""
import re, html
from pathlib import Path
R = re.compile(r"^\s*(?:x|\d+=?)?\s*(?:\d{5,}\s+)?(\S.*?)\s{2,}([a-z]*)\s*([A-Z]{3})\s+(\d{4})\b")
def load(key, d="/home/corban/chessmaster/downloads/fide_lists_1983_99"):
    out, bad = [], []
    for l in Path(d, f"{key}.html").read_text(encoding="latin-1").splitlines():
        if 'href="player/' not in l: continue
        t = html.unescape(re.sub(r"<[^>]+>", "", l)); m = R.match(t)
        if not m: bad.append(t); continue
        out.append((m[1].strip(), m[2], m[3], int(m[4]), bool(re.match(r"^\s*x\s", t))))
    assert len(bad) < 5, (key, len(bad), bad[:3])
    return out
if __name__ == "__main__":
    for k in ('198601','198701','198801','198901','199001','199101','199201','199501'):
        L=load(k); u=[r for r in L if r[2]=='USA']; r=sorted(x[3] for x in u)
        print(k,len(L),'USA',len(u),'min',r[0],'median',r[len(r)//2],'max',r[-1],'inactive',sum(x[4] for x in u), u[50][:4])
