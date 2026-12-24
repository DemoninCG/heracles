"""Second join: compare composing a guard with repairing the caller's encoding."""
from disks import PANEL, inputs, panel_counts, screen
from player import OUT, PLAYER, WIDE, load, save
from push import propose
from qualify import qualify


def counts(arm):
    """Price avoided computations, including new writes on re-search."""
    folder = OUT/("dev-"+arm)
    reference = load(folder/"screen.json")["suites"]
    return panel_counts(folder/"heracles/engine", reference,
                        dict(eager="eager_count", deferred="deferred_count",
                             null="null_count", exclude="exclusion_count"))


def run():
    inputs()
    prior = load(OUT/"screen.json")
    assert prior["choice"] == "joint"
    base = prior["arms"]["joint"]
    report = propose()
    arms, seen = {}, {}
    for mode, plan in report["results"].items():
        name = "push-"+mode
        key = plan["root"], plan["real"], plan["guard"]
        if key not in seen:
            seen[key] = name
            arms[name] = screen(name)
        report["results"][mode]["measured"] = seen[key]
    choice = min(arms, key=lambda k: (arms[k]["ticks"], arms[k]["build"]["bytes"]))
    report["counts"] = counts(choice)
    winner = arms[choice]
    advances = (winner["ticks"]*1000 <= base["ticks"]*998 and
                all(winner["suites"][s]["ticks"] < base["suites"][s]["ticks"] for s in PANEL))
    print({k: v["ticks"] for k, v in arms.items()}, choice, advances, flush=True)
    save(OUT/"push.json", dict(**report, arms=arms, choice=choice, advances=advances))
    if advances:
        for player in (PLAYER, WIDE):
            qualify(player, choice)


if __name__ == "__main__":
    run()
