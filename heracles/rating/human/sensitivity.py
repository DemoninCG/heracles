"""What the games left out of fit.py would do to it, and the four G/60 games it holds although faster than the rule. python sensitivity.py"""
import sys; sys.argv = sys.argv[:1]
import numpy as np, fit
A = " Athlon 1.2 GHz"; base = fit.games
D1 = 1.31; P4 = 1.05                                                    # dual Pentium III 1 GHz and Pentium 4 2 GHz against that Athlon (games_1997_2009_notes.md)
def ev(name, year, rows): return [((name, p, str(year)), year, row, np.log2(s), R, y, "med") for p, row, s, R, ys in rows for y in ys]
GS = ev("Gulko", 2002, [("Junior 7", "Junior 7" + A, D1, 2601, [.5, .5]), ("Fritz 7", "Deep Fritz 7" + A, D1, 2601, [1, .5]), ("Hiarcs 8", "Hiarcs 8" + A, P4, 2601, [.5, 1]),
     ("Shredder 6", "Shredder 6" + A, D1, 2601, [1, 0])]) + ev("Smirin", 2002, [("Junior 7", "Junior 7" + A, D1, 2702, [.5, .5]), ("Tiger", "Gambit Tiger 2" + A, P4, 2702, [.5, 0]),
     ("Hiarcs 8", "Hiarcs 8" + A, P4, 2702, [.5, .5]), ("Shredder 6", "Shredder 6" + A, D1, 2702, [.5, 0])])
NM = ev("Huebner", 2001, [("Deep Fritz", "Deep Fritz" + A, D1, 2612, [.5] * 6)]) + ev("Ehlvest", 2005, [("Zappa", "Zap!Chess" + A, 2., 2614, [1, 1, 1, 0])])   # hardware assumed
ref = None
for lab, add, drop in (("as published", [], False), ("+ Huebner, Ehlvest", NM, False), ("+ Gulko, Smirin (60+10)", GS, False), ("without the four G/60 games", [], True), ("all three changes", NM + GS, True)):
    fit.games = lambda: ([g for g in base()[0] if not (drop and g[0][0] == "Israeli Olympic Team")] + add, None)
    x, V = fit.show(lab, fit.build(ded=False)); at = [x[0] + x[1] * (s - 2500) for s in (2455, 2814)]; ref = ref or at
    print("     change at 3.3 and 3.6:", [round(a - r, 1) for a, r in zip(at, ref)])
