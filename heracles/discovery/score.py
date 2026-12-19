#!/usr/bin/env python3
"""Replay fixed-information choices, independently account for the two controls."""
from collections import Counter
from itertools import permutations
import json
from pathlib import Path
from statistics import median
import sys

from round import NOMINATE, PICK, sha


def load(path):
    return json.loads(path.read_text())


def metrics(items, seen, nominee):
    def label(i):
        return "pass" if i is None else items[i][2]
    return Counter(first=int(label(seen[0] if seen else None) == "witness"),
                   found=int(any(label(i) == "witness" for i in seen)),
                   **{label(nominee): 1}, probes=len(seen), runs=1)


def replay(data, goal, name, items, order):
    assert data["status"] == "ok"
    mapping = dict(zip(("p7", "p3", "p1", "p9"), ((1, 3, 0, 2), (0, 2, 1, 3))[order]))
    state = [goal, "Possible "+name[2:]+" choices:"]
    state += [f"{key}: {items[i][0]}" for key, i in mapping.items()]
    seen = []
    for i, event in enumerate(data["calls"]):
        assert i < 3 and event["state"] == "\n".join(state)
        assert event["question"] == (PICK if i < 2 else NOMINATE)
        assert event["legal"] == [k for k, v in mapping.items() if (v in seen) == (i == 2)] + ["STOP"]
        pick = event["response"]["text"]
        assert pick in event["legal"]
        if i < 2 and pick != "STOP":
            seen.append(mapping[pick])
            state.append(f"Probe {pick}: {items[mapping[pick]][1]}")
    assert (i == 2 or (i == 0 and pick == "STOP")) and data["seen"] == seen
    assert data["nominee"] == mapping.get(pick)
    return metrics(items, seen, data["nominee"])


def routes(dst):
    config = load(dst/"manifest.json")["inputs"]
    for arm in ["uniform", "H", *config.get("arms", ["D", "L"])]:
        total, calls, flips = Counter(), [], 0
        for name, items in config["slates"].items():
            if arm not in ("uniform", "H"):
                nominees = []
                for order in range(2):
                    data = load(dst/f"{name}-{arm}{order}.json")
                    total.update(replay(data, config["goals"][name[0]], name, items, order))
                    calls += [r["response"] for r in data["calls"]]
                    nominees.append(data["nominee"])
                    print(arm, name, order, data["seen"], "->", data["nominee"])
                flips += int(nominees[0] != nominees[1])
            else:
                draws = (permutations(range(len(items)), 2) if arm == "uniform"
                         else [config["prior"][name][:2]])
                for draw in draws:
                    pick = next((i for i in draw if items[i][2] != "broken"), None)
                    total.update(metrics(items, draw, pick))
        print(arm, dict(total))
        if calls:
            print(" flips", flips, "calls", len(calls), "median s", median(r["seconds"] for r in calls),
                  "sum s", round(sum(r["seconds"] for r in calls), 3))
            if all(r["tokens"] for r in calls):
                print(" tokens", {k: sum(r["tokens"][k] for r in calls) for k in ("input", "output")},
                      "USD", sum(r["usd"] for r in calls))


def batch(dst):
    config = load(dst/"manifest.json")
    counts = Counter()
    for name, arm, key in config["inputs"]["jobs"]:
        text = (dst/f"{key}.txt").read_text()
        assert sha(text) == config["inputs"]["prompts"][key]
        log = load(dst/f"{name}.json")
        body = dict(model=config["models"][arm], prompt=text)
        assert sha(json.dumps(body, ensure_ascii=False)) == log["request_sha"]
        counts.update(calls=1, seconds=log["seconds"], input_bytes=log["input_bytes"],
                      errors=int("error" in log), words=len(log.get("text", "").split()))
    print(dst.name, dict(counts))


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        dst = Path(arg)
        (routes if "slates" in load(dst/"manifest.json")["inputs"] else batch)(dst)
