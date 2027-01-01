"""Many settings tested in the same games, each start playing one setting against its exact opposite.

    python -B research/search37/factorial.py check F1      # does every factor change the search?
    python -B research/search37/factorial.py run F1 -j 6   # resumes after a stop
    python -B research/search37/factorial.py show F1       # only when finished
    python -B research/search37/factorial.py choose F1     # the bundle, by PLAN.md's rules

Rows come from 128-run Hadamard blocks with random columns and signs, so within a
block every factor is balanced and uncorrelated with every other (tnfact.py's design).
"""

import argparse
import gzip
import json
import math
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from match import DATA, EXE, HERE, Engine, defaults, game, read

K = 1600/math.log(10)           # Elo per unit of score near an even match
N = 128
HADAMARD = np.array([[(-1)**bin(a & b).count("1") for b in range(N)] for a in range(N)])

C1 = dict(malus=6, hbm=30, hdiv=6, butter=1, lmrh=7, lmrb=128, cgain=288, wp=13, wc2=11, cstep=10, cclamp=296, rfp=87, rfpi=52,
          nmpg=34, nmpx=6, lmpn=1, qdelta=220, qlz=600, wc4=0, frc=1, cxl=40, hnd=1, ph=1, lfl=1, rfpc=15)

C2 = dict(malus=6, hbm=30, hdiv=6, butter=1, lmrh=7, lmrb=128, cgain=288, wp=13, wc2=11, cstep=11, cclamp=296, rfp=93, rfpi=59,
          nmpg=34, nmpx=6, lmpn=1, qdelta=220, qlz=600, wc4=0, frc=1, ph=1, lfl=1, rfpc=10, fut=87, slot4=0, wone=6)

C3 = {**C2, "hbm": 35, "lmrh": 9, "lmrb": 112, "lmrd": 709, "wone": 8, "rfp": 87, "zrt": 1}       # with X2_WISE_P17_G2

C4 = {**C3, "rfp": 83, "gm": 264, "sneg": 1, "iirc": 4, "hnd": 1}

DESIGNS = {"N1": dict(seed=3705, first=5120, n=2048, cap=65536, base=C4, exe="f4-p17g2", constants={}, parts={}, rules={},
                      networks=["f4-p17g2", "n-bal5", "n-mg40"], star=True),
    "F4": dict(
    seed=3704, book="dev2", first=6144, n=4096, cap=65536, base=C3, exe="f4-p17g2",
    constants=dict(gl=(240, 272), gm=(240, 272), gh=(240, 272), ol=(-6, 6), om=(-6, 6), oh=(-6, 6),
                   rfp=(78, 96), fut=(75, 99), qmargin=(20, 42), nmpg=(20, 48)),
    parts={},
    rules=dict(iirc=(0, 4), hnd=(0, 1), sneg=(0, 1), qmc=(0, 4))),
    "F3": dict(
    seed=3703, book="dev2", first=0, n=4096, cap=65536, base=C2, exe="f3-wise4t",
    constants=dict(
        phw=(2, 8), hbm=(22, 40), malus=(3, 9), contb=(4, 10), pcm=(1, 4), hdiv=(5, 7), lmrh=(4, 11), lmrb=(96, 160), lmrd=(560, 760),
        wmi=(7, 15), wone=(3, 10), cstep=(8, 14),
        rfp=(81, 105), rfpc=(3, 17), rfpi=(43, 75), nmpg=(14, 54), nmpd=(4, 6), lmpn=(0, 2), sem=(3, 5), sed=(8, 36),
        asp=(5, 14), seeq=(24, 50), seec=(60, 115), qmargin=(15, 50), razor=(120, 270)),
    parts={},
    rules=dict(zrt=(0, 1), butter=(1, 2), iirc=(0, 4), probc=(0, 200), worse=(0, 20), sneg=(0, 1), dser=(0, 50), ccnt=(0, 3),
               tthb=(0, 4), refb=(0, 2), capr=(0, 1), ttcr=(0, 1)),
    networks=["f3-wise4t", "f3-d4", "f3-p17g2", "f3-pure2"], star=True),
    "F2": dict(
    seed=3702, first=6144, n=4096, cap=65536, base={**C1, "fut": 87}, exe="f2-x1",
    constants=dict(
        hdiv=(5, 7), lmrh=(4, 10), butter=(0, 2), phw=(2, 6), lmrb=(96, 160), malus=(4, 8), hbm=(24, 36),
        cgain=(224, 352), cstep=(8, 12), wnp=(10, 16), wmi=(8, 14), wc2=(7, 15),
        rfp=(75, 99), rfpc=(5, 25), fut=(72, 102), rfpi=(37, 67), nmpg=(20, 48), nmpx=(4, 8), lmpn=(0, 2),
        qdelta=(180, 260), qlz=(540, 660), nmpd=(4, 6), sem=(3, 5), semin=(5, 7)),
    parts=dict(slot4=(0, 1)),
    rules=dict(frc=(0, 1), cxl=(0, 40), hnd=(0, 1), lmpi=(0, 1), transfer=(0, 1), wmaj=(0, 10), wkk=(0, 8), wmat=(0, 8), wone=(0, 6),
               nmpr=(3, 4), cutr=(1, 2), iirc=(0, 4)),
    networks=["f2-x1", "f2-wise4t", "f2-wisep17", "f2-gold"]),
    "F1": dict(
    seed=3701, first=0, n=4096, cap=65536, base={},
    constants=dict(
        malus=(3, 7), contb=(5, 9), hbm=(21, 33), hbx=(1150, 1770), age=(2, 4), pcm=(1, 3),
        hdiv=(4, 6), butter=(1, 3), lmrh=(7, 13), hprune=(500, 1700), lmrb=(110, 180), lmrd=(600, 720),
        cgain=(192, 320), wp=(10, 20), wc2=(5, 13), cstep=(6, 10), cclamp=(176, 336),
        rfp=(87, 111), rfpi=(30, 60), nmpg=(6, 34), nmpx=(3, 7), lmpn=(-1, 1), lmpi=(-1, 1), seeq=(27, 45), seec=(70, 104),
        qdelta=(200, 280), qlz=(480, 640), qmargin=(20, 42), asp=(7, 11), razor=(151, 231), sed=(12, 28)),
    parts=dict(slot4=(0, 1), wmi=(0, 11), wnp=(0, 13), wc4=(0, 9), qcorr=(0, 1)),
    rules=dict(frc=(0, 1), cxm=(0, 4), cxl=(0, 40), evh=(0, 5), hnd=(0, 1), lph=(0, 1), spc=(0, 120), ph=(0, 1), lfl=(0, 1),
               rfpc=(0, 15)))}


def factors(d):
    return {**d["constants"], **d["parts"], **d["rules"]}


def networks(d):
    """Start index -> the two builds that meet, in random order. All pairings equally often, or with `star`
    only those with the first network, which compares it best with the others taken together."""
    names = d.get("networks")
    if not names:
        one = d.get("exe", "engine")
        return {i: (one, one) for i in range(d["n"])}
    pairs = [(a, b) for a in names for b in names if a != b and (not d.get("star") or names[0] in (a, b))]
    deal = [pairs[i % len(pairs)] for i in range(d["n"])]
    order = np.random.default_rng([d["seed"], 9]).permutation(d["n"])
    return {i: deal[order[i]] for i in range(d["n"])}


def program(name):
    return HERE / "build" / f"{name}.exe"


def rows(d):
    """Start index -> the signs of all factors."""
    k, out = len(factors(d)), {}
    for start in range(0, d["n"], N):
        g = np.random.default_rng([d["seed"], start])
        block = HADAMARD[g.permutation(N)][:, g.choice(np.arange(1, N), size=k, replace=False)]*g.choice([-1, 1], size=k)
        out.update({start+j: r for j, r in enumerate(block) if start+j < d["n"]})
    return out


def setting(d, x):
    return {**d["base"], **{k: v[int(s > 0)] for (k, v), s in zip(factors(d).items(), x)}}


def check(name):
    d = DESIGNS[name]
    x = np.array(list(rows(d).values()))
    print(len(factors(d)), "factors,", len(x), "pairs, imbalance", np.abs(x.mean(0)).max(),
          "largest correlation", np.abs(x.T @ x/len(x)-np.eye(x.shape[1])).max())
    exe = program(d.get("exe", "engine"))
    base, e = defaults(exe), Engine(32768, exe)
    today = {**base, **d["base"]}
    for k, (lo, hi) in d["constants"].items():
        assert lo < today[k] < hi, (k, "today's value must lie between the levels")
    fens = [r["fen"] for r in read(HERE / f"{d.get('book', 'dev')}.jsonl.gz")[-24:]]

    def play():
        """Three plies of a game each, the engine against itself: some memories only act from move to move."""
        out = []
        for f in fens:
            e.ask("new")
            line, seen = [], []
            for _ in range(3):
                a = json.loads(e.ask(f+("\t"+" ".join(line) if line else "")))
                line.append(a[0])
                seen += [a[0], a[1], a[2], a[4]]
            out.append((" ".join(line), *seen))
        return out
    e.settle(d["base"], base)
    today = play()
    for k, levels in factors(d).items():
        text = []
        for v in levels:
            if v == {**base, **d["base"]}[k]:
                continue
            e.settle({**d["base"], k: v}, base)
            got = play()
            assert got != today, (k, v, "changes nothing")
            text.append(f"{k}={v}: {sum(a[0] != b[0] for a, b in zip(got, today))}/24 other lines, "
                        f"{sum(a != b for a, b in zip(got, today))}/24 other searches")
        print("  "+"; ".join(text))
    e.settle(d["base"], base)
    assert play() == today, "settings do not reset"
    print("settings reset cleanly")


def run(name, workers):
    d = DESIGNS[name]
    DATA.mkdir(exist_ok=True)
    part, out = DATA / f"{name}.part", DATA / f"{name}.jsonl.gz"
    assert not out.exists(), "already played"
    done = {json.loads(s)["id"] for s in part.read_text().splitlines()} if part.exists() else set()
    starts, x, base = read(HERE / f"{d.get('book', 'dev')}.jsonl.gz")[d["first"]:d["first"]+d["n"]], rows(d), defaults(program(d.get("exe", "engine")))
    nets = networks(d)
    jobs, lock, t, count = queue.Queue(), threading.Lock(), time.monotonic(), [0]
    for i, s in enumerate(starts):
        if s["id"] not in done:
            jobs.put((i, s))
    print(f"{name}: {jobs.qsize()} pairs to play, {len(done)} done", flush=True)

    def work():
        pool = {}               # one engine per side and build, kept from pair to pair

        def engine(side, signs, name):
            exe = program(name)
            if (side, exe) not in pool:
                pool[side, exe] = Engine(d["cap"], exe)
            pool[side, exe].settle(setting(d, signs), base)
            return pool[side, exe]
        try:
            while True:
                try:
                    i, s = jobs.get_nowait()
                except queue.Empty:
                    return
                a, b = engine(0, x[i], nets[i][0]), engine(1, -x[i], nets[i][1])
                g, h = game(s["fen"], a, b), game(s["fen"], b, a)
                row = dict(id=s["id"], row=i, cluster=s["cluster"], score=[g[0], 2-h[0]], end=[g[1], h[1]], plies=[len(g[2]), len(h[2])],
                           work=[[u+v for u, v in zip(g[3][0], h[3][1])], [u+v for u, v in zip(g[3][1], h[3][0])]])
                with lock:
                    with part.open("a") as f:
                        f.write(json.dumps(row, separators=(",", ":"))+"\n")
                    count[0] += 1
                    if count[0] % 256 == 0:
                        print(f"{count[0]} pairs, {time.monotonic()-t:.0f}s", flush=True)
        finally:
            for e in pool.values():
                e.close()
    with ThreadPoolExecutor(workers) as pool:
        for r in [pool.submit(work) for _ in range(workers)]:
            r.result()
    got = sorted(map(json.loads, part.read_text().splitlines()), key=lambda r: r["row"])
    assert len(got) == d["n"]
    header = dict(design={**d, "constants": d["constants"]}, seconds=round(time.monotonic()-t))
    with gzip.open(out, "wt") as f:
        for r in [header, *got]:
            f.write(json.dumps(r, separators=(",", ":"))+"\n")
    part.unlink()
    print("finished", name, flush=True)


def fit(name):
    """Effect of the upper level against the lower, in Elo, with errors clustered by opening family."""
    d = DESIGNS[name]
    header, *got = read(DATA / f"{name}.jsonl.gz")
    assert json.loads(json.dumps(d)) == header["design"], "the design in this file is not the one played"
    x = rows(d)
    X = np.array([x[r["row"]] for r in got], float)
    y = np.array([sum(r["score"])/4-0.5 for r in got])
    others = d.get("networks", [])[1:]
    if others:                  # each network against the first
        met = networks(d)
        X = np.column_stack([X, *([(met[r["row"]][0] == n)-(met[r["row"]][1] == n)*1.0 for r in got] for n in others)])
    A = np.column_stack([np.ones(len(y)), X])
    inverse = np.linalg.inv(A.T @ A)
    beta = inverse @ A.T @ y
    u = A*(y-A @ beta)[:, None]
    _, c = np.unique([r["cluster"] for r in got], return_inverse=True)
    m = np.zeros((c.max()+1, A.shape[1]))
    np.add.at(m, c, u)
    cov = inverse @ (m.T @ m) @ inverse*len(m)/(len(m)-1)
    return K*beta[1:], K*np.sqrt(np.diag(cov))[1:], got


def together(e, s, first):
    """Mean effect of a star's networks. They never met, so their errors are independent up to the small fit terms."""
    m, r = e[first:].mean(), np.sqrt((s[first:]**2).sum())/len(e[first:])
    return m, r, m/r


def show(name):
    d = DESIGNS[name]
    e, s, got = fit(name)
    kind = {**{k: "constant" for k in d["constants"]}, **{k: "part" for k in d["parts"]}, **{k: "rule" for k in d["rules"]}}
    spread = max(0.0, float(np.mean(e**2-s**2)))
    print(f"{name}: {len(got)} pairs, standard error {s.mean():.2f}, spread of true effects about {spread**.5:.1f} Elo. "
          f"Effect = upper level against lower")
    names = list(factors(d).items())
    for j, n in enumerate(d.get("networks", [])[1:], len(names)):
        print(f"  {n:12s} against {d['networks'][0]}  {e[j]:+6.1f} +- {s[j]:.1f}   z {e[j]/s[j]:+5.2f}")
    if d.get("star"):
        print("  all of them  against {}  {:+6.1f} +- {:.1f}   z {:+5.2f}".format(d["networks"][0], *together(e, s, len(names))))
    e, s = e[:len(names)], s[:len(names)]
    for group in ("part", "rule", "constant"):
        print(group+"s")
        for j in np.argsort(-e/s):
            k, v = names[j]
            if kind[k] == group:
                print(f"  {k:8s} {v[0]:>5} -> {v[1]:<5}  {e[j]:+6.1f} +- {s[j]:.1f}   z {e[j]/s[j]:+5.2f}   shrunk {e[j]*spread/(spread+s[j]**2):+5.1f}")


def choose(name):
    """The bundle, by PLAN.md's rules for this round. Half steps are rounded toward today's value."""
    d = DESIGNS[name]
    e, s, _ = fit(name)
    today, out, story = {**defaults(program(d.get("exe", "engine"))), **d["base"]}, dict(d["base"]), []
    first = name == "F1"
    for (k, (lo, hi)), z in zip(factors(d).items(), e/s):
        now = today[k]
        if k in d["constants"]:
            better = hi if z > 0 else lo
            half = now+int((better-now)/2)
            v = (better if abs(z) >= 2 else half if abs(z) >= 1 else now) if first else (half if abs(z) >= 2 else now)
        else:
            v = hi if z >= (1 if first or now != lo else 1.5) else lo
        out[k] = v
        if v != now:
            story.append(f"{k} {now} -> {v} (z {z:+.2f})")
    base = defaults(program(d.get("exe", "engine")))
    n = len(factors(d))
    if d.get("networks"):
        z = list(zip((e/s)[n:], e[n:], d["networks"][1:]))
        best = max(z, key=lambda t: t[1])
        sure = together(e, s, n)[2] if d.get("star") else best[0]
        story.append(f"network: {best[2] if sure >= 1 else d['networks'][0]} (z {sure:+.2f})")
    print("; ".join(story))
    print("\n"+" ".join(f"{k}={v}" for k, v in out.items() if v != base[k]))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mode", choices=("check", "run", "show", "choose"))
    p.add_argument("name")
    p.add_argument("-j", type=int, default=6)
    a = p.parse_args()
    run(a.name, a.j) if a.mode == "run" else {"check": check, "show": show, "choose": choose}[a.mode](a.name)
