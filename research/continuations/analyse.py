"""Recount the archived evidence without loading an engine or a network."""

import argparse
from collections import Counter, defaultdict
from math import sqrt
from statistics import mean, median

import numpy as np

from study import CASES, COVERAGE, HERE, RESULTS, SELECTION, proposals, read


def interval(cases, values):
    """Mean per turn, allowing arbitrary dependence within each opening."""
    x = np.asarray(values, dtype=float)
    assert len(x) == len(cases)
    avg = x.mean()
    by_start = defaultdict(float)
    for c, v in zip(cases, x):
        by_start[c["start"]] += v - avg
    n = len(by_start)
    se = sqrt(n / (n - 1) * sum(v * v for v in by_start.values())) / len(x)
    return f"{avg:+.4f} [{avg - 1.96*se:+.4f},{avg + 1.96*se:+.4f}]"


def games(cases, results, rival):
    """For each turn, probability of picking the rival over ordinary 160k."""
    vals = np.zeros((len(cases), 4, 4, 2, 2), dtype=int)
    certs = {}
    for i, c in enumerate(cases):
        a, b = c["proposals"][0], c["proposals"][rival]
        if a == b:
            continue
        r = results[c["id"]]
        moves = r["moves"]
        assert list(moves) == proposals(c)
        x = np.array(moves[b]["scores"]) - np.array(moves[a]["scores"])
        vals[i] = x.reshape(4, 4, 2, 2)
        record = r["cert"][proposals(c).index(b) - 1]
        assert bool(record) == (x[15, 2] * x[15, 3] < 0)
        if record:
            assert 0 < record["repair"] <= record["robust"] <= record["slots"]
            assert record["slots"] == moves[a]["slots"] + moves[b]["slots"]
            certs[i] = record
    return (1 + np.sign(vals)) / 2, certs


def effects(p):
    hh, hs = p[:, 0, 0, 1].T
    sh, ss = p[:, 1, 1, 1].T
    fh, fs = p[:, 3, 3, 1].T
    uh, us = p[:, 2, 2, 1].T
    return {
        "proposals": np.ones(len(p)), "HH": hh, "HS": hs, "SH": sh, "SS": ss,
        "FH": fh, "FS": fs, "SS-HH": ss - hh,
        "judge": (hs - hh + ss - sh) / 2,
        "lists": (sh - hh + ss - hs) / 2,
        "judge-lists": hs - sh, "interaction": ss - sh - hs + hh,
        "union": us - uh, "complete": fs - fh,
        "complete(q0)": p[:, 3, 3, 0, 1] - p[:, 3, 3, 0, 0],
        "replies only": (p[:, 1, 3, 1] - p[:, 0, 3, 1]).mean(axis=1),
        "answers only": (p[:, 3, 1, 1] - p[:, 3, 0, 1]).mean(axis=1),
    }


def show(cases, methods, difference, names=None):
    for key in names or methods:
        values = methods[key] * difference
        print(f"  {key:14} {interval(cases, values)} (+{sum(values > 0)} / -{sum(values < 0)})")


def count_choices(results):
    items = [it for r in results.values() for it in r["moves"].values()]
    print("disputed turns, distinct proposals, static occurrences:",
          len(results), len(items), sum(it["slots"] for it in items))
    print("pilot coverage [replies, fillers, answers, fillers] H/S:",
          np.array([c["coverage"] for c in items]).sum(axis=0).tolist())
    v = np.array([it["scores"] for it in items]).reshape(len(items), 4, 4, 2, 2)
    for sub, sup in ((0, 2), (1, 2), (2, 3)):
        assert np.all(v[:, sub] >= v[:, sup])
        assert np.all(v[:, :, sub] <= v[:, :, sup])
    for e in (0, 1):
        print("judge", "HS"[e], "missed defense / missed answer / both restricted match full score")
        a = v[:, :, :, 1, e]
        f = a[:, 3, 3]
        for k in (0, 1, 2):
            print(" ", "HSU"[k], sum(a[:, k, 3] > f), sum(a[:, 3, k] < f), sum(a[:, k, k] == f))


def certificates(cases, certs, gains):
    print("strict reversals:", len(certs), "helped/tied/hurt:",
          Counter(int(np.sign(gains[i])) for i in certs))
    for key in ("slots", "repair", "robust"):
        values = [c[key] for c in certs.values()]
        print(" ", key, "min/median/max", min(values), median(values), max(values),
              "singletons", values.count(1))
    print("  mean probability at matched expected calls:",
          [mean(c["random"][j] for c in certs.values()) for j in (0, 1)])
    for i in (max(certs, key=lambda i: gains[i]), min(certs, key=lambda i: gains[i])):
        print(" ", cases[i]["id"], gains[i], certs[i])


def coverage(results):
    extra = {r["id"]: r["moves"] for r in read(COVERAGE)}
    keys = [(i, m) for i, r in results.items() for m in r["moves"]]
    info = np.array([extra[i][m] for i, m in keys])
    scores = np.array([results[i]["moves"][m]["scores"] for i, m in keys]).reshape(-1, 4, 4, 4)
    for k in range(3):
        print("answers", "HSU"[k], "total defenses / all filler / partial filler",
              info[:, k, :3].sum(axis=0).tolist())
        for e in (0, 1):
            v = scores[:, :, :, 2 + e]
            full = v[:, 3, 3]
            restricted = v[:, 3, k]
            no_empty, no_fillers = info[:, k, 3 + e], info[:, k, 5 + e]
            assert np.all((restricted <= no_empty) & (no_empty <= no_fillers) & (no_fillers <= full))
            severe = full - restricted >= 50
            masked = abs(v[:, k, k] - full) <= 10
            print("  judge", "HS"[e], "loss >=50 / also masked / survive restoring empty / all incomplete:",
                  sum(severe), sum(severe & masked), sum(full - no_empty >= 50), sum(full - no_fillers >= 50))


def votes(margin, minimum=20):
    return np.where(abs(margin) >= minimum, np.sign(margin), 0)


def panel_data(cases):
    panel = {}
    for name in "PRVS":
        data = read(HERE / f"panel-{name}.jsonl.gz")
        assert [r["id"] for r in data] == [r["id"] for r in cases if len(proposals(r)) > 1]
        panel[name] = {r["id"]: r for r in data}
        for depth in data[0]["children"][next(iter(data[0]["children"]))]:
            if depth == "phase":
                continue
            rows = [row[depth] for r in data for row in r["children"].values()]
            print(name + depth, "actual depth:", dict(Counter(r[1] for r in rows)),
                  "mean nodes:", round(mean(r[2] for r in rows)))
    return panel


def teacher_scores(cases, panel):
    """White-oriented score per distinct child. No referee scores enter calibration."""
    keys = [(c["id"], m) for c in cases if len(proposals(c)) > 1 for m in proposals(c)]
    starts = sorted({c["start"] for c in cases})
    fold = {s: i % 5 for i, s in enumerate(starts)}
    split = {c["id"]: fold[c["start"]] for c in cases}
    ids = np.array([split[i] for i, _ in keys])
    x = {}
    for engine, rows in panel.items():
        children = [rows[i]["children"][m] for i, m in keys]
        for depth in children[0]:
            if depth != "phase":
                x[engine + depth] = np.array([c[depth][0] for c in children])
    def logistic(cp):
        return 1 / (1 + 10 ** (-np.clip(cp, -10000, 10000) / 400.))

    # Second pass (Patricia at d8) is a post-hoc depth sensitivity check.
    for suffix, p in (("", x["P4"]), ("8", x["P8"])):
        s = x["S8"]
        mapped = np.empty(len(s))
        for i in range(5):
            train = (ids != i) & (abs(s) < 10000) & (abs(p) < 10000)
            mapped[ids == i] = np.interp(s[ids == i], np.sort(s[train]), np.sort(p[train]))
        mapped[abs(s) >= 10000] = s[abs(s) >= 10000]
        avg = (logistic(mapped) + logistic(p)) / 2
        x["blend" + suffix] = avg
        # Buckets 3..7 begin at phase 7. Score-label component only.
        x["phase" + suffix] = np.where([c["phase"] >= 7 for c in children], logistic(mapped), avg)
    return {name: dict(zip(keys, value)) for name, value in x.items()}


def margins(cases, panel, teachers, rival):
    def diff(c, scores):
        a, b = c["proposals"][0], c["proposals"][rival]
        if a == b:
            return 0
        i = c["id"]
        return panel["P"][i]["side"] * (scores[i, b] - scores[i, a])
    return {k: np.array([diff(c, score) for c in cases]) for k, score in teachers.items()}


def committee(margins, cut):
    group = np.stack([votes(margins[k], cut) for k in ("P12", "R12", "V12")])
    return ((group > 0).sum(axis=0) >= 2).astype(int) - ((group < 0).sum(axis=0) >= 2)


def teacher_screen(cases, m):
    # Average a turn over whichever of R12 and V12 have a view. Split tied predictions.
    totals = defaultdict(lambda: np.zeros(len(cases)))
    n = np.zeros(len(cases))
    for judge, extra in (("R12", "V8"), ("V12", "R8")):
        ref = votes(m[judge])
        n += abs(ref)
        choices = {k: np.sign(m[k]) for k in ("P4", "P8", "S8", "blend", "phase", "blend8", "S12")}
        choices["three"] = np.sign(choices["P8"] + choices["S8"] + np.sign(m[extra]))
        for k, pred in choices.items():
            totals[k] += 50 * (abs(ref) + pred * ref)
    keep = n > 0
    subset = [c for c, ok in zip(cases, keep) if ok]
    print("R/V held out: ranked at least once", len(subset), "both", sum(n == 2))
    rates = {k: t[keep] / n[keep] for k, t in totals.items()}
    for k, v in rates.items():
        print(f"  {k:6} {v.mean():.2f}% vs S8 {interval(subset, v - rates['S8'])}")


def selective(cases, rival, methods, certs, gain, votes20):
    chosen = {r["id"]: r["moves"] for r in read(SELECTION)}
    # Average the *choice*, not the score, over the paired tie breaks.
    change = np.zeros((len(cases), 3, 4))
    copied, broken = [], []
    for i, case in enumerate(cases):
        a, b = case["proposals"][0], case["proposals"][rival]
        if a == b:
            continue
        scores = chosen[case["id"]]
        delta = np.array(scores[b]) - np.array(scores[a])
        assert delta.shape == (16, 3, 4)
        right = (1 + np.sign(delta).mean(axis=0)) / 2
        h, s = methods["FH"][i], methods["FS"][i]
        change[i] = right - h
        if i in certs:
            copied.append(abs(right - h))
        if h == s and h != .5:
            broken.append(abs(right - h))
    print("fraction of strict reversals copied / strict agreements broken, half for ties;",
          len(copied), "/", len(broken), "eligible")
    for k, budget in enumerate((1, 4, 16, 64)):
        for j, name in enumerate(("random", "distance", "radius")):
            a = np.mean(copied, axis=0)[j, k]
            b = np.mean(broken, axis=0)[j, k]
            z = change[:, j, k]
            print(f"  {budget:2} {name:8} {a:6.2%} / {b:6.2%} SF: {interval(cases, gain*z)}",
                  "panel: " + interval(cases, 100*votes20*z) if votes20 is not None else "")
        diff = change[:, 2, k] - change[:, 1, k]
        print("  radius vs distance (SF)", interval(cases, diff * gain))
    # Sensitivity checks specified after examining the four-call result.
    z = change[:, 2, 1]
    net = z * gain
    largest = np.argsort(-np.abs(net))[:5]
    print("  four-call radius: five largest absolute contributions (id, change):",
          [(cases[j]["id"], float(net[j])) for j in largest])
    print("  excluding those five:", np.delete(net, largest).mean(),
          "ordinal SF, ignoring magnitude:", interval(cases, 100 * np.sign(gain) * z))
    for code in (461, 443, 569, 1302):
        idx = next(i for i, c in enumerate(cases) if c["id"] == code)
        print("  case", code, "four-call shift in probability of second proposal:", z[idx])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", action="store_true")
    parser.add_argument("--select", action="store_true")
    parser.add_argument("--coverage", action="store_true")
    args = parser.parse_args()
    cases = read(CASES)
    results = {r["id"]: r for r in read(RESULTS)}
    assert set(results) == {r["id"] for r in cases if len(proposals(r)) > 1}
    count_choices(results)
    if args.coverage:
        coverage(results)
    if args.panel:
        panel = panel_data(cases)
        teachers = teacher_scores(cases, panel)
    for rival in (1, 2):
        p, certs = games(cases, results, rival)
        methods = effects(p)
        print("\nPAIR", ("", "x1 vs hs", "x1 vs x8")[rival])
        gain = np.array([(r["grades"][rival] - r["grades"][0]) / 20 for r in cases])
        print("Stockfish 600k: grade changes in percentage points per turn")
        show(cases, methods, gain)
        certificates(cases, certs, gain * methods["complete"])
        votes20 = None
        if args.panel:
            margins_by_engine = margins(cases, panel, teachers, rival)
            votes20 = committee(margins_by_engine, 20)
            print("panel vs 600k grade: agree / oppose / 600k tie:",
                  Counter(int(np.sign(g * v)) for g, v in zip(gain, votes20) if v))
            for cut in (20, 0, 50):
                vote = committee(margins_by_engine, cut)
                print(f"panel {cut} cp: rival/base {sum(vote>0)}/{sum(vote<0)}, net preferred choices per 100 turns")
                show(cases, methods, 100 * vote,
                     ("proposals", "judge", "lists", "judge-lists", "complete", "union"))
            teacher_screen(cases, margins_by_engine)
        if args.select:
            selective(cases, rival, methods, certs, gain, votes20)


if __name__ == "__main__":
    main()
