"""Combine the development ledgers and fix every forecast before M8."""
from pathlib import Path
import sys

import numpy as np

from meters import FILES, HERE, OLD, ballots, data, dev, digest, load, metrics


def all_metrics(d):
    result = metrics(d)
    for label, arms in d["film"]["grades"].items():
        result[label] = {k: np.array(x) for k, x in arms.items()}
    # Equalize the departure rate exactly (ratio estimates). Use the
    # linearized influence vectors for SEs, not zeros on unchanged roots.
    for mode in ("flash", "cold", "warm"):
        for label in ("16384", "external"):
            normalized = {}
            for k, grade in result[mode+"."+label].items():
                depart = -result[mode+".agree"][k]
                rate = depart.mean()
                if rate:
                    price = grade.mean()/rate
                    normalized[k] = price+(grade-depart*price)/rate
                else:
                    normalized[k] = np.zeros_like(grade)
            result[mode+".equal"+label] = normalized
    return result


def cost(d, label, players):
    """Wall model: rate each kind of call by its actual collection mean.

    First cost includes one X reference and one new player. Batch cost
    includes X once and all new players. No charge for cached old edits.
    Calls shared by two programs are counted just once in either case.
    """
    mode, method = label.split(".")
    if mode == "film":
        f = d["film"]
        return dict(first=f["seconds"]+f["elapsed"], batch=f["seconds"]+len(players)*f["elapsed"],
                    marginal=f["elapsed"], labels=0, calls=0)
    rows = d["panel"]["forecast"]
    n = d["native"]
    r = d["turns"]["turns"]
    t = d["turns"]["seconds"]
    if mode == "fork":
        tests = d["exam"]["tests"]
        extra = n["seconds"]["roots"]+t["flash"]["X"]
        prep = n["seconds"]["16384"] if method.endswith("N") else sum(
            d[k]["seconds"]["prices"] for k in ("sf", "pat"))
        extra += prep*2*len(tests)/len(n["prices"]["16384"])
        timers = d["exam"]["seconds"]
        return dict(first=extra+np.mean([timers[k] for k in players]),
                    batch=extra+sum(timers[k] for k in players),
                    marginal=np.mean([timers[k] for k in players]), labels=2*len(tests),
                    calls=2*len(tests))
    overhead, rate = t[mode]["X"], 0.
    if method in ("hit", "escape") or method in ("lossN", "squaredN"):
        overhead += n["seconds"]["roots"]
    if method == "escape" and mode != "flash":
        overhead += t["flash"]["X"]
    if method in ("lossE", "squaredE"):
        overhead += sum(d[k]["seconds"]["roots"] for k in ("sf", "pat"))
    for judge, uses in {
        "16384": ("16384", "tape16384", "blend", "robust", "tape", "binary", "rise", "capN", "equal16384"),
        "512": ("512", "rise"),
        "4096": ("4096",),
        "sf": ("sf", "tapesf", "wdl", "external", "tapeE", "blend", "tape", "binary", "robust", "equalexternal"),
        "pat": ("pat", "tapepat", "external", "tapeE", "blend", "tape", "binary", "robust", "equalexternal"),
    }.items():
        if method in uses:
            rate += n["seconds"][judge] if judge.isdigit() else d[judge]["seconds"]["prices"]
    rate /= len(n["prices"]["16384"])
    union, first = set(), []
    for k in players:
        labels = set()
        if rate:
            for row, a, b in zip(rows, r[mode]["X"], r[mode][k], strict=True):
                if method.startswith("tape"):
                    if ballots(a) == ballots(b):
                        continue
                    choices = set(ballots(a)+ballots(b))
                else:
                    choices = {a[0], b[0]}
                if len(choices) > 1:
                    labels.update(row[2]+" "+m for m in choices)
        union.update(labels)
        first.append(overhead+t[mode][k]+len(labels)*rate)
    batch = overhead+sum(t[mode][k] for k in players)+len(union)*rate
    return dict(first=np.mean(first), batch=batch,
                marginal=np.mean([t[mode][k] for k in players]),
                labels=len(union), calls=len(rows))


def names_of(d):
    return sorted(k[:-1] for k in d["directions"]["arms"] if k.endswith("+"))


def summary(x, names):
    gap = np.array([x[k+"+"]-x[k+"-"] for k in names])
    se = gap.std(1, ddof=1)/np.sqrt(gap.shape[1])
    z = np.divide(gap.mean(1), se, out=np.zeros(len(names)), where=se > 0)
    return dict(values={k: float(a.mean()) for k, a in x.items()},
                gap=gap.mean(1).tolist(), se=se.tolist(), z=z.tolist())


def measure(ledgers, report=False):
    names = names_of(ledgers)
    players = [k+s for k in names for s in "+-"]
    raw = all_metrics(ledgers)
    scores = dev(raw, names)
    predictions = {}
    for k, values in raw.items():
        item = summary(values, names)
        item["old"] = scores[k]
        item["cost"] = cost(ledgers, k, players)
        predictions[k] = item
        if report:
            print(f"{k:22}", *scores[k].values(), round(item["cost"]["batch"], 2),
                  "".join("+" if a > 0 else "-" if a < 0 else "." for a in item["gap"]))
    return predictions


def read():
    return {**data(), "film": load(HERE/"film.json.gz")}


if __name__ == "__main__":
    d = read()
    if len(sys.argv) == 1:
        measure(d, True)
    else:
        from matches import schedule
        from panel import save
        files = [k+".json.gz" for k in (*FILES, "film")]
        files.extend(("freeze.py", "matches.py", "meters.py", "M8.md", "M7.md",
                      "panel.py", "directions.py", "visits.h", "searches.py",
                      "seat.c", "film.py", "prices.py", "../validation/ranking.json"))
        pins = {k: digest(HERE/k) for k in files}
        for ledger in d.values():
            assert all(pins[k] == v for k, v in ledger["pins"].items() if k in pins)
        jobs = {k: schedule(k, d["directions"]["arms"]) for k in ("short", "deep")}
        save(Path(sys.argv[1]), dict(pins=pins, names=names_of(d), methods=measure(d), **jobs))
