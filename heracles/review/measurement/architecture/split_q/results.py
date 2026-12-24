"""Recompute the guest comparisons from the archived runs (standard library)."""
import math

from observe import HERE, LAB, TIMED, player

DATA = HERE/"guest"
SPEC = player.load(player.DATA/"engine.json")


def report():
    check = player.load(DATA/"check.json")
    assert len(check["fens"]) == 4
    rates = {}
    traces = {}
    ref = player.load(LAB/"soft/next/evidence/W64_s2-unroll-p1-joined.json")["jit"]
    plan = player.digest(HERE/"plan.md")
    for arm in ("wide", "tagged", "read", "split", "witness"):
        rec = player.load(DATA/(arm+".json"))
        jit, memory = rec["jit"], check["arms"][arm]
        assert jit["disk"] == memory["disk"] and rec["plan"] == plan
        assert rec["resource"] + jit["free"] <= 157184
        assert jit["tt_bytes"] == 2097152 and jit["flags"] == player.FLAGS
        assert all(jit[k] == ref[k] for k in ("rom", "maxplus"))
        assert all(rec["sources"][p] == SPEC["sources"][p] for p in (
            "heracles/engine/book_data.h", "heracles/mac/main_mac.c", "heracles/engine/board.c"))
        assert len(memory["writes"]) == len(check["fens"])
        for c in memory["writes"]:
            assert c["fast"] and c["slow"] == ([] if arm in ("split", "witness") else c["fast"])
        suites = jit["suites"]
        assert sum(r["searches"] for r in suites.values()) == 299
        if arm == "witness":
            live = player.load(LAB/"soft/next/evidence"/(player.NAME+".json"))
            assert memory["tables"] == live["guest_tables"]
            assert rec["sources"]["heracles/engine/nnue_data_v33.h"] == live["sources"]["heracles/engine/nnue_data_v33.h"]
            assert live["jit"]["disk"] == player.ORIGINAL
            continue
        assert memory["tables"] == check["arms"]["wide"]["tables"]
        assert rec["mac_flags"] == player.FLAGS
        if arm == "tagged":
            traces = suites
        expected = ref["suites"] if arm == "wide" else traces
        assert suites.keys() == expected.keys()
        for s in suites:
            assert all(suites[s][k] == expected[s][k] for k in ("trace", "nodes", "searches"))
        total = {k: sum(suites[s][k] for s in TIMED) for k in ("nodes", "ticks", "searches")}
        assert rec["timed"] == total and total["searches"] == 248
        rates[arm] = total["nodes"] / total["ticks"]
        print(arm, [suites[s]["ticks"] for s in TIMED], total, f"{60*rates[arm]:.2f} counts/s")
    for a, b in (("tagged", "wide"), ("read", "tagged"), ("split", "read"),
                 ("split", "tagged"), ("read", "wide"), ("split", "wide")):
        speed = rates[a] / rates[b]
        print(f"{a} vs {b}: {100*(speed-1):+.3f}% throughput, "
              f"{100*(1/speed-1):+.3f}% time/count, {141*math.log2(speed):+.2f} speed credit")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    report()
