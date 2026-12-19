#!/usr/bin/env python3
"""First sitting: stateless writing or fixed-information routing, never tool access."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time

from packets import HERE, packet
from slates import GOALS, SLATES

MODELS = {"S": dict(providerID="openai", id="gpt-6.2-sol", variant="medium"),
          "L": dict(providerID="openai", id="gpt-6.3-astra", variant="medium"),
          "D": dict(providerID="opencode", id="jev-1.13-free"),
          "G2": dict(providerID="openrouter", id="google/gemini-decision-2")}
PICK = "Choose one untried probe with the best chance of a feasible improvement including one follow-up per plan. Two probes total. STOP to nominate early."
NOMINATE = "Nominate one probed option worth implementing next given the evidence, or STOP to keep the incumbent. Do not nominate a refuted plan."


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def save(path, data):
    with path.open("x") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def start(dst, note, inputs):
    dst.mkdir(parents=True, exist_ok=False)
    sources = {p.name: sha(p.read_text()) for p in sorted(HERE.glob("*.py"))}
    save(dst/"manifest.json", dict(started=datetime.now(timezone.utc).isoformat(),
                                  note=note, files=sources, models=MODELS, inputs=inputs,
                                  client=subprocess.check_output(["opencode", "--version"], text=True).strip()))


def generate(arm, text, choices=None, instruction=""):
    """One-shot requests only. No agent, prior messages, hidden context or code execution."""
    body = dict(model=MODELS[arm])
    if arm in ("D", "G2"):
        method = "decisions"
        body.update(input=[dict(type="text", text=text)],
                    questions=[dict(name="pick", type="choice", instructions=instruction,
                                    choices=[dict(value=i) for i in choices])])
    else:
        method = "text"
        if choices:
            text += "\n" + instruction + "\nReturn only one of: " + ", ".join(choices)
        body.update(prompt=text)
    request = json.dumps(body, ensure_ascii=False)
    log = dict(arm=arm, request_sha=sha(request), input_bytes=len(request.encode()),
               started=datetime.now(timezone.utc).isoformat())
    t = time.monotonic()
    try:
        r = subprocess.run(["opencode", "api", "post", "/api/experimental/generate/" + method,
                            "--data", request], capture_output=True, text=True, timeout=180)
        if r.returncode:
            raise ValueError(f"client status {r.returncode}: {(r.stdout or r.stderr)[:240]}")
        data = json.loads(r.stdout)["data"]
        if method == "decisions":
            answer, = data["answers"]
            log.update(answer=answer, usd=data.get("cost"), tokens=data.get("tokens"))
            native = data.get("native", {}).get(body["model"]["providerID"], {})
            log.update(served=native.get("model"), provider=native.get("provider"))
            choice = answer["choice"]
        else:
            choice = data["text"].strip()
            log.update(usd=None, tokens=None)
        if not choice:
            raise ValueError("empty response")
        log["text"] = choice
    except subprocess.TimeoutExpired:
        log["error"] = "timeout"
    except (KeyError, ValueError) as e:
        log["error"] = str(e)
    log["seconds"] = round(time.monotonic()-t, 3)
    return log


def batch(dst, prompts, jobs, note):
    start(dst, note, {"prompts": {k: sha(v) for k, v in prompts.items()}, "jobs": jobs})
    for name, text in prompts.items():
        (dst/f"{name}.txt").write_text(text)

    def run(job):
        name, arm, key = job
        result = generate(arm, prompts[key])
        save(dst/f"{name}.json", result)
        print(name, result["seconds"], result.get("error", len(result.get("text", ""))), flush=True)
        return "error" not in result

    with ThreadPoolExecutor(max_workers=3) as pool:
        success = list(pool.map(run, jobs))
    if not all(success):
        raise SystemExit("Incomplete; retain logs. No automatic retries.")


def authors(dst, free):
    prompts = {f"{c}-{v}": packet(c, v) for c in "AB"
               for v in (["free"] if free else ["near", "uses"])}
    jobs = [(f"{key}-{arm}{i}", arm, key) for i in range(1 if free else 2)
            for key in prompts for arm in "SL"]
    batch(dst, prompts, jobs, "Free choice" if free else "Assigned objective; independent restarts")


# An inexpensive first-pass rule: prioritize the largest profiled region, or
# for plans minimize new work on the common path. Ties by fewer dependencies.
# Frozen before replay, not an automated cost model. Use only the public menu.
PRIOR = {"A-region": [1, 0, 2, 3], "B-region": [0, 3, 1, 2],
         "A-plan": [3, 0, 2, 1], "B-plan": [1, 3, 2, 0]}


def route(name, order, arm):
    # Neither order nor any other trial result is visible to the selector.
    ids = ["p7", "p3", "p1", "p9"]
    permutation = [(1, 3, 0, 2), (0, 2, 1, 3)][order]
    options = dict(zip(ids, permutation))
    items = SLATES[name]
    public = [GOALS[name[0]], "Possible " + name[2:] + " choices:"]
    public.extend(f"{k}: {items[i][0]}" for k, i in options.items())
    seen, calls = [], []
    for step in range(3):
        nominating = step == 2
        legal = [k for k in options if (k in seen) == nominating] + ["STOP"]
        state = "\n".join(public + [f"Probe {k}: {items[options[k]][1]}" for k in seen])
        question = NOMINATE if nominating else PICK
        response = generate(arm, state, legal, question)
        calls.append(dict(state=state, legal=legal, question=question, response=response))
        pick = response.get("text")
        if pick not in legal:
            return dict(calls=calls, status="error", seen=seen)
        if nominating:
            break
        if pick == "STOP":
            if not seen:
                break
            continue
        seen.append(pick)
    return dict(calls=calls, seen=[options[k] for k in seen],
                nominee=None if pick == "STOP" else options[pick], status="ok")


def routes(dst, arms):
    start(dst, "Desk probes; one location and one plan menu per historical case.",
          dict(slates=SLATES, goals=GOALS, prior=PRIOR, arms=arms))
    jobs = [(n, i, a) for i in range(2) for n in SLATES for a in arms]

    def run(job):
        n, i, a = job
        result = route(n, i, a)
        save(dst/f"{n}-{a}{i}.json", result)
        print(n, a, i, result["status"], result["seen"], result.get("nominee"), flush=True)
        return result["status"] == "ok"

    with ThreadPoolExecutor(max_workers=4) as pool:
        success = list(pool.map(run, jobs))
    if not all(success):
        raise SystemExit("Unusable choices; inspect logs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", choices=["free", "assigned", "routes", "gemini"])
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.trial in ("routes", "gemini"):
        routes(args.destination, ["G2"] if args.trial == "gemini" else ["D", "L"])
    else:
        authors(args.destination, args.trial == "free")
