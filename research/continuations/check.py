"""Independent small-game enumeration, replay checks, and chess witnesses."""

import argparse
import csv
import itertools
import math
import random
import subprocess

import chess

from build import HERE, LOCAL, SIMPLE, NET, EXE
from study import read, batch, proposals, CASES, RESULTS, SELECTION


def prove(tree, i, cut, above, robust=False, rate=0.0):
    """Return one minimum set, or None for impossible, and random success probability."""
    end, kind, h, s = tree[i][:4]
    if kind < 2:
        a, b = (h >= cut) == above, (s >= cut) == above
        need = [] if a and (b or not robust) else [i] if b else None
        return need, (1 - rate) * a + rate * b
    choices, prob = [], []
    j = i + 1
    while j < end:
        needed, chance = prove(tree, j, cut, above, robust, rate)
        choices.append(needed)
        prob.append(chance)
        j = tree[j][0]
    if (kind == 3) == above:
        return min((x for x in choices if x is not None), default=None, key=len), \
            1 - math.prod(1 - x for x in prob)
    return (None if None in choices else sum(choices, [])), math.prod(prob)


def solve(tree, i, value):
    """Compute the value and *all* occurrences on tied best paths."""
    if tree[i][1] < 2:
        return value[i], {i}
    children = []
    j = i + 1
    while j < tree[i][0]:
        children.append(solve(tree, j, value))
        j = tree[j][0]
    op = max if tree[i][1] == 3 else min
    best = op(v for v, _ in children)
    return best, set.union(*(s for v, s in children if v == best))


def small_games():
    # A mix of MAX and MIN above four freely varied leaf occurrences.
    rng = random.Random(20261227)
    leaves = (2, 3, 5, 6)
    for _ in range(128):
        tree = [[end, rng.choice((2, 3)) if i not in leaves else 1,
                 rng.randint(-4, 4), rng.randint(-4, 4)]
                for i, end in enumerate((7, 4, 3, 4, 7, 6, 7))]
        sets = [set(s) for n in range(5) for s in itertools.combinations(leaves, n)]
        scores = [solve(tree, 0, {i: tree[i][2 + int(i in s)] for i in leaves})[0] for s in sets]
        for t in range(-4, 6):
            for above in (True, False):
                good = [(v >= t) == above for v in scores]
                for robust in (False, True):
                    valid = [s for s, g in zip(sets, good)
                             if g and (not robust or all(y for x, y in zip(sets, good) if s <= x))]
                    need, probability = prove(tree, 0, t, above, robust, .25)
                    assert (need is None) == (not valid)
                    if valid:
                        assert set(need) in valid and len(need) == len(valid[0])
                    assert probability == sum(.25**len(s) * .75**(4-len(s)) for s, g in zip(sets, good) if g)

        # Radius on a half-point grid. Independently enumerate each tested
        # leaf's possible value, with off-path siblings at either extreme.
        for i in leaves:
            h = {k: 2 * tree[k][2] for k in leaves}
            parent, rival = (1, 4) if i < 4 else (4, 1)
            other = parent + 1 if i == parent + 2 else parent + 2
            bounds = [(tree[0][1], solve(tree, rival, h)[0]), (tree[parent][1], h[other])]
            lo = max([h[i]] + [v for kind, v in bounds if kind == 3])
            hi = min([h[i]] + [v for kind, v in bounds if kind == 2])
            for radius in range(9):
                possible = False
                for v in range(h[i] - radius, h[i] + radius + 1):
                    for signs in itertools.product((-1, 1), repeat=3):
                        inputs = {k: h[k] + radius * sign for k, sign in zip(sorted(set(leaves)-{i}), signs)}
                        inputs[i] = v
                        if i in solve(tree, 0, inputs)[1]:
                            possible = True
                            break
                    if possible:
                        break
                assert possible == (2 * radius >= lo - hi)
    print("128 small games: exhaustive repair, robustness, random probability and radius OK")


def board_at(case):
    b = chess.Board(case["start"])
    for m in case["past"]:
        b.push_uci(m)
    return b


def records(cases, results):
    assert len(cases) == 600 and len(results) == 309
    for c in cases:
        b = board_at(c)
        assert b.is_valid()
        if len(proposals(c)) == 1:
            assert c["id"] not in results and len(set(c["grades"])) == 1
            continue
        r = results[c["id"]]
        for move, info in r["moves"].items():
            for pv in info["pv"]:
                replay = b.copy()
                for m in [move, *pv]:
                    replay.push_uci(m)
            for k in range(4):
                for i, j in ((0, 2), (1, 2), (2, 3)):
                    s = info["scores"]
                    assert all(x >= y for x, y in zip(s[4*i+k], s[4*j+k]))
                    assert all(x <= y for x, y in zip(s[4*k+i], s[4*k+j]))
    print("Archived histories, principal lines and move-set partial orders OK")


def verify_pilots(cases, results):
    for i, exe in enumerate([SIMPLE / "build/simple.exe", LOCAL.parent / "work/bin/herlab.exe"]):
        commands = ["lab sf 3500"] if i else []
        expected = []
        for row in cases:
            if len(proposals(row)) == 1:
                continue
            for move, obj in results[row["id"]]["moves"].items():
                if obj["pilot"][i]:
                    commands += ["ucinewgame", "position fen " + row["start"] + " moves "
                                 + " ".join([*row["past"], move]), "go nodes 16384"]
                    expected.append(obj["pilot"][i])
        commands.append("quit")
        output = subprocess.run([exe], input="\n".join(commands) + "\n", text=True,
                                stdout=subprocess.PIPE, check=True).stdout
        got = [line.split()[1] for line in output.splitlines() if line.startswith("bestmove ")]
        counts = [int(line.split()[2]) for line in output.splitlines() if line.startswith("info nodes ")]
        assert got == [x[0] for x in expected] and counts == [x[3] for x in expected]
        print(exe.name, len(got), "independent pilot submissions and counts exact")


def raw_parity():
    fens, scores = [], []
    with (HERE.parent / "evaluation/disagreements.csv").open() as f:
        for row in csv.DictReader(f):
            for j in ("1", "2"):
                board = chess.Board(row["fen"])
                board.push_uci(row["move" + j])
                fens.append(board.fen())
                scores.append([int(row["h" + j]), int(row["sf" + j])])
    out = subprocess.run([EXE, NET], input="\n".join(fens) + "\n", text=True,
                         stdout=subprocess.PIPE, check=True).stdout
    assert [list(map(int, ln.split())) for ln in out.splitlines()] == scores
    print(len(fens), "H and unscaled S scores exact vs the earlier CSV")


def legal_tree(t, i, b, ply=1):
    """Independent move sets, including every evasion, for two full examples."""
    end, kind = t[i][:2]
    if kind == 0:
        assert b.is_game_over() or b.halfmove_clock >= 100 or b.is_repetition(2)
        return
    assert kind == (2 if ply % 2 else 3)
    forced = ply < 3 or b.is_check()
    expected = {m.uci() for m in b.legal_moves
                if forced or (ply < 5 and (b.is_capture(m) or m.promotion))}
    if not forced:
        expected.add(None)
    j = i + 1
    while j < end:
        move = t[j][-1]
        expected.remove(move)
        if move is None:
            assert t[j][1] <= 1 and t[j][0] == j + 1
        else:
            b.push_uci(move)
            legal_tree(t, j, b, ply + 1)
            b.pop()
        j = t[j][0]
    assert not expected and j == end


def rank_check(tree, samples):
    """Slow definition: revisit every sibling. Check cuts without boundary ties."""
    ranked = []

    def walk(i, low, high):
        end, kind, h = tree[i][:3]
        if kind == 1:
            ranked.append((max(low, h) - min(high, h), i))
        if kind < 2:
            return
        children = []
        j = i + 1
        while j < end:
            children.append(j)
            j = tree[j][0]
        for j in children:
            others = [tree[k][2] for k in children if k != j]
            if kind == 3:
                walk(j, max([low, *others]), high)
            else:
                walk(j, low, min([high, *others]))

    walk(0, -30000, 30000)
    ranked.sort()
    for k, n in enumerate((1, 4, 16, 64)):
        if n < len(ranked) and ranked[n-1][0] == ranked[n][0]:
            continue
        bought = {i for _, i in ranked[:n]}
        values = {j: row[3] if j in bought else row[2] for j, row in enumerate(tree) if row[1] < 2}
        score = solve(tree, 0, values)[0]
        assert all(draw[2][k] == score for draw in samples)
    return ranked


def witness(case, saved):
    replay, = batch([case], "--dump")
    trees = {m: obj.pop("tree") for m, obj in replay["moves"].items()}
    assert replay == saved
    a, b = case["proposals"][:2]
    c = saved["cert"][0]
    print(case["id"], board_at(case).fen(), "cut", c["cut"])
    assert c["slots"] == sum(row[1] == 1 for move in (a, b) for row in trees[move])
    samples = next(x["moves"] for x in read(SELECTION) if x["id"] == case["id"])
    ranks = {}
    for move in (a, b):
        board = board_at(case)
        board.push_uci(move)
        legal_tree(trees[move], 0, board)
        ranks[move] = rank_check(trees[move], samples[move])
    for mode in ("repair", "robust"):
        total, prob = 0, 1.
        for move, other in ((a, b), (b, a)):
            t = trees[move]
            above = t[0][3] > trees[other][0][3]
            chosen, chance = prove(t, 0, c["cut"], above, mode == "robust", c[mode]/c["slots"])
            prob *= chance
            total += len(chosen)
            for j in (2, 3):
                assert solve(t, 0, {k: x[j] for k, x in enumerate(t) if x[1] < 2})[0] == t[0][j]
            worst = min if above else max
            substitutions = {k: x[3] if k in chosen else worst(x[2:4]) if mode == "robust" else x[2]
                             for k, x in enumerate(t) if x[1] < 2}
            assert (solve(t, 0, substitutions)[0] >= c["cut"]) == above
            for pos in chosen:
                line = [x[-1] for k, x in enumerate(t) if k <= pos < x[0] and x[-1]]
                print(mode, board_at(case).variation_san([chess.Move.from_uci(m) for m in line]), t[pos][2:4])
        assert total == c[mode] and math.isclose(prob, c["random"][int(mode == "robust")], abs_tol=1e-12)
    if case["id"] == 461:
        quiet_escape(case, trees, ranks)


def quiet_escape(case, trees, ranks):
    """Counterfactual at a single boundary. All scores point towards Black."""
    def child(tree, i, move):
        j = i + 1
        while j < tree[i][0] and tree[j][-1] != move:
            j = tree[j][0]
        assert j < tree[i][0]
        return j

    t = trees["g4f2"]
    defense = child(t, 0, "g1f2")
    queen = child(t, defense, "f5h3")
    stop = child(t, queen, None)
    assert t[stop][2:4] == [-99, 32]
    assert ranks["g4f2"][1] == (3, stop) and ranks["g4f2"][2][0] > 3
    assert t[child(t, defense, "g7g5")][3] == -23
    assert trees["g4f6"][0][3] == 27
    # Start two plies later. Examine every Black response to 37.Kg1
    # and the same two-ply tactical extension from each response.
    new = dict(case, past=case["past"] + ["g4f2", "g1f2"], proposals=["f5h3", "g7g5"])
    out = batch([new], "--dump")[0]["moves"]
    more = out["f5h3"]["tree"]
    king = child(more, 0, "f2g1")
    rook = child(more, king, "f7f4")
    assert more[child(more, rook, None)][3] == 219
    assert more[king][3] == more[rook][3] == -236
    assert out["g7g5"]["scores"][15][3] == 23
    # Reopen just Qh3. Its new value = min(old value, new white option).
    for judge, replacement, expected in ((2, 32, 32), (3, -236, -14)):
        values = {k: x[judge] for k, x in enumerate(t) if x[1] < 2}
        values[stop] = replacement
        assert solve(t, 0, values)[0] == expected
    print("461: Nxf2 H with Qh3 corrected +32; S with Kg1 line reopened -14")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observe", action="store_true")
    parser.add_argument("--pilots", action="store_true")
    args = parser.parse_args()
    cases = read(CASES)
    results = {r["id"]: r for r in read(RESULTS)}
    small_games()
    records(cases, results)
    if args.observe:
        raw_parity()
        for case in cases:
            if case["id"] in (443, 461):
                witness(case, results[case["id"]])
    if args.pilots:
        verify_pilots(cases, results)
