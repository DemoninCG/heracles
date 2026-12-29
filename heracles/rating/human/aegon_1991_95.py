"""games_1991_95.csv: AEGON 1991-95, human v computer, for fit.py.

Pairings: csvn.nl crosstables (972 games; reciprocal results, points and Buchholz all agree). Humans: January FIDE lists.
Clock: 40 moves in 2 hours in 1991-94 (CCR 1991a/b, 1992a, 1993, 1994_01), 90 min + 15 s a move in 1995 (Selective Search 58 p.2).
MAP is the hand-checked match of each entry to an SSDF row: (row, event speed / row speed, confidence, basis). Left out: experimental
entries, and versions without a row (Genius 1 and 2, Rebel before 6, Junior before 3.3, Hiarcs before 3, Quest, Socrates, R40...).
Speeds on the SSDF list itself: 486/33 -> 486/50-66 = x1.75, -> Pentium 60-66 = x3, 486/50-66 -> Pentium 90 = x2.4.
"""
import csv, json
from pathlib import Path
HERE = Path(__file__).resolve().parent
V30, L30 = "Mephisto Vancouver 68030 36 MHz", "Mephisto Lyon 68030 36 MHz"
R30, KING, P90 = "TASC R30 v. 2.5 ARM6 30 MHz", "ChessMachine The King 2 ARM 30-32 MHz", " Pentium 90 MHz"
BF, RISC = "Saitek Kasparov Brute Force H8 10 MHz", "Mephisto RISC 1 MB ARM2 14 MHz"
R25, GEN = "Saitek RISC 2500 128 KB ARM2 14 MHz", "Mephisto Genius 68030 33 MHz"
MC1 = "MChess 1.1-1.71 486/33 MHz"
MAP = {
    1991: {"Comp MChess": (MC1, .76, "med", "486/25 (CCR 1991a)"),
           "Comp Mephisto 60 MHz": (L30, 1.67, "med", "Lyon 68030 at 60 MHz, 'perhaps with some improvements' (CCR 1991a)"),
           "Comp Mephisto 68030": (L30, 1, "low", "'Lyon?' 68030 (CCR 1991a)"),
           "Comp Mephisto Lyon": ("Mephisto Lyon 68020 12 MHz", 1, "med", "SS_35"),
           "Comp Fidelity Avant G9": ("Fidelity Elite Version 9 68030 32 MHz", 1, "med", "Elite 9 (CCR 1991a)"),
           "Comp Novag Super Exp. B": ("Novag Super Expert B 6502 6 MHz sel 4", 1, "med", "label"),
           "Comp Novag Super Exp. C": ("Novag Super Expert C 6502 6 MHz Sel 5", 1, "med", "label")},
    1992: {"Comp Mephisto 68030": (V30, 1.67, "high", "'VANCOUVER 68030/60, commercial x 1.7' (SS_41 p.6)"),
           "Comp Gideon WK": ("ChessMachine Gideon 3.1 ARM2 32 MHz", 1, "med", "'GIDEON/32' (SS_41 p.6)"),
           "Comp The King": (KING, 1, "med", "'KING/32' (SS_41 p.6)"),
           "Comp Mephisto Berlin": ("Mephisto Berlin 68000 12 MHz", 1, "high", "SS_41 p.6"),
           "Comp Mephisto Vancouver": ("Mephisto Vancouver 68020 12 MHz", 1, "high", "SS_41 p.6"),
           "Comp Mephisto Risc": (RISC, 1, "high", "SS_41 p.6"),
           "Comp Novag Diablo": ("Novag Diablo 68000 16 MHz", 1, "high", "SS_41 p.6"),
           "Comp MChess 1.71X": (MC1, 1.2, "low", "486, clock not given (SS_41 p.6)"),
           "Comp MChess v32": (MC1, 1.2, "low", "486, clock not given (SS_41 p.6)")},
    1993: {"Comp Mephisto 68030": (V30, 1.67, "high", "'VANCOUVER 030/60' (SS_47 p.17)"),
           "Comp Mephisto Risc": (RISC, 1, "high", "SS_47 p.17"), "Comp Saitek Brute Force": (BF, 1, "high", "SS_47 p.17"),
           "Comp Saitek Risc": (R25, 1, "high", "SS_47 p.17"), "Comp Saitek Sparc": ("Kasparov SPARC 20 MHz", 1, "med", "commercial clock assumed"),
           "Comp Tasc R30": (R30, 1, "low", "1993 version; row is v2.5"), "Comp The King II": (KING, 1, "low", "'KING2 AEGON/30', an event version"),
           "Comp Fritz": ("Fritz 2 486/33 MHz", 1.75, "low", "486, clock not given"),
           "Comp MChess": ("MChess Pro 3.12 486/50-66 MHz", 1, "low", "'M Chess PRO 486-PC'; version and clock inferred")},
    1994: {"Mephisto Genius": (GEN, 1, "med", "CCR 1994_01"), "Saitek Brute Force": (BF, 1, "med", "CCR 1994_01"),
           "Saitek Risc 2500": (R25, 1, "med", "CCR 1994_01"), "Tasc R30": (R30, 1, "low", "row is v2.5"),
           "Fritz 2": ("Fritz 2 486/33 MHz", 3, "low", "Pentium presumed (CCR 1994_01)"),
           "M-Chess Pro": ("MChess Pro 3.5 486/50-66 MHz", 1.7, "low", "version and Pentium presumed"),
           "Gideon 2.0": ("Mephisto Gideon Pro 486/50-66 MHz", 1.7, "low", "'upgrade of Gideon Pro'; Pentium presumed")},
    1995: {"Comp: Mephisto Genius 68030": (GEN, 1, "high", "SS_58"), "Comp: Mephisto Berlin 68020": ("Mephisto Berlin Pro 68020 24 MHz", 1, "high", "vanson1995.pdf"),
           "Comp: Mephisto Montreux": ("Mephisto Montreux 512 KB ARM6 14 MHz", 1, "high", "SS_58"), "Comp: Tasc R30": (R30, 1, "high", "SS_58, 'R30 1995'"),
           "Comp: Saitek Brute Force": (BF, 1, "high", "SS_58"), "Comp: Novag Sapphire": ("Novag Sapphire H8/325 10 MHz", 1, "high", "SS_58"),
           "Comp: Saitek President": ("Kasparov President/GK-2100 H8 10 MHz", 1, "med", "same program as GK-2100"),
           "Comp: Saitek GK 2100": ("Kasparov President/GK-2100 H8 10 MHz", 1, "high", "label"),
           **{f"Comp: {n}": (r + P90, 1, "med" if n != "W-Chess" else "low", "SS_58 names the version; Pentium 90 assumed") for n, r in
              {"HIARCS": "Hiarcs 3", "M-Chess Pro": "MChess Pro 4", "Fritz 3": "Fritz 3", "Rebel": "Rebel 6", "W-Chess": "WChess 1.06"}.items()}}}

if __name__ == "__main__":
    refit = json.loads((HERE / "ssdf_refit.json").read_text())
    fide = {(r["year"], r["opponent"]): r["rating"] for r in csv.DictReader(open(HERE / "aegon_1991_95_players.csv"))}
    pairs = list(csv.DictReader(open(HERE / "aegon_1991_95_pairings.csv")))
    names = {(int(r["year"]), r["program"]) for r in pairs}
    for y, m in MAP.items():
        for n, v in m.items():
            assert (y, n) in names and v[0] in refit, (y, n, v[0])
    cols = "year event program hardware opponent opp_rating opp_rating_type n points clock ssdf_row ssdf_rating speed_ratio confidence source".split()
    out = []
    for r in pairs:
        m, h = MAP[int(r["year"])].get(r["program"]), fide[r["year"], r["opponent"]]
        if m and h:
            out.append(dict(zip(cols, (r["year"], "AEGON", r["program"].replace("Comp: ", "").replace("Comp ", ""), m[3], r["opponent"], h, "FIDE", 1, r["points"],
                "90 min + 15 s/move" if r["year"] == "1995" else "40/2h", m[0], refit[m[0]]["published"], m[1], m[2], "csvn.nl Aegon " + r["year"]))))
    with open(HERE / "games_1991_95.csv", "w", newline="") as f:
        w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(out)
    for y in sorted(MAP):
        g = [o for o in out if o["year"] == str(y)]
        print(y, len(g), "games,", sum(o["confidence"] != "low" for o in g), "not low; score %.1f, mean opponent %.0f" % (sum(float(o["points"]) for o in g), sum(int(o["opp_rating"]) for o in g) / len(g)))
