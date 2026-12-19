"""Summarize throughput runs (plan.md): rate, temperature, pauses, power, determinism.

Use: python -B report.py [runs/]   -> prints a table and writes results.json
"""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
WINDOW = 180      # measured: the final three minutes of each sweep configuration
TAIL = 60         # temperature criterion: mean of the final minute
SOAK_WINDOW = 600  # soak: the final ten minutes
LIMIT_C = 77.0
# Mean counts per recorded game (descent mid+calib-mid; deep+calib-deep).
PER_GAME = {"mid": (2049618+2080204)/2, "deep": (12742901+13165488)/2}
# The current single slot: about 1.8 M counts/s (descent records).
SLOT = {"mid": (1807581+1798638)/2, "deep": (1817153+1785893)/2}


def rows(path):
    lines = path.read_text().splitlines()
    return json.loads(lines[0]), [json.loads(s) for s in lines[1:]]


def telemetry(path, lo, hi):
    head, *body = [s.split("\t") for s in path.read_text().splitlines()]
    out = [dict(zip(head, r)) for r in body]
    return [r for r in out if lo <= float(r["mono"]) <= hi]


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs)/len(xs) if xs else None


def summarize(folder, name, window=WINDOW, tail=TAIL):
    header, games = rows(folder/f"{name}.jsonl")
    hi = header["deadline"]
    lo = hi-window
    rate = busy = 0.0
    counted = 0
    for w in range(header["workers"]):
        mine = [g for g in games if g[0] == w and g[6] >= lo and g[7] <= hi]
        wall = sum(g[7]-g[6] for g in mine)
        if wall:
            rate += sum(g[9] for g in mine)/wall
            busy += wall
            counted += len(mine)
    t = telemetry(folder/f"{name}.tsv", lo, hi)
    last = [r for r in t if float(r["mono"]) >= hi-tail]
    temp = [int(r["temp"])/1000 for r in t if r["temp"] != "None"]
    use = [float(r["usage_s"]) for r in t if r["usage_s"] != "None"]
    ppt = mean([float(r["ppt_w"]) for r in t if r["ppt_w"] != "None"])
    stage = header["stage"]
    return dict(
        name=name, stage=stage, workers=header["workers"], cpus=header["cpus"],
        ceiling_cpus=header["ceiling_cpus"], profile=header["profile_end"],
        games=len(games), identical=sum(bool(g[10]) for g in games),
        window_games=counted, counts_per_s=round(rate),
        vs_slot=round(rate/SLOT[stage], 2),
        games_per_hour=round(3600*rate/PER_GAME[stage]),
        deep_games_per_hour=round(3600*rate/PER_GAME["deep"]),
        busy=round(busy/(header["workers"]*window), 3),
        cpus_used=round((use[-1]-use[0])/(float(t[-1]["mono"])-float(t[0]["mono"])), 2) if len(use) > 1 else None,
        temp_mean=round(mean(temp), 1), temp_max=max(temp),
        temp_tail=round(mean([int(r["temp"])/1000 for r in last if r["temp"] != "None"]), 1),
        paused=sum(r["state"] != "running" for r in t),
        ppt_w=round(ppt, 1), counts_per_joule=round(rate/ppt) if ppt else None,
        fan_rpm=round(mean([int(r["fan1"]) for r in t if r["fan1"] != "None"])),
        mhz_max=round(mean([int(r["mhz_max"]) for r in t])),
        mhz_mean=round(mean([int(r["mhz_mean"]) for r in t])))


def eligible(s):
    return s["identical"] == s["games"] and s["paused"] == 0 and s["temp_tail"] <= LIMIT_C


def choose(summaries):
    """plan.md: highest rate among eligible runs; within 3%, the cooler one."""
    ok = [s for s in summaries if eligible(s)]
    if not ok:
        return None
    best = max(s["counts_per_s"] for s in ok)
    near = [s for s in ok if s["counts_per_s"] >= 0.97*best]
    return min(near, key=lambda s: s["temp_tail"])


def table(summaries):
    cols = ("name", "profile", "workers", "counts_per_s", "vs_slot", "games_per_hour",
            "deep_games_per_hour", "temp_tail", "temp_max", "paused", "ppt_w",
            "counts_per_joule", "fan_rpm", "mhz_max", "busy", "identical", "games")
    print("\t".join(cols))
    for s in summaries:
        print("\t".join(str(s[c]) for c in cols))


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE/"runs"
    log = json.loads((folder/"sweep.json").read_text())
    sweep = [summarize(folder, c["name"]) for c in log["configs"] if c.get("ran")]
    soak = [summarize(folder, c["name"], SOAK_WINDOW, SOAK_WINDOW) for c in log.get("soak", []) if c.get("ran")]
    table(sweep+soak)
    pick = choose(sweep)
    print("selected:", pick and pick["name"])
    for s in soak:
        print("soak", s["name"], "passes" if eligible(s) else "FAILS")
    (HERE/"results.json").write_text(json.dumps(dict(
        window_s=WINDOW, tail_s=TAIL, soak_window_s=SOAK_WINDOW, limit_c=LIMIT_C,
        sweep=sweep, selected=pick and pick["name"], soak=soak,
        soak_passes=[eligible(s) for s in soak], skipped=[c for c in log["configs"] if not c.get("ran")]),
        indent=1)+"\n")
