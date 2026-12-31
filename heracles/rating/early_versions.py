"""Heracles 1.0 to 3.2 on the vintage anchors at the FIDE scale of 1986 (route 2 only): exact joint fit of their 24 to 48 games, then the drifts of combine.py to 1998 and today.
3.2's game files are lost, so its games are rebuilt from the results per opponent in heracles/README.md, with alternating colours.  python early_versions.py"""
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, "/home/corban/chessmaster/eval/scripts/anchor_rr_chess"); sys.dont_write_bytecode = True
import joint_check as J, rr_run
M = Path(__file__).resolve().parents[1] / "match"; ME = "heracles-mac-40in2"
T = dict(montreux=(10, 0, 10), port32t=(4, 0, 2), risc2500=(6, 2, 1), diablo68=(4, 0, 1), fdes2265=(5, 0, 0), dallas32=(1, 0, 0), amsterd=(1, 0, 0), sfortea=(1, 0, 0))
c = json.load(open(Path(__file__).resolve().parent / "combine.json"))["drift_1986_98"]; to98 = lambda x: x + c["d0"] + c["d1"] * (x - c["centre"]) / 100
drift = lambda x: 131 - .3035 * (x - 2438)              # Stockfish 19, as in combine.py
with tempfile.TemporaryDirectory() as t:
    (Path(t) / "games").mkdir(); n = 0
    for a, (w, d, l) in T.items():
        for s in [1] * w + [.5] * d + [0] * l:
            hw = n % 2 == 0; r = {1: "1-0", .5: "1/2-1/2", 0: "0-1"}[s if hw else 1 - s]
            (Path(t) / "games" / f"{n:02d}.json").write_text(json.dumps(dict(gid=f"v32_{n}", white=ME if hw else a, black=a if hw else ME, result=r, end="rebuilt"))); n += 1
    for v, d in (("1.0", M / "rr_runs"), ("2.0", M / "rr_runs_v2"), ("3.0", M / "rr_runs_v3"), ("3.1", M / "rr_runs_v31"), ("3.2", t), ("3.3", M / "rr_runs_v33")):
        m, s, k, _, g = J.joint(ME, rr_run.FIT_PRIORS, str(d)); print(f"{v}: {g} games, FIDE 1986 {m:.0f} +- {(s * s + 30 ** 2 + 11 ** 2) ** .5:.0f}, today {to98(m) - drift(to98(m)):.0f}")
