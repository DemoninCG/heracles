"""L2: measure standalone alternatives, freeze one joint player."""
from pilot import OUT, PLAYER, base, folder, gates, init, load
from decide import FIRST, extra, hunk_hash, locked
from guest_lasso import run
from join import installer

ROLLBACK = ("shared", "open", "merged", "compact")


def size(signatures):
    return sum(v["size"] for v in signatures.values())


def select(rows, original):
    ref = base(PLAYER)[1]
    times = {key: rows[key]["panel"] for key in ROLLBACK}
    sizes = {key: size(rows[key]["check"]["signatures"])-size(original) for key in ROLLBACK}
    assert sizes["open"] > 100 and sizes["open"] <= 440
    passes = {key: gates.wins(t, ref) for key, t in times.items()}
    legal = [k for k in times if passes[k] and sizes[k] <= 100]
    def rank(k):
        return times[k]["ticks"], times[k]["build"]["bytes"]
    chosen = min(legal, key=rank)
    return dict(sizes=sizes, passes=passes, standalone=min(times, key=rank),
                compact_choice=chosen, vs_shared=gates.wins(times[chosen], times["shared"]),
                open_vs_shared=gates.wins(times["open"], times["shared"]))


def fallback(rows, original):
    # At most 436 bytes including tables. Prices are actual resources;
    # compare the linked routine sizes separately for the L2 code limit.
    ref = base(PLAYER)[1]
    eligible = {}
    for key in (*FIRST, "directed"):
        row = rows[key]["panel"]
        growth = row["build"]["bytes"]-ref["build"]["bytes"]
        eligible[key] = growth <= 436 and gates.wins(row, ref)
    chosen = min((k for k, ok in eligible.items() if ok),
                 key=lambda k: (rows[k]["panel"]["ticks"], rows[k]["panel"]["build"]["bytes"]))
    return dict(chosen=chosen, eligible=eligible, patch=rows[chosen]["panel"]["build"]["patch"],
                vs_alloc=gates.wins(rows[chosen]["panel"], rows["alloc"]["panel"]),
                code_growth=size(rows[chosen]["check"]["signatures"])-size(original))


def combine():
    initial = load(OUT/"decision.json")
    assert initial["chosen"] == "cold-opt"
    original = load(OUT/"traffic.json")["linked"]["routines"]
    assert load(folder(PLAYER, "cold-opt")/"cascade.json")["rows"] == [[1, 1, 1, 0], [1, 1, 0, 0]]
    l1 = fallback({k: load(folder(PLAYER, k)/"measured.json") for k in (*FIRST, "directed")}, original)
    parent = folder(PLAYER, l1["chosen"])
    assert l1["chosen"] == "repair"
    assert load(parent/"cascade.json")["rows"] == [[1, 1, 0, 0]]*2
    l1["hunks"] = hunk_hash((parent/"changes.patch").read_bytes())
    locked(OUT/"safe.json", l1)
    print(l1, flush=True)
    rows = {}
    truth = load(folder(PLAYER, "reg")/"regression.json")
    for key in ROLLBACK:
        assert (folder(PLAYER, key)/"measured.json").exists(), key
        rows[key] = run(PLAYER, key, installer(key))
        assert extra(PLAYER, key, rows[key]) == truth
    d = select(rows, original)
    locked(OUT/"rollback.json", d)
    print(d, flush=True)
    key = "joint-"+d["compact_choice"]
    trial = run(PLAYER, key, installer(key))
    assert extra(PLAYER, key, trial) == truth
    baseline = load(folder(PLAYER, l1["chosen"])/"screen.json")
    assert trial["advances"] and gates.wins(trial["panel"], baseline)
    decision = dict(chosen=key, patch=trial["panel"]["build"]["patch"],
                    hunks=hunk_hash((folder(PLAYER, key)/"changes.patch").read_bytes()),
                    parent=l1["patch"], increment=baseline["ticks"]-trial["panel"]["ticks"])
    locked(OUT/"joint.json", decision)
    print(decision, flush=True)


if __name__ == "__main__":
    init()
    combine()
