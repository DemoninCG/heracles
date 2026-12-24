"""Freeze one I1 player after all planned screens, then enforce the R3 gate."""
import json
import math

from lab import BOOK, OUT, REV, digest, guarded
from evidence import DEST, load, save, snapshot
from v34.bench import bench
from v34.clock import price
from v34.verify import verify

DIR = OUT/"I1"
EVALUATORS = ("refresh", "older", "taper", "big10", "scale", "pst", "blend")
CORRECTIONS = ("np", "exactq", "main")
SEARCH = ("CONTH", "SE")


def pin(file, data):
    path = DIR/file
    if not path.exists():
        path.write_text(json.dumps(data, indent=2)+"\n")
    assert load(path) == data, path


def cost(name):
    return 141*math.log2(price(name)/price("base"))


def choices(rows):
    # Compare individual effects only: the fresh match prices the package.
    wins = {k: r["elo"]-r["price"] for k, r in rows.items() if r["qualified"]}
    if not wins:
        return []
    if "tuned" in wins and wins["tuned"] > max((v for k, v in wins.items() if k != "tuned"), default=0):
        return ["tuned"]
    keep = [k for k in SEARCH if k in wins]
    for group in (EVALUATORS, CORRECTIONS):
        best = max((k for k in group if k in wins), key=wins.get, default=None)
        if best:
            keep.append(best)
    if "q32" in wins:
        clash = next((k for k in ("np", "exactq") if k in keep), None)
        if not clash or wins["q32"] > wins[clash]:
            if clash:
                keep.remove(clash)
                if "main" in wins:
                    keep.append("main")
            keep.append("q32")
    return keep


def fixed_result(tag):
    host = load(OUT/tag/"result.json")
    assert host["ledger"] == digest(OUT/tag/"pairs.jsonl") == load(DEST/(tag+".json"))["ledger"]
    assert host["nodes"] == 98304 and host["base"] == "base" and host["book"] == digest(BOOK)
    assert host["pairs"] == (384 if tag == "Q2" else 512)
    assert all(digest(OUT/k/"uci") == v for k, v in host["engines"].items())
    name = host["test"]
    row = dict(stage=tag, elo=host["elo"], ci95=host["ci95"], ledger=host["ledger"],
               qualified=False, price=None)
    if host["ci95"][0] > 0:
        build = name if (OUT/name/"mac.dsk").exists() else name+"-mac"
        if not (OUT/build/"jit.json").exists():
            bench(build)
        assert digest(OUT/build/"uci") == host["engines"][name]
        row.update(build=build, price=round(cost(build), 2), qualified=host["elo"] > cost(build))
    return name, row


def nominate(deep):
    guarded()
    DIR.mkdir(exist_ok=True)
    f3 = load(DEST/"F3.json")
    prices = load(DEST/"prices.json")
    assert f3["ledger"] == digest(OUT/"F3/games.jsonl")
    assert f3["plan"]["parent"] == 4 and set(prices) <= set(SEARCH)
    t1 = load(DEST/"T1.json")
    assert t1 == load(OUT/"T1/result.json")
    tags = ["Q2", *deep] + (["D-tuned"] if t1["eligible"] else [])
    rows = dict(fixed_result(tag) for tag in tags)
    for key, p in prices.items():
        assert p["uci"] == digest(OUT/p["gate"]/"uci")
        assert p["switchboard"] == f3["plan"]["engine_sha256"]
        assert p["identical"] and p["price"] == round(cost(p["gate"]), 2)
        rows[key] = dict(stage="F3", elo=p["elo"], ci95=f3["effects"][key]["ci95"],
                         ledger=f3["ledger"], qualified=p["qualified"], price=p["price"], build=p["gate"])
    keep = choices(rows)
    recipe = dict(revision=REV, components=keep, screens=rows)
    pin("recipe.json", recipe)
    player = None
    if len(keep) == 1:
        player = rows[keep[0]]["build"]
    elif keep and set(keep) <= set(SEARCH):
        combined = load(DEST/"combined.json")
        assert all(r["identical"] and r["switches"] == keep and r["uci"] == digest(OUT/r["gate"]/"uci")
                   and r["price"] == round(cost(r["gate"]), 2) for r in combined)
        player = min(combined, key=lambda r: r["price"])["gate"]
    elif keep:
        from v34.port import joint_gate
        player = "integrated"
        if not (OUT/player/"jit.json").exists():
            bench(player)
        save("integrated", joint_gate(OUT/player/"uci", keep))
    snapshot("guest")
    choice = dict(**recipe, player=player)
    if player:
        guest = load(DEST/"guest.json")[player]
        choice.update(uci=guest["uci"], disk=guest["jit"]["disk"], cost=cost(player),
                      application=guest["jit"]["application"])
    pin("choice.json", choice)
    save("choice", choice)
    if player:
        from v34.package import archive
        archive(player)
    print("I1:", keep, player, "cost:", choice.get("cost"), flush=True)
    return player


def ready():
    guarded()
    choice = load(DIR/"choice.json")
    assert choice == load(DEST/"choice.json")
    name = choice["player"]
    if not name:
        return False
    snapshot("I1")
    r = load(DEST/"I1.json")
    assert choice["disk"] == digest(OUT/name/"mac.dsk") and choice["cost"] == cost(name)
    if not r["passed"]:
        print("I1 did not clear both gates. No R3.", flush=True)
        return False
    if not (OUT/name/"verify.json").exists():
        verify(name)
    if not (OUT/name/"stack.json").exists():
        from v34.stack import inspect
        inspect(name)
    snapshot("guest")
    return True
