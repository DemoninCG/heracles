"""Exploratory oracle, controls and scale crossover, referee starts 0:64.
Both colors, 16,384 counts vs H. Reused starts. Host only.
python -B research/independent/passgame.py --play   # default: recount
python -B research/independent/passgame.py --controls  # ordinary parent and cheap learned move table
python -B research/independent/passgame.py --scale     # approximate exchange of H and teacher scales
"""
import gzip
import json
from pathlib import Path
import subprocess
import sys

from ledger import rows, interval, elo, check

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
R = HERE.parent
sys.path.insert(0, str(R / "referee"))
import familyplay as fp
import match

BUILD = HERE / "build"
ARMS = ("pass", "flat")
EXTRA = ("ordinary", "lookup")
SCALE = ("pass-H", "frozen-S")
CAP = 16384
N = 64


def lookup():
    """One signed byte per normalized (piece, origin, destination).
    Shrink sparse cells by 256 zero examples. Only pilot.load's training split.
    """
    import numpy as np
    from pilot import NODE
    n = 6*64*64
    counts = np.zeros(n)
    total = np.zeros(n)
    for p in sorted(fp.BUILD.glob("nodes*.bin")):
        x = np.memmap(p, NODE, mode="r")
        for i in range(0, len(x), 16384):
            r = x[i:i+16384]
            r = r[r["held"] == 0]
            k = np.where(r["stm"], r["bk"], r["wk"])
            flip = (56*r["stm"]) ^ (7*((k & 7) >= 4))
            ok = r["kind"] == 1
            y = r["value"].clip(-3000, 3000)
            level = (y*ok).sum(1) / ok.sum(1)
            family, j = np.nonzero(ok)
            key = (r["pt"][family, j].astype(int)*4096 + (r["fr"][family, j]^flip[family])*64
                   + (r["to"][family, j]^flip[family]))
            counts += np.bincount(key, minlength=n)
            total += np.bincount(key, (y[family,j]-level[family]).clip(-200, 200), minlength=n)
    assert counts.sum() > 1000000
    weights = np.rint(total / (counts + 256)).clip(-127, 127).astype("i1")
    weights.tofile(HERE / "moves.bin")


def build(arms):
    BUILD.mkdir(exist_ok=True)
    # Copy the referee's generated host program; keep its exchange, check,
    # sorting, pruning and inheritance rules. No query on any child. No SF
    # memo: avoid dependence on the halfmove counter of an earlier visit.
    c = (fp.OUT / "family.c").read_text(encoding="utf8")
    c = fp.patch(c, [
        ("    table_scores(b, list, delta);",
         "    if (g_noise == 1) memset(delta, 0, sizeof delta);\n"
         "    else table_scores(b, list, delta);"),
        ("        if (plain[i] && g_family == 2 && asked < 6) { level += -judge(b)-delta[i]; ++asked; }", ""),
        ("    if (g_family == 2) level = level/asked + g_noise*gauss(b);",
         """    if (g_family == 2) {
        Undo pass;
        char fen[192];
        make_null_move(b, &pass);
        board_to_fen(b, fen, sizeof fen);
        snprintf(fen+strlen(fen)-3, 32, "%u 1", (unsigned)b->halfmove);
        level = -(teacher_raw(fen)*2/7) - 8 - sum/count;
        ++g_evals;
        unmake_null_move(b, &pass);
    }"""),
        ('%u,%u,%u]\\n", text, r.score, r.depth, (unsigned)r.nodes, g_pol_calls, g_net_all);',
         '%u,%u,%u,%u]\\n", text, r.score, r.depth, (unsigned)r.nodes, g_pol_calls, g_net_all, g_evals);'),
    ])
    if arms == SCALE:
        # Use fixed rounded values from the first calibration shard (probe.py).
        c = fp.patch(c, [
            ("        level = -(teacher_raw(fen)*2/7) - 8 - sum/count;",
             "        level = -0.776*(teacher_raw(fen)*2/7) + 14.5 - sum/count;"),
            ("level = judge_level(b, list, legal) - sum/count;",
             "level = 1.25*judge_level(b, list, legal) - 30 - sum/count;"),
        ])
    if arms == EXTRA:
        c = fp.patch(c, [
            ("static double g_noise;", "static double g_noise;\nstatic int8_t moves[6][64][64];"),
            ("    if (g_noise == 1) memset(delta, 0, sizeof delta);",
             """    if (g_noise == 3) {
        int flip = (b->side ? 56 : 0) ^ ((b->nplist[b->side][0] & 4) ? 7 : 0);
        for (int i = 0; i < n; i++) {
            HMove m = list->move[i];
            int pt = (b->sq[MV_FROM88(m)] & 7)-1;
            delta[i] = moves[pt][MV_FROM64(m)^flip][MV_TO64(m)^flip];
        }
    }"""),
            ("        make_null_move(b, &pass);", "        if (g_noise != 2) make_null_move(b, &pass);"),
            ("        level = -(teacher_raw(fen)*2/7) - 8 - sum/count;",
             """        int v = teacher_raw(fen)*2/7;
        level = (g_noise == 2 ? v - 95 : -v - 8) - sum/count;"""),
            ("        unmake_null_move(b, &pass);", "        if (g_noise != 2) unmake_null_move(b, &pass);"),
            ("    char mbuf[128];", """    FILE *infile = fopen("research/independent/moves.bin", "rb");
    if (!infile || fread(moves, sizeof moves, 1, infile) != 1) return 5;
    fclose(infile);
    char mbuf[128];"""),
        ])
    (BUILD / "pass.c").write_text(c)
    built = R / "bigdata/build"
    obj = BUILD / "pass.o"
    subprocess.run(["gcc", "-std=gnu11", "-O3", "-march=native", "-fwrapv", "-ffast-math",
                    "-I", fp.OUT, "-I", fp.BUILD, "-I", built, "-I", fp.SIMPLE, "-I", fp.ENGINE,
                    "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31", "-c", BUILD / "pass.c", "-o", obj], check=True)
    fp.EXE = BUILD / "pass.exe"
    subprocess.run(["g++", "-static", "-Wl,--stack,33554432", obj, fp.BUILD / "node_flags.o",
                    *(built / f"{n}.o" for n in ("p68_eval", "pb_board", "pb_movegen", "pb_nnue")),
                    *sorted((R / "continuations/build").glob("sf_*.o")), "-o", fp.EXE, "-lpthread"], check=True)


def play(starts, arms):
    if any((HERE / f"{n}.jsonl.gz").exists() for n in arms):
        raise RuntimeError("Keep the archives; use a separate copy to rerun.")
    if arms == EXTRA:
        lookup()
    build(arms)
    match.engine = fp.engine
    fp.JUDGE = fp.BUILD / "judge-frozen32f.bin"
    policies = {ARMS: ("FAM:T0", "FAM:T1"), EXTRA: ("FAM:T2", "FAM:T3"), SCALE: ("FAM:T0", "FAM:J")}
    for name, policy in zip(arms, policies[arms]):
        games = match.run(policy, CAP, CAP, starts[:N], 3)
        with gzip.open(HERE / f"{name}.jsonl.gz", "xt") as f:
            header = dict(arm=name, cap=CAP, other=CAP, book="referee/starts", n=N)
            for v in (header, *games):
                f.write(json.dumps(v, separators=(",", ":")) + "\n")


def verify(games, group):
    # Audit legality and final adjudication for every game. Independently
    # replay the 3.6 opponent's first two pairs, retaining its private state.
    cmd, expected = [], []
    for r in games:
        fen = group[r["id"]]["fen"]
        for c, g in enumerate(r["games"]):
            check(fen, c, g)
            if r["id"] >= 2:
                continue
            cmd.append("ucinewgame")
            history = []
            for j, t in enumerate(g[2]):
                if j % 2 != c:
                    cmd += ["position fen " + fen + (" moves " + " ".join(history) if history else ""),
                            f"go nodes {CAP}"]
                    expected.append(" ".join(map(str, t[:4])))
                history.append(t[0])
    result = subprocess.run([R / "simple/build/simple.exe", "--trace"], text=True,
                            input="\n".join(cmd+["quit", ""]), capture_output=True, check=True)
    actual = [" ".join(s.split()[-4:]) for s in result.stderr.splitlines()]
    assert expected == actual
    print("verified endings", 2*len(games), "Simple moves", len(actual))


def report(starts):
    group = {s["id"]: s for s in starts[:N]}
    print(len(group), "pairs in", len({s["cluster"] for s in group.values()}), "clusters")
    scores = {}
    local = ARMS + tuple(n for n in EXTRA+SCALE if (HERE / f"{n}.jsonl.gz").exists())
    for name in (*local, "fam-T0", "fam-own", "fam-J-frozen"):
        path = HERE if name in local else R / "referee/matches"
        data = rows(path / f"{name}.jsonl.gz")
        header = next(data)
        assert header["cap"] == header["other"] == CAP
        games = [r for r in data if r["id"] in group]
        x = scores[name] = match.points(games)
        assert x.keys() == group.keys() and len(games) == N
        wdl = [g[0] for r in games for g in r["games"]]
        more = ""
        if name in local:
            if "--verify" in sys.argv:
                verify(games, group)
            turns = [t for r in games for c, g in enumerate(r["games"]) for t in g[2][c::2]]
            assert all(t[6] <= t[4] for t in turns)
            more = f"calls/turn {sum(t[6] for t in turns)/len(turns):.1f}"
        print(name, [wdl.count(i) for i in (2, 1, 0)], "Elo",
              *(round(elo(p), 1) for p in interval(x, group)), more)
    for name in list(scores)[1:]:
        x = {i: scores["pass"][i]-scores[name][i] for i in group}
        print("pass minus", name, "pp", *(round(100*p, 2) for p in interval(x, group)))
    if "frozen-S" in scores:
        for a, b in (("frozen-S", "fam-J-frozen"), ("pass-H", "fam-J-frozen")):
            x = {i: scores[a][i]-scores[b][i] for i in group}
            print(a, "minus", b, "pp", *(round(100*p, 2) for p in interval(x, group)))


if __name__ == "__main__":
    starts = list(rows(R / "referee/starts.jsonl.gz"))
    for flag, arms in (("--play", ARMS), ("--controls", EXTRA), ("--scale", SCALE)):
        if flag in sys.argv:
            play(starts, arms)
    report(starts)
