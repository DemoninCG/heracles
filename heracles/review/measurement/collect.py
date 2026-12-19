"""M1A: fill one missing search cell and price the submitted children."""
from pathlib import Path
import json
import subprocess as sp
import sys
import tempfile
import time

import chess
import chess.engine

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT/"recursive/control"))
from common import OUT, SOURCE, digest, lab, load, save
from price import ENGINES, read
from reach import jobs
from study import driver


PROBE = r"""
static void probe(void)
{
    snapshot();
    printf("[");
    for (mask=0; mask<4; ++mask) {
        SearchLimits lim = {.max_nodes=98304};
        SearchResult r;
        char u[8];
        restore();
        search_go(&live,&lim,&r);
        move_to_str(r.best_move,u);
        if (mask) printf(",");
        printf("[\"%s\",%d,%d,%u]",u,r.score,r.depth,r.nodes);
    }
    puts("]");
    mask=0;
    restore();
}
"""


def build(folder):
    # Each archived diff is one hunk. Gate the changed lines as a unit.
    text = (SOURCE/"search.c").read_text()
    for bit, name in enumerate(("alpha", "retry")):
        hunk = (OUT/(name+".patch")).read_text().splitlines(keepends=True)[3:]
        start = next(i for i, s in enumerate(hunk) if s[0] in "+-")
        stop = max(i for i, s in enumerate(hunk) if s[0] in "+-") + 1
        before = "".join(s[1:] for s in hunk[:start])
        after = "".join(s[1:] for s in hunk[stop:])
        old = "".join(s[1:] for s in hunk[start:stop] if s.startswith("-"))
        new = "".join(s[1:] for s in hunk[start:stop] if s.startswith("+"))
        branch = f"if (mask & {1 << bit}) {{\n{new}}}"
        if old:
            branch += f" else {{\n{old}}}"
        text = lab.edit(text, before+old+after, before+branch+"\n"+after)
    src = folder/"four.c"
    src.write_text(driver(PROBE, "static int mask;\n"+text))
    exe = folder/"four"
    sp.run(["gcc", "-std=c99", "-O3", "-Wall", "-I", str(SOURCE), str(src), "-o", str(exe)],
           check=True)
    return exe, digest(src)


def positions():
    data = load(OUT/"reach.json.gz")
    rows, history = [], 0
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        exe, source = build(Path(tmp))
        for i, ((commands, key), expected) in enumerate(zip(jobs(), data["keys"], strict=True)):
            assert key == expected
            cells = json.loads(sp.check_output([exe], input=commands, text=True))
            assert cells[:3] == [data["rows"][name][i][-1][:4] for name in ("X", "alpha", "retry")]
            history += commands.count("?")
            rows.append([key, cells])
    assert len(rows) == 256
    first = [[r[:3], [r[3][-1][i] for i in (0, 4, 2, 3)]]
             for r in load(OUT/"depth.json.gz")["rows"]]
    assert len(first) == 1280
    return first+rows, source, history


def grade(engine, moves, who, depth):
    board = chess.Board()
    for move in moves.split():
        board.push_uci(move)
    outcome = board.outcome(claim_draw=True)
    if outcome:
        u = .5 if outcome.winner is None else int(outcome.winner == board.turn)
        return [None, 1-u, 0, 0, "rule"]
    last = None
    with engine.analysis(board, chess.engine.Limit(depth=depth), game=object(),
                         info=chess.engine.INFO_SCORE | chess.engine.INFO_BASIC) as stream:
        for info in stream:
            if "score" in info:
                last = info
    assert last and not (last.get("upperbound") or last.get("lowerbound"))
    score = last["score"].relative
    cp = score.score(mate_score=10000)
    if score.is_mate():
        u, tag = int(cp > 0), "mate"
    elif who == "sf":
        u, tag = last["wdl"].relative.expectation(), "wdl"
    else:
        u, tag = 1/(1+10**(-cp/400)), "logistic"
    assert last["depth"] >= depth or tag == "mate"
    return [cp, 1-u, last["depth"], last["nodes"], tag]


def main(path):
    assert not path.exists()
    pins = lab.pins()
    for name in ("depth.json.gz", "reach.json.gz", "alpha.patch", "retry.patch"):
        pins[name] = digest(OUT/name)
        assert f"{pins[name]}  evidence/{name}" in (OUT.parent/"SHA256SUMS").read_text().splitlines()
    versions = load(ROOT/"trials/golden/matches.json")["teachers"]["versions"]
    for who in ("sf", "pat"):
        pins[who] = digest(ENGINES[who])
        assert pins[who] == versions[who]
    for p in (HERE/"plan.md", Path(__file__), lab.HERE/"trace.c", OUT.parent/"study.py",
              OUT.parent/"reach.py", lab.DATA/"fit.json.gz", lab.DATA/"tune.json.gz"):
        pins[p.name] = digest(p)
    start = time.monotonic()
    rows, pins["four.c"], history = positions()
    prefixes = {tuple(r[:3]): r[3] for split in ("fit", "tune") for r in read(split)}
    tasks = set()
    for i, (key, cells) in enumerate(rows):
        moves = [c[0] for c in cells]
        prefix = prefixes[tuple(key)]
        if i < 1280:
            for a, b in ((0, 1), (2, 3)):
                if moves[a] != moves[b]:
                    tasks.update(prefix+" "+m for m in (moves[a], moves[b]))
        elif len(set(moves)) > 1:
            tasks.update(prefix+" "+m for m in moves)
        rows[i].append(prefix)
    assert 0 < len(tasks) <= 1600
    seconds = {"forks_and_setup": round(time.monotonic()-start, 2)}
    print(len(rows), "roots,", history, "historical submissions,", len(tasks),
          "children per judge", flush=True)
    prices = {}
    for who, depth in (("sf", 15), ("pat", 12)):
        start = time.monotonic()
        with chess.engine.SimpleEngine.popen_uci(str(ENGINES[who]), timeout=300) as engine:
            engine.configure({"Threads": 1, "Hash": 8, **({"UCI_ShowWDL": True} if who == "sf" else {})})
            prices[who] = {m: grade(engine, m, who, depth) for m in sorted(tasks)}
        seconds[who] = round(time.monotonic()-start, 2)
    save(path, dict(pins=pins, chess=chess.__version__, seconds=seconds, historical=history,
                    rows=rows, prices=prices))


if __name__ == "__main__":
    # Use caller/guard.py and its standard single monitored worker.
    from thermal import group
    scope = Path("/proc/self/cgroup").read_text().strip().split("/")[-1]
    worker = group(scope)
    sp.run(["systemctl", "--user", "set-property", "--runtime", scope,
            "CPUQuota=35%", "CPUQuotaPeriodSec=20ms"], check=True)
    assert (worker/"cpu.max").read_text().split() == ["7000", "20000"]
    main(Path(sys.argv[1]))
