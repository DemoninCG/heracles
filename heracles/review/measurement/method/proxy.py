"""P1: a decision-level proxy at target depth, judged by Stockfish (P1/plan.md).

Use (under ../throughput/mguard.py, P12):
  python -B proxy.py run DESIGN.json OUT.jsonl
  python -B proxy.py evaluate RESULT.json P1-F1.json P1-F1.jsonl P1-F2.json P1-F2.jsonl
"""
import gzip
import json
import multiprocessing as mp
import os
from pathlib import Path
import random
import sys
import tempfile
import time

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import factorial  # noqa: E402
from common import DESCENT, UCI, digest, guarded  # noqa: E402

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def positions(seed=20261221):
    """Decision points of the D1 98k games after the opening, recorded |score| <= 1000."""
    out = []
    for name in ("deep.json.gz", "calib-deep.json.gz"):
        with gzip.open(DESCENT/name, "rt") as f:
            d = json.load(f)
        for rec in d["matches"]:
            for game in rec[4]:
                played = list(rec[3])
                for turn in game[2]:
                    if abs(turn[1]) <= 1000:
                        out.append(list(played))
                    played.append(turn[0])
    random.Random(seed).shuffle(out)
    return out


class Judge(UCI):
    def __init__(self, exe, nodes):
        super().__init__(exe)
        for c in ("setoption name Threads value 1", "setoption name Hash value 16",
                  "setoption name UCI_ShowWDL value true"):
            self.send(c)
        self.ready()
        self.nodes = nodes

    def value(self, moves, move):
        """Expected score (W + D/2)/1000 of `move` for the side to move."""
        self.send("ucinewgame")
        self.ready()
        self.send(f"position fen {START}"+(" moves "+" ".join(moves) if moves else ""))
        self.send(f"go nodes {self.nodes} searchmoves {move}")
        wdl = None
        for line in self.until("bestmove"):
            t = line.split()
            if t[:2] == ["info", "depth"] and "wdl" in t:
                i = t.index("wdl")
                wdl = [int(v) for v in t[i+1:i+4]]
        assert wdl is not None and sum(wdl) == 1000, wdl
        return (wdl[0]+wdl[1]/2)/1000


_w = None


def _init(exe, cpus, files, sums, sf, sf_nodes):
    global _w
    factorial._worker_init(exe, cpus, files, sums)
    _w = (factorial._seats[0], Judge(sf, sf_nodes))


def job(args):
    design, k, moves, x = args
    seat, judge = _w
    out = []
    for row in (x, [-v for v in x]):
        s = factorial.setting(design, row)
        seat.prepare(s)
        mv, _ = seat.go(START, moves, s["nodes"])
        out.append(mv)
    if out[0] == out[1]:
        return [k, x, out[0], out[1], None, None, 0.0]
    e0, e1 = judge.value(moves, out[0]), judge.value(moves, out[1])
    return [k, x, out[0], out[1], e0, e1, round(e0-e1, 4)]


def run(design_path, dest):
    design = json.loads(design_path.read_text())
    exe = design["engine"]
    assert digest(exe) == design["engine_sha256"] and digest(design["sf"]) == design["sf_sha256"]
    guarded()
    assert not dest.exists()
    pos = positions(design["seed"])
    pseudo = dict(design, lines=[0, len(pos)])
    rows = factorial.rows(pseudo)
    todo = ((design, k, pos[k], rows[k]) for k in range(len(pos)))
    cpus = [int(c) for c in design.get("cpus", "").split(",") if c != ""]
    with tempfile.TemporaryDirectory(dir=os.environ.get("HERACLES_TMP")) as tmp:
        files, sums = factorial.prepare_heads(exe, Path(tmp))
        assert sums == design["head_checksums"], sums
        init = (exe, cpus, files, sums, design["sf"], design["sf_nodes"])
        n, tic = 0, time.monotonic()
        with mp.Pool(design["workers"], _init, init) as pool, dest.open("x", buffering=1) as out:
            for r in pool.imap(job, todo, chunksize=1):
                if time.monotonic()-tic > design["budget_s"]:
                    pool.terminate()
                    break
                out.write(json.dumps(r)+"\n")
                n += 1
                if n % 1000 == 0:
                    print(f"{design['name']}: {n} positions, {time.monotonic()-tic:.0f} s", flush=True)
    print(f"{design['name']}: {n} positions within {design['budget_s']} s", flush=True)


def effects(design, path):
    rec = [json.loads(s) for s in Path(path).read_text().splitlines() if s.strip()]
    x = np.array([r[1] for r in rec], float)
    y = np.array([r[6] for r in rec])
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    resid = y - x @ beta
    xtx_inv = np.linalg.inv(x.T @ x)
    cov = xtx_inv @ (x.T*(resid**2)) @ x @ xtx_inv
    se = np.sqrt(np.diag(cov))
    differ = float(np.mean([r[2] != r[3] for r in rec]))
    return {f: (float(b), float(s)) for f, b, s in zip(design["factors"], beta, se)}, len(rec), differ


def loo_mse(pred, truth):
    """Leave-one-out through-origin WLS scale; weighted MSE of the left-out predictions."""
    keys = list(truth)
    p = np.array([pred[k] for k in keys])
    t = np.array([truth[k][0] for k in keys])
    w = 1/np.array([truth[k][1] for k in keys])**2
    errs = []
    for i in range(len(keys)):
        m = np.arange(len(keys)) != i
        s = np.sum(w[m]*t[m]*p[m])/np.sum(w[m]*p[m]**2)
        errs.append(w[i]*(t[i]-s*p[i])**2)
    return float(np.sum(errs)/np.sum(w))


def evaluate(dest, *args):
    from scipy import stats
    truth, proxy, games16, info = {}, {}, {}, {}
    for design_path, path in zip(args[0::2], args[1::2]):
        design = json.loads(Path(design_path).read_text())
        tag = design["experiment"]            # "F1" or "F2"
        r98 = json.loads((HERE/tag/f"{tag}-98k-result.json").read_text())["effects"]
        r16 = json.loads((HERE/tag/f"{tag}-16k-result.json").read_text())["effects"]
        eff, n, differ = effects(design, path)
        info[design["name"]] = dict(positions=n, differ=round(differ, 3),
                                    effects={f: [round(b*1000, 3), round(s*1000, 3)] for f, (b, s) in eff.items()})
        for f in design["factors"]:
            key = f"{tag}:{f}"
            truth[key] = (r98[f]["elo"], r98[f]["se"])
            proxy[key] = eff[f][0]
            games16[key] = r16[f]["elo"]
    out = dict(runs=info, mse_proxy=loo_mse(proxy, truth), mse_16k=loo_mse(games16, truth))
    out["survives"] = out["mse_proxy"] < out["mse_16k"]
    small = [k for k in truth if k.split(":")[1] not in ("NODES", "G8", "K90T8")]
    for name, pred in (("proxy", proxy), ("16k", games16)):
        for label, keys in (("all", list(truth)), ("small", small)):
            a = [pred[k] for k in keys]
            b = [truth[k][0] for k in keys]
            out[f"{name}_{label}"] = dict(pearson=round(float(np.corrcoef(a, b)[0, 1]), 3),
                                          spearman=round(float(stats.spearmanr(a, b)[0]), 3))
    Path(dest).write_text(json.dumps(out, indent=1)+"\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "run":
        run(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
    elif len(sys.argv) >= 4 and sys.argv[1] == "evaluate":
        evaluate(sys.argv[2], *sys.argv[3:])
    else:
        raise SystemExit(__doc__)
