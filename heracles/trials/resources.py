#!/usr/bin/env python3
"""Measure the booted System 6 application zone and observed stack writes."""
import argparse
import json

from reference import OUT, HeraclesMacWorker, positions


def audit(name):
    w = HeraclesMacWorker(str(OUT / name / "mac.dsk"))
    def word(addr):
        return int.from_bytes(w._peek_bytes(addr, 4), "big")
    try:
        assert w.tt_bytes == (2048 if name == "S" else 1536)*1024
        # Low-memory globals ApplZone, ApplLimit and CurStackBase.
        zone, limit, top = word(0x118), word(0x130), word(0x908)
        assert zone < word(zone) <= limit < top < 4*1024*1024
        def stack():
            return b"".join(w._peek_bytes(addr, min(4096, top-addr))
                            for addr in range(limit, top, 4096))
        def free_bytes():
            return word(zone+12)  # Zone.zcbFree
        w.new_game()
        before = stack()
        slack = len(before)
        heap = free_bytes()
        max_depth = 0
        for fen in positions()[:32]:
            w.set_fen(fen)
            result = w.search(0, 0, max_nodes=102400)
            max_depth = max(max_depth, result["depth"])
            heap = min(heap, free_bytes())
            after = stack()
            slack = next((i for i in range(slack) if before[i] != after[i]), slack)
        assert heap > 192*1024 and slack > 0
        info = dict(tt=w.tt_bytes, min_heap_free=heap, stack=top-limit,
                    deepest_changed_byte=top-limit-slack, slack=slack, depth=max_depth)
        print(name, info)
        (OUT / name / "resources.json").write_text(json.dumps(info))
    finally:
        w.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("builds", nargs="+")
    for build in ap.parse_args().builds:
        audit(build)
