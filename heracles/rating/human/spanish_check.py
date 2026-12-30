"""Check of the vintage anchors (uscf/anchors.json) on 12 games of dedicated machines against rated Spanish players, not used in any fit.
Selective Search 105 p.14 (Christmas 2002, four of eight players rated) and 132 p.4 (July 2007). The clock and the kind of rating (FIDE or Spanish) are not given.
Two more 2007 games are left out because the machine is not on the SSDF list: Sphinx Dominator lost to a 2157, Mephisto Phantom beat a 1953.
A machine that is no anchor takes its rating from the anchors by their SSDF ratings. python spanish_check.py"""
import json
from pathlib import Path
import numpy as np
from scipy.optimize import brentq
H = Path(__file__).resolve().parent; A = json.load(open(H.parent / "uscf/anchors.json"))
SSDF = dict(fexcelp=1745, cforteb=1726, cexpert=1698, sfortea=1749, amsterd=1834, dallas32=1931, fdes2265=1900, alm32=1977, diablo68=1911, risc2500=2097, montreux=2102, port32t=2145)
k = [a for a in SSDF if a in A]; b, a = np.polyfit([SSDF[x] for x in k], [A[x]["fide_era"] for x in k], 1)
G = [("Magellan", 2089, 2149, 1), ("Vancouver 020", 2066, 2117, 1), ("Elite V9", 2027, 2049, 1), ("Amsterdam", 1834, 1913, 1),                 # SSDF, opponent, machine's score
     ("Tasc R30", 2277, 2514, 0), ("SPARC", 2130, 2387, 0), ("Lyon 020", 2055, 2370, .5), ("Montreux", 2102, 2364, 0), ("Sapphire II", 2013, 2250, .5),
     ("Mach IV", 1981, 2176, .5), ("Rebell", 1734, 1850, 1), ("Super VIP", 1599, 1800, .5)]
M = np.array([a + b * g[1] for g in G]); R = np.array([g[2] for g in G]); y = np.array([g[3] for g in G]); p = lambda d: 1 / (1 + 10 ** ((R - M - d) / 400))
print(f"anchors: FIDE in the machines' own years = {a + b * 2000:.0f} + {b:.2f} (SSDF - 2000), {len(k)} machines")
d = brentq(lambda d: p(d).sum() - y.sum(), -600, 600); s = 400 / np.log(10) / (p(d) * (1 - p(d))).sum() ** .5
print(f"{len(G)} games: scored {y.sum()}, expected {p(0).sum():.1f}; machines {d:+.0f} +- {s:.0f} against the anchors")
