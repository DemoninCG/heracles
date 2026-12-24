"""Bounded, restartable, no-port comparison. Only `send` requests inference."""
import hashlib
import json
import os
import signal
import subprocess as sp
import sys
import time

from arena import HASH, HERE, OUT, PLAYER, base, digest, folder, gates, init, load
from language import controls
from price_entry import request
import packets
from run_picker import hunk
from entry_witness import disprove


ATTEMPTS = OUT/"attempts"
LOCK = OUT/"protocol.json"
FILES = ("arena.py", "trace_entry.py", "plan.md", "language.py", "lower.py",
         "packets.py", "link.py", "price_entry.py", "probe.c", "round3.py", "advance.py", "entry_witness.py")
TASKS = ("R", "W")
PREFLIGHT = {"RA1": 47, "WA1": 44}
LIMIT = 180


def locked(path, data):
    if not path.exists():
        with path.open("x") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
    assert data == load(path), path


def charge(row, key):
    return PREFLIGHT.get(key, 0)+sum(row["seconds"].values())


def check_panel(panel, parent):
    assert panel["inputs"] == parent["inputs"] and panel["host"] == parent["host"]
    assert panel["build"]["uci"] == parent["build"]["uci"] and panel["build"]["bytes"] <= 157184
    assert panel["suites"].keys() == parent["suites"].keys()
    assert all(r == dict(parent["suites"][k], ticks=r["ticks"]) for k, r in panel["suites"].items())
    assert panel["ticks"] == sum(s["ticks"] for s in panel["suites"].values())


def controls_lock(task, parent):
    result = {}
    start = time.monotonic()
    menu = controls(task)
    generation = time.monotonic()-start
    for name, tree in menu.items():
        key = task+name
        start = time.monotonic()
        test = request(task, json.dumps(tree))
        proof = time.monotonic()-start
        assert test["proof"] == "unsat"
        path = folder(PLAYER, key)/"measured.json"
        trial = load(path)
        assert trial["trees"] == {task: tree}
        check_panel(trial["panel"], parent)
        assert charge(trial, key)+proof <= LIMIT
        result[key] = dict(tree=tree, measured=digest(path), generation=generation,
                           proof=proof, charge=charge(trial, key)+proof)
    return result


def sources():
    return {name: digest(HERE/name) for name in FILES}


def freeze():
    assert not LOCK.exists()
    trace = load(OUT/"trace.json")
    parent = base(PLAYER)[1]
    assert trace["panel"] == parent and trace["source"] == digest(HERE/"trace_entry.py")
    data = dict(parent=HASH, files=sources(), trace=digest(OUT/"trace.json"),
                faults=digest(OUT/"faults.json"), model=packets.MODEL, budget=LIMIT, preflight=PREFLIGHT,
                controls={t: controls_lock(t, parent) for t in TASKS},
                prompts={t: packets.packet(t, trace) for t in TASKS})
    ATTEMPTS.mkdir(exist_ok=True)
    locked(LOCK, data)
    print("Protocol", digest(LOCK), flush=True)


def verify():
    data = load(LOCK)
    assert data["parent"] == HASH and data["files"] == sources()
    assert data["trace"] == digest(OUT/"trace.json")
    assert data["faults"] == digest(OUT/"faults.json")
    for group in data["controls"].values():
        for key, row in group.items():
            assert row["measured"] == digest(folder(PLAYER, key)/"measured.json")
    return data


def brief(panel, parent):
    return dict(ticks=panel["ticks"], saved=parent["ticks"]-panel["ticks"],
                subset_saved={k: r["ticks"]-panel["suites"][k]["ticks"] for k, r in parent["suites"].items()},
                bytes=panel["build"]["bytes"], extra_bytes=panel["build"]["bytes"]-parent["build"]["bytes"],
                passes=gates.wins(panel, parent))


def diagnostic(row):
    result = {k: v for k, v in row["test"].items() if k != "tree"}
    result["previous"] = row["proposal"].get("raw", "")[:2400]
    if "error" in row:
        result["failure"] = row["error"]
    if "price" in row:
        result["whole_panel"] = row["price"]
    return result


def measure(task, key, test, text, timeout):
    locked(ATTEMPTS/(key+".input.json"), dict(test, raw=text))
    cmd = [sys.executable, "-B", HERE/"price_entry.py", "run", task, key]
    with (ATTEMPTS/(key+".log")).open("x") as log:
        worker = sp.Popen(cmd, stdout=log, stderr=sp.STDOUT, start_new_session=True)
        try:
            status = worker.wait(timeout=max(0, timeout))
        except sp.TimeoutExpired:
            os.killpg(worker.pid, signal.SIGKILL)
            worker.wait()
            return "checking timeout"
    if status:
        text = (ATTEMPTS/(key+".log")).read_text()
        if "entry signature mismatch" in text:
            return "production and diagnostic code differ"
        return "diagnostic, build or trace rejected"


def attempt(task, index, protocol, known, prior):
    key = task+"C"+str(index)
    prompt = packets.packet(task, load(OUT/"trace.json"), diagnostic(prior) if prior else None)
    assert prior or prompt == protocol["prompts"][task]
    path = ATTEMPTS/(key+".json")
    if path.exists():
        row = load(path)
        assert row["protocol"] == digest(LOCK) and row["prompt"] == prompt
        return row
    raw = ATTEMPTS/(key+".reply.json")
    if not raw.exists():
        # A missing reply after a started request is never silently retried.
        with (ATTEMPTS/(key+".prompt.txt")).open("x") as f:
            f.write(prompt)
        locked(raw, packets.send(prompt))
    proposal = load(raw)
    assert proposal["sha"] == hashlib.sha256(packets.body(prompt).encode()).hexdigest()
    row = dict(prompt=prompt, protocol=digest(LOCK), proposal=proposal)
    start = time.monotonic()
    if "error" in proposal or proposal["seconds"] > LIMIT:
        row.update(test=dict(proof="transport"), error="no response within budget")
    else:
        text = proposal["raw"]
        row["test"] = test = request(task, text)
        if test["proof"] == "sat":
            test["example"] = disprove(task, test["tree"], test["witness_u16"])
        row["proof_seconds"] = time.monotonic()-start
        if test["proof"] == "unsat":
            match = next((k for k, t in known.items() if test["tree"] == t), None)
            if match:
                row["reuse"] = match
            else:
                error = measure(task, key, test, text, LIMIT-row["proof_seconds"])
                if error:
                    row["error"] = error
            if "error" not in row:
                result = folder(PLAYER, match or key)/"measured.json"
                trial = load(result)
                assert trial["trees"] == {task: test["tree"]}
                parent = base(PLAYER)[1]
                check_panel(trial["panel"], parent)
                row.update(measured=digest(result), price=brief(trial["panel"], parent))
                if match:
                    row["reuse_seconds"] = charge(trial, match)
    row["check_seconds"] = time.monotonic()-start
    row["charge"] = row["check_seconds"]+row.get("reuse_seconds", 0)
    if row["charge"] > LIMIT:
        row["error"] = "checking budget exceeded"
    locked(path, row)
    print(key, proposal["seconds"], row["charge"], diagnostic(row), flush=True)
    return row


def decide(task, trials, parent):
    prices = {k: r["panel"] for k, r in trials.items()}
    for p in prices.values():
        check_panel(p, parent)
    rank = sorted((k for k, p in prices.items() if gates.wins(p, parent)),
                  key=lambda k: (prices[k]["ticks"], prices[k]["build"]["bytes"], k))
    best = {arm: next((k for k in rank if k[1] == arm), None) for arm in "ABC"}
    transfer = [k for k in rank if k == rank[0] or k in (best["A"], best["B"])]
    return dict(task=task, rank=rank, best=best, transfer=transfer,
                comparisons={k: {j: gates.wins(p, q) for j, q in prices.items()} for k, p in prices.items()})


def send(task):
    assert task in TASKS
    protocol = verify()
    known = {k: t["tree"] for k, t in protocol["controls"][task].items()}
    prior = None
    for i in (1, 2):
        prior = attempt(task, i, protocol, known, prior)
        if "measured" in prior and not ("error" in prior or "reuse" in prior):
            known[task+"C"+str(i)] = prior["test"]["tree"]
    assert protocol == verify()
    trials = {k: load(folder(PLAYER, k)/"measured.json") for k in known}
    decision = decide(task, trials, base(PLAYER)[1])
    decision.update(protocol=digest(LOCK), trees=known,
                    measurements={k: digest(folder(PLAYER, k)/"measured.json") for k in known},
                    hunks={k: hunk(folder(PLAYER, k)/"changes.patch") for k in known},
                    attempts=[digest(ATTEMPTS/(task+suffix+".json")) for suffix in ("C1", "C2")])
    locked(OUT/(task+"-choice.json"), decision)
    print(task, decision["rank"], "transfer", decision["transfer"], flush=True)


if __name__ == "__main__":
    init()
    if sys.argv[1:] == ["freeze"]:
        freeze()
    elif len(sys.argv) == 3 and sys.argv[1] == "send":
        send(sys.argv[2])
    else:
        raise SystemExit("usage: round3.py freeze | send R|W")
