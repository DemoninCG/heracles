"""Score one new head (instant), a host library or a standalone trial probe.

Examples from this directory:
  python -B apply.py film mobility-
  python -B ../../../recursive/caller/guard.py apply.py cold X /tmp/opencode/x.json.gz
Use --compare PREVIOUS.json.gz for paired differences, including their SEs.
"""
import argparse
import json
from pathlib import Path
from time import monotonic

import numpy as np

from meters import HERE, digest, fixed_forks, huber, load, prices as read_prices, prob
from judges import Judges, policy


def instant(head):
    film = load(HERE/"film.json.gz")
    menu = load(HERE/"directions.json.gz")["arms"]
    p = menu[head]["head"] if head in menu else load(Path(head))
    if isinstance(p, dict):
        p = p["head"]
    p = np.asarray(p, float)
    assert p.shape == (8, 97) and np.isfinite(p).all()
    assert np.all(p == np.rint(p)) and abs(p).max() <= 30000
    values = np.array(film["weights"])@(p-menu["X"]["head"]).ravel()
    result = dict(zip(film["grades"], values.tolist()))
    if head in menu:
        np.testing.assert_allclose(values, [np.mean(row[head]) for row in film["grades"].values()],
                                   atol=1e-8)
    return result


def reader(exe):
    """Use an isolated full-reset R05 library, or one process per history."""
    if exe.suffix != ".so":
        from screen import probe
        return lambda h, n, warm: probe(h, n, warm, exe)

    import ctypes as ct
    from games import choose
    s = ct.CDLL(str(exe))
    s.start_player.restype = None
    s.play_uci.argtypes = [ct.c_char_p]
    s.play_uci.restype = None
    s.choose_uci.argtypes = [ct.c_int, ct.POINTER(ct.c_int)]
    s.choose_uci.restype = ct.c_char_p

    def search(h, n, warm):
        s.start_player()
        moves = h.split()
        for j, move in enumerate(moves):
            if warm and j >= 10 and len(moves)-j in (2, 4):
                choose(s, n)
            s.play_uci(move.encode())
        return choose(s, n)
    return search


def evaluate(mode, program, external, prior, roots_only=False, audit=None):
    from searches import MODES, PANEL, inputs
    from games import PROBE
    from screen import board

    locks, _ = inputs(HERE/"forecast.json.gz", HERE/"judges.py", Path(__file__))
    book = load(HERE/"forecast.json.gz")
    for k in ("turns", "native", "sf", "pat", "exam", "panel"):
        name = k+".json.gz"
        assert digest(HERE/name) == book["pins"][name]
    if prior:
        assert prior["mode"] == mode and prior["pins"]["forecast.json.gz"] == locks["forecast.json.gz"]
        assert prior.get("audit") == audit, "use the same judge assignment for both candidates"
        if audit is not None:
            assert prior["pins"]["allocate.json"] == digest(HERE/"allocate.json")
    exe = PROBE if program == "X" else Path(program).resolve()
    locks["probe"] = digest(exe)
    run = reader(exe)
    panel = load(PANEL)["forecast"]
    if mode == "fork":
        if external or roots_only:
            raise ValueError("the fixed fork course already includes external labels")
        d = {k: load(HERE/(k+".json.gz")) for k in ("native", "sf", "pat", "exam")}
        recorded = d["exam"]["scores"]
        tic = monotonic()
        trials = {h: run(h, 512, False) for h in recorded["X"]}
        matches = [k for k, v in recorded.items() if v == trials]
        assert program != "X" or "X" in matches
        recorded["new"] = trials
        v = fixed_forks(d, read_prices(d), [r[2] for r in panel], "new")
        return summarize(mode, locks, trials, {}, matches, v, prior, tic, book)
    n, warm = MODES[mode]
    known = load(HERE/"turns.json.gz")["turns"][mode]
    if audit is not None:
        from allocate import assignments, estimate
        path = HERE/"allocate.json"
        locks[path.name] = digest(path)
        plan = policy("fit")
        draws = list(assignments(plan, len(panel)//2, audit))
    turns, outputs = [], {}
    with Judges(book, external or audit is not None) as judges:
        labels = judges.archive
        if prior:
            for k, extra in prior["added"].items():
                if k in judges.cache:
                    judges.cache[k].update(extra)
        tic = monotonic()
        for i, (row, control) in enumerate(zip(panel, known["X"], strict=True)):
            h = row[2]
            turn = run(h, n, bool(warm))
            assert 0 < turn[3] <= n and board(h.split()).parse_uci(turn[0])
            turns.append(turn)
            a, b = turn[0], control[0]
            x, c = prob(control[1]), prob(turn[1])
            deep = labels["16384"]["roots"][h]
            y = prob(deep[1])
            scores = dict(agree=-int(a != b), hit=int(a == deep[0])-int(b == deep[0]),
                          lossN=huber(x-y)-huber(c-y))
            if row[4] is not None:
                y = prob(row[4])
                scores["lossfuture"] = huber(x-y)-huber(c-y)
            else:
                scores["lossfuture"] = 0
            def diff(k):
                return 0 if a == b else judges.value(k, h+" "+a)-judges.value(k, h+" "+b)
            if audit is not None:
                use = draws[i//2]
                scores["16384"] = diff("16384")
                scores["audit"] = estimate(plan, use, scores["16384"],
                                           diff("sf") if use[0] else None,
                                           diff("pat") if use[1] else None)
            elif not roots_only:
                scores.update({k: diff(k) for k in judges.judges})
            if external:
                y = np.mean([prob(labels[k]["roots"][h][0], 400) for k in ("sf", "pat")])
                scores["lossE"] = huber(x-y)-huber(c-y)
                if not roots_only:
                    scores["external"] = (scores["sf"]+scores["pat"])/2
                    scores["blend"] = (scores["16384"]+scores["external"])/2
                    scores["robust"] = np.clip(scores["blend"], -3, 3)
            for k, s in scores.items():
                outputs.setdefault(mode+"."+k, []).append(float(s))
    matches = [k for k, stored in known.items() if all(a == b[:4] for a, b in zip(turns, stored))]
    assert program != "X" or "X" in matches
    assert locks["probe"] == digest(exe)
    return dict(summarize(mode, locks, turns, judges.added, matches, outputs, prior, tic, book), audit=audit)


def summarize(mode, locks, turns, added, matches, outputs, prior, tic, book):
    summary, vectors = {}, {}
    for k, v in outputs.items():
        arr = np.array(v).reshape(-1, 2).mean(1)
        vectors[k] = arr.tolist()
        if k != "cold.audit":
            for name in matches:
                assert abs(book["methods"][k]["values"][name]-arr.mean()) < 1e-9
        if prior:
            if k not in prior["vectors"]:
                raise ValueError(f"reference lacks {k}; match the grading options")
            arr = arr-prior["vectors"][k]
        summary[k] = dict(mean=float(arr.mean()), se=float(arr.std(ddof=1)/np.sqrt(len(arr))))
    return dict(mode=mode, pins=locks, turns=turns, added=added, matches=matches,
                vectors=vectors, summary=summary, seconds=monotonic()-tic)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("film", "flash", "cold", "warm", "fork"))
    parser.add_argument("program", help="film: head JSON or M7 arm; otherwise host .so, probe or X")
    parser.add_argument("out", nargs="?", type=Path, help="new .json.gz ledger for a probe")
    parser.add_argument("--external", action="store_true", help="also run the two teachers on cache misses")
    parser.add_argument("--audit", type=int, metavar="SEED", help="M11 sampled cold blend; share seed across edits")
    parser.add_argument("--roots-only", action="store_true", help="skip child prices (no cache misses)")
    parser.add_argument("--compare", type=Path, help="earlier probe ledger with the same mode and methods")
    args = parser.parse_args()
    if args.audit is not None and (args.mode != "cold" or args.external or args.roots_only):
        parser.error("use --audit in cold mode without --external or --roots-only")
    if args.mode == "film":
        if args.compare or args.external or args.out or args.roots_only:
            parser.error("film takes only a head")
        print(json.dumps(instant(args.program), indent=2))
    else:
        if not args.out or not args.out.name.endswith(".json.gz") or args.out.exists():
            parser.error("provide an unused output path ending in .json.gz")
        result = evaluate(args.mode, args.program, args.external, load(args.compare) if args.compare else None,
                          args.roots_only, args.audit)
        result["reference"] = digest(args.compare) if args.compare else "X"
        from panel import save
        save(args.out, result)
        print(json.dumps(result["summary"], indent=2))
