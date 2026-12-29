"""Re-rate the SSDF list from its own raw match scores, so that none of the list's level decisions enters.

The SSDF has moved its published level several times. The full list of 31 December 2023 also prints every match score,
each one twice (once under either computer). Opponents are abbreviated; an abbreviation is resolved to the computer whose own
block holds the mirrored scores. Ratings are then a plain maximum-likelihood fit of expected score = 1/(1+10^(-d/400)).

  python -I ssdf_raw.py ssdf_long.txt OUT.json
"""
import collections, json, re, sys
import numpy as np
from scipy.optimize import linear_sum_assignment

txt = open(sys.argv[1], encoding="latin-1").read().split("\n")
HEAD = re.compile(r"^\s*(\d+) (.+?), (\d{3,4})\s*$")
ROW = re.compile(r"^\s*(\d+) (.+?)\s+(\d{3,4})\s+(\d+)\s+-(\d+)\s+(\d+)\s+(\d+)%\s+(\d+)\s*$")
CELL = re.compile(r"(\S.*?)\s+(\d+(?:,5)?)-(\d+(?:,5)?)(?=\s|$)")
table, blocks, cur = {}, collections.defaultdict(list), None
for line in txt:
    line = line.rstrip("\t \r")
    if (m := ROW.match(line)):
        table[int(m[1])] = dict(name=re.sub(r"\s+", " ", m[2]), rating=int(m[3]), games=int(m[6]), pct=int(m[7])); continue
    if (m := HEAD.match(line)):
        cur = int(m[1]); continue
    if cur is None:
        continue
    end = 0
    for m in CELL.finditer(line):
        blocks[cur].append((re.sub(r"\s+", " ", m[1].strip()), float(m[2].replace(",", ".")), float(m[3].replace(",", "."))))
        end = m.end()
    if line[end:].strip():
        blocks[cur].append((None, line[end:], 0))
bad = [(b, c) for b, v in blocks.items() for c in v if c[0] is None]
print(len(table), "computers;", len(blocks), "blocks;", sum(map(len, blocks.values())), "cells;", len(bad), "unparsed", bad[:5])
blocks = {b: [c for c in v if c[0]] for b, v in blocks.items()}

abbr = collections.defaultdict(list)
for b, v in blocks.items():
    for a, x, y in v:
        abbr[a].append((b, x, y))
names, ents = sorted(abbr), sorted(table)
have = {e: collections.Counter((x, y) for _, x, y in blocks.get(e, [])) for e in ents}
S = np.zeros((len(names), len(ents)))
for i, a in enumerate(names):
    want = collections.Counter((y, x) for _, x, y in abbr[a])
    n = sum(want.values()); own = {b for b, _, _ in abbr[a]}
    for j, e in enumerate(ents):
        if e in own or not have[e]:
            continue
        S[i, j] = sum((want & have[e]).values()) / n * min(n, 60) ** 0.5 - 0.3 * abs(sum(have[e].values()) - n) / max(n, 1)
        S[i, j] += 0.3 * (a[:3].lower() == re.sub(r"[^A-Za-z]", "", table[e]["name"])[:3].lower())
r, c = linear_sum_assignment(-S)
who = {names[i]: ents[j] for i, j in zip(r, c)}

pair, clash = {}, 0
for b, v in blocks.items():
    for a, x, y in v:
        e = who.get(a)
        if e is None: continue
        k = (b, e) if b < e else (e, b); s = (x, y) if b < e else (y, x)
        pair.setdefault(k, []).append(s)
two = sum(len(set(v)) == 1 and len(v) == 2 for v in pair.values())
ok = {k: v[0] for k, v in pair.items() if len(set(v)) == 1 and len(v) == 2}
print(len(names), "abbreviations;", len(pair), "pairings;", two, "agree from both sides;", round(sum(map(sum, ok.values()))), "games kept")

ids = sorted({e for k in ok for e in k}); ix = {e: n for n, e in enumerate(ids)}
I = np.array([ix[a] for a, _ in ok]); J = np.array([ix[b] for _, b in ok])
X = np.array([s[0] for s in ok.values()]); N = np.array([sum(s) for s in ok.values()])
C = np.log(10) / 400; t = np.zeros(len(ids))
for _ in range(100):
    p = 1 / (1 + np.exp(-C * (t[I] - t[J]))); g = np.zeros(len(ids)); H = np.eye(len(ids)) * 1e-6
    np.add.at(g, I, C * (X - N * p)); np.add.at(g, J, -C * (X - N * p)); w = C * C * N * p * (1 - p)
    np.add.at(H, (I, I), w); np.add.at(H, (J, J), w); np.add.at(H, (I, J), -w); np.add.at(H, (J, I), -w)
    d = np.linalg.solve(H, g); t += np.clip(d, -200, 200)
    if abs(d).max() < 1e-6: break
pub = np.array([table[e]["rating"] for e in ids], float); g = np.bincount(I, N, len(ids)) + np.bincount(J, N, len(ids))
se = 1 / np.sqrt(np.diag(H))          # own games only: the level of the whole list cancels in every use made of it
t += np.average(pub - t, weights=g)
print("raw-score refit minus published: sd", round(np.std(t - pub), 1), "max", round(abs(t - pub)[g > 100].max()))
for lo in range(1500, 3600, 150):
    m = (pub >= lo) & (pub < lo + 150)
    if m.any(): print(f"  published {lo}-{lo+149}: n {m.sum():3d}  refit - published {np.average((t-pub)[m], weights=g[m]):+6.1f}  sd {np.std((t-pub)[m]):.1f}")
json.dump({table[e]["name"]: dict(published=int(pub[n]), refit=round(t[n], 1), se=round(se[n], 1), games=int(g[n])) for n, e in enumerate(ids)}, open(sys.argv[2], "w"), indent=0)
