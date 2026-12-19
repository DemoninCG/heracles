#!/usr/bin/env python3
"""Mailbox v2: compare callback and clock conventions on the same guest build."""
import argparse
from collections import Counter
import json
import struct
from pairs import Mac, PERIOD, limits, OUT
from reference import positions

CAUSES = ("depth", "forced", "book", "soft", "hard", "nodes", "abort", "mate")


def measure(mac, soft, hard, ui):
    w = mac.mac
    w._poke_bytes(w.mb_addr+0xc4, struct.pack(">I", int(ui)))
    start = mac.clock()
    result = w.search(soft, hard)
    debit = (mac.clock()-start) & 0xffffffff
    args = struct.unpack(">7I", w._peek_bytes(w.mb_addr+0xc8, 28))
    s, h, reason, chosen, last, completed, total = args
    assert (s, h) == (soft, hard) and result["ticks"] <= total <= debit
    assert result["nodes"] and CAUSES[reason] in ("soft","hard","mate","forced","depth")
    if CAUSES[reason] != "forced":
        assert completed <= result["nodes"]
        assert chosen == result["depth"] + int(last != result["move_raw"] and completed > 0)
    result.pop("wall_s")
    return dict(result, spent=debit, inside=total, chosen=chosen, reason=CAUSES[reason],
                completed=completed, soft=soft, hard=hard, last=last)


def run(arm, settle=False):
    mac = Mac(arm)
    mac.start([])
    data = {}
    try:
        w = mac.mac
        assert w._peek_bytes(w.mb_addr+8,4) == struct.pack(">I", 2)
        for name in ("app", "literal", "ui", "interrupt"):
            rows = []
            for fen in positions()[:32]:
                w.reset_snapshot()
                w.new_game()
                w.set_fen(fen)
                if settle:
                    w._cmd("RUN 120")  # Finish any pending startup/window update first.
                soft, hard = limits(433080 if name == "literal" else PERIOD, 5)
                if name == "interrupt":
                    soft, hard = 0, 1
                r = measure(mac, soft, hard, name == "ui")
                w.play_move(r["move"])
                rows.append(r)
            data[name] = rows
            print(name, "ticks", sum(r["spent"] for r in rows),
                  "nodes", sum(r["nodes"] for r in rows),
                  "different", sum(a["move"] != b["move"] for a,b in zip(data["app"],rows)),
                  "before d1", sum(r["depth"] == 0 for r in rows),
                  "max over", max(r["spent"]-r["hard"] for r in rows),
                  Counter(r["reason"] for r in rows))
    finally:
        mac.finish()
    path = OUT/arm/("timing-settled.json" if settle else "timing.json")
    path.write_text(json.dumps(data))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("arm", nargs="?", default="Timer")
    ap.add_argument("--settle", action="store_true")
    run(**vars(ap.parse_args()))
