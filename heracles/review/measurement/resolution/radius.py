"""M12: local readout steps versus a smoothed difference of move grades."""
import json
from pathlib import Path
import sys
import tempfile
from time import monotonic

import numpy as np

from meters import HERE, digest, load

INNER = 160
RADII = (1, 4, 8, 16)


def collect(path):
    from searches import compile_seats, forced, inputs, save, setup
    from screen import board, probe
    from judges import Judges
    from matches import independent

    locks, arms = inputs(*(HERE/k for k in ("forecast.json.gz", "M12.md", "radius.py",
                                          "judges.py", "matches.py")))
    book = load(HERE/"forecast.json.gz")
    assert all(digest(HERE/k) == v for k, v in book["pins"].items())
    panel = [r[2] for r in load(HERE/"panel.json.gz")["forecast"]]
    old = load(HERE/"turns.json.gz")
    legal = [{m.uci() for m in board(h.split()).legal_moves} for h in panel]
    lines = [[m.encode() for m in h.split()] for h in panel]
    base = np.array(arms["X"]["head"])
    turns, checked, seconds = {}, 0, 0.
    disputed = [set() for _ in panel]
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        folder = Path(tmp)
        seats, builds = compile_seats(folder)
        assert builds == old["builds"]
        for axis in book["names"]:
            rows = {}
            for k in range(-16, 17):
                name = axis+("+" if k > 0 else "-")
                if k == 0 or abs(k) == 16:
                    batch = [t[:4] for t in old["turns"]["cold"][name if k else "X"]]
                else:
                    count = len(panel) if abs(k) in RADII else INNER
                    delta = np.array(arms[name]["head"])-base
                    head = base+np.rint(delta*(abs(k)/16)).astype(int)
                    variant = {name: dict(head=head.tolist())}
                    tic = monotonic()
                    seat = setup(seats, variant, name)
                    batch = [forced(seat, h, 2048, 0)[0][:4] for h in lines[:count]]
                    seconds += monotonic()-tic
                    assert all(t[0] in legal[i] and 0 < t[3] <= 2048 for i, t in enumerate(batch))
                    if (axis, k) in (("pair", -1), ("king", 4)):
                        exe = independent(folder, name, variant)
                        for i in range(0, count, 32):
                            assert probe(panel[i], 2048, False, exe) == batch[i]
                            checked += 1
                    rows[str(k)] = batch
                for i, t in enumerate(batch):
                    disputed[i].add(t[0])
            turns[axis] = rows
            print(axis, round(seconds, 2), flush=True)
    tic = monotonic()
    with Judges(book, False) as judges:
        for h, moves in zip(panel, disputed, strict=True):
            if len(moves) > 1:
                for m in sorted(moves):
                    judges.value("16384", h+" "+m)
    save(path, dict(pins=locks, turns=turns, added=judges.added["16384"], checked=checked,
                    seconds=dict(choose=seconds, price=monotonic()-tic)))


def pair(v):
    return v.reshape(len(v)//2, 2, -1).mean(1)


def smooth(grade, node, cost, move, stride):
    # Rows are roots, columns are the ordered stops. Couple across legs.
    y = pair(grade[:, ::stride])
    steps = np.diff(y, axis=1)
    full = (y[:, -1]-y[:, 0])/steps.shape[1]
    np.testing.assert_allclose(steps.mean(1), full, atol=1e-12)
    v = full.var(ddof=1)
    w = steps.var(1).mean()
    def charge(i, j):
        # Independent race from scratch; pay for both children only on disputes.
        return (node[:, i]+node[:, j]+(cost[:, i]+cost[:, j])*(move[:, i] != move[:, j])).mean()
    endpoints = charge(0, -1)
    random = charge(slice(None, -stride, stride), slice(stride, None, stride))
    return dict(step=float(full.mean()), se=float(np.sqrt(v/len(full))),
                drew_se=float(np.sqrt((v+w)/len(full))), variance=float((v+w)/v),
                counts=[float(endpoints), float(random)], efficiency=float((v+w)*random/(v*endpoints)))


def local(gap, ref, diff):
    def stats(x):
        return [float(x.mean()), float(x.std(ddof=1)/np.sqrt(len(x)))]
    a, b = np.split(gap, 2)
    return dict(gap=stats(gap), nonlinear=stats(gap-ref),
                changed=int(diff.sum()), same=bool(a.mean()*b.mean() > 0))


def report():
    files = ("radius.py", "radius.json.gz", "M12.md", "forecast.json.gz", "results.json")
    pins = {k: digest(HERE/k) for k in files}
    book = load(HERE/"forecast.json.gz")
    raw = load(HERE/"radius.json.gz")
    games = load(HERE/"results.json")
    assert games["forecast"] == pins["forecast.json.gz"]
    assert all(pins[k] == v for k, v in raw["pins"].items() if k in pins)
    assert all(digest(HERE/k) == v for k, v in book["pins"].items())
    panel = [r[2] for r in load(HERE/"panel.json.gz")["forecast"]]
    old = load(HERE/"turns.json.gz")["turns"]["cold"]
    prices = load(HERE/"native.json.gz")["prices"]["16384"] | raw["added"]
    axes, summaries = {}, {}
    for j, axis in enumerate(book["names"]):
        rows = {int(k): batch for k, batch in raw["turns"][axis].items()}
        rows.update({-16: old[axis+"-"], 0: old["X"], 16: old[axis+"+"]})
        grade, node, cost, move = {}, {}, {}, {}
        for k in sorted(rows):
            batch = rows[k]
            p = [prices.get(h+" "+t[0]) for h, t in zip(panel, batch)]
            assert all(t or len({r[i][0] for r in rows.values() if i < len(r)}) == 1
                       for i, t in enumerate(p))
            grade[k] = np.array([100*t[1] if t else 0 for t in p])
            cost[k] = np.array([t[3] if t else 0 for t in p])
            node[k] = np.array([t[3] for t in batch])
            move[k] = np.array([t[0] for t in batch])
        inner = [np.column_stack([v[k][:INNER] for k in sorted(rows)])
                 for v in (grade, node, cost, move)]
        gaps = {k: pair(grade[k]-grade[-k]).ravel() for k in RADII}
        np.testing.assert_allclose(gaps[16].mean(), book["methods"]["cold.16384"]["gap"][j],
                                   atol=1e-12)
        axes[axis] = dict(smooth={str(s): smooth(*inner, s) for s in (1, 2)},
                          local={str(k): local(gaps[k], k/16*gaps[16], move[k] != move[-k])
                                 for k in RADII})
    for k in map(str, RADII):
        trials = [v["local"][k] for v in axes.values()]
        m, se = np.array([t["gap"] for t in trials]).T
        q = np.sign(m)
        count = sum(abs(t["nonlinear"][0]) > 1.96*t["nonlinear"][1] for t in trials)
        summaries[k] = dict(rms_gap=float(np.sqrt(np.mean(m*m))), rms_se=float(np.sqrt(np.mean(se*se))),
                            changes=sum(t["changed"] for t in trials),
                            split=sum(t["same"] for t in trials), nonlinear=count,
                            same16=int((q == np.sign(book["methods"]["cold.16384"]["gap"])).sum()),
                            clear=int((abs(m) > 1.96*se).sum()),
                            transfer=float(q@games["scope"]["pooled"]/len(q)))
    return dict(pins=pins, summary=summaries, axes=axes)


if __name__ == "__main__":
    if sys.argv[1:] == ["report"]:
        stats = report()
        print(stats["summary"])
        for s in ("1", "2"):
            print(s, [round(v["smooth"][s]["efficiency"], 2) for v in stats["axes"].values()])
        path = HERE/"radius.json"
        if path.exists():
            assert load(path) == stats
        else:
            path.write_text(json.dumps(stats, allow_nan=False, indent=2)+"\n")
    else:
        collect(Path(sys.argv[1]))
