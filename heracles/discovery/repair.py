#!/usr/bin/env python3
"""D02. Branch from the very same first probe; only the next question differs."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import sys

from history import git
from round import generate, NOMINATE, PICK, save, start

DELTA = (" If one path is still viable, favor a different mechanism with a valuable "
         "follow-up. What would the best child achieve, even if its parent alone is "
         "costly? Check for an immediate contradiction before spending.")
REVISIONS = {"C": "c62c4173dfa6c530df557acd89507bac16b1f5ca",
             "D": "1f58064bd147a03f72bd9be60312280f5cfdb83a"}
GOAL = {
    "C": "Exact faster accumulator synchronization. Two sums per position, each mirrored "
         "by its own king's file half. Ordinary moves defer deltas; either king crossing "
         "d/e invalidates both sums. A cache hit can skip evaluation. Undo pops one slot.",
    "D": "Shrink a 35,700 byte read-only opening book on disk. Preserve every one of "
         "5,100 ordered (sorted u32 hash, u16 move, u8 metadata) records bit for bit, "
         "including duplicates. May expand in RAM at initialization.",
}
PLANS = {
    "C": [
        ("Keep one dirty bit, and patch king moves with just the king's source and destination rows.",
         "After white Kd1-e1 a stationary a2 pawn maps from a2 to h2. The patch leaves its old term.", "broken"),
        ("Unroll the two-view full refresh loop to reduce control traffic.",
         "There are 16 packed longs per piece per view. Straight-line expansion is possible; inspect compiler output before claiming savings.", "open"),
        ("On a late miss refresh only the current leaf. Mark preceding skipped slots clean using that same result.",
         "After an unevaluated pawn push the leaf sum includes its new square. Undo must expose the old square, not the leaf sum.", "broken"),
        ("Track invalidity per view. After a refresh, try reconstructing prior slots from inverse updates within each orientation.",
         "Kd1-e1 with 16 pieces: 32 row contributions become 16 plus a two-row delta in the unchanged view. Do not invert across a mirror boundary.", "witness"),
    ],
    "D": [
        ("Encode repeated hashes specially, then bit-code positive gaps. Next compress moves by a fixed dictionary.",
         "Rice k=19 plus repeat markers fits hashes in 12,112 bytes. 312 distinct moves need 9-bit indices + 624 bytes; 23,574 bytes total with raw metadata, before decoder code.", "witness"),
        ("Keep keys and metadata. Replace each move by one byte indexing all distinct moves.",
         "There are 312 distinct 16-bit moves and just 256 codes, without escapes.", "broken"),
        ("Store keys as consecutive unsigned three-byte deltas. Keep moves and metadata raw.",
         "Maximum gap is 8,837,604, below 2^24; 30,600 payload bytes. Need decoder size.", "open"),
        ("Keep full keys but pack moves into exactly two six-bit square numbers. Rebuild by restoring zero flag bits.",
         "1,897 moves have a nonzero flag in the 0x8888 mask. Zero restoration changes those records.", "broken"),
    ],
}


def desk():
    # Check data-dependent statements against the original arrays, not the later codec.
    header = git("show", REVISIONS["D"]+":heracles/engine/book_data.h").decode()
    arrays = {k: [int(n, 0) for n in re.findall(r"0x[\da-fA-F]+|\d+", v)]
              for k, v in re.findall(r"(BOOK_\w+)\[BOOK_COUNT\] = \{([^{}]+)\}", header)}
    h, m = arrays["BOOK_HASH"], arrays["BOOK_MOVE"]
    assert len(h) == len(m) == len(arrays["BOOK_META"]) == 5100
    gaps = [b-a for a, b in zip([0]+h, h)]
    assert min(gaps) == 0 and max(gaps) == 8837604
    assert sum(bool(v & 0x8888) for v in m) == 1897 and len(set(m)) == 312
    sizes = {k: (sum(1 if d == 0 else 2+k+(d >> k) for d in gaps)+7)//8 for k in range(12, 26)}
    assert sizes[19] == min(sizes.values()) == 12112
    assert sizes[19]+2*len(set(m))+(9*len(m)+7)//8+len(m) == 23574
    nnue = git("show", REVISIONS["C"]+":heracles/engine/nnue.c").decode()
    assert "nplist[WHITE][0] & 4u" in nnue and "nplist[BLACK][0] & 4u" in nnue
    assert "dirty == 1 && (ply - p) < 10" in nnue
    assert (3 & 4) == 0 and (4 & 4) and (0x10 ^ 7) == 0x17
    return sizes


def branch(case, order, model):
    plans = PLANS[case]
    ids = dict(zip(["p7", "p3", "p1", "p9"], ((1, 3, 0, 2), (0, 2, 1, 3))[order]))
    menu = [GOAL[case], "Possible plan choices:"]+[f"{k}: {plans[i][0]}" for k, i in ids.items()]

    def ask(seen, question, final=False):
        state = "\n".join(menu+[f"Probe {k}: {plans[ids[k]][1]}" for k in seen])
        legal = [k for k in ids if (k in seen) == final]+["STOP"]
        response = generate(model, state, legal, question)
        return dict(state=state, legal=legal, question=question, response=response)

    first = ask([], PICK)
    record = dict(ids=ids, first=first)
    a = first["response"].get("text")
    if a not in ids:
        return record
    for arm in (["D", "D+"] if order == 0 else ["D+", "D"]):
        second = ask([a], PICK+(DELTA if arm == "D+" else ""))
        record[arm] = dict(second=second)
        b = second["response"].get("text")
        if b not in second["legal"]:
            continue
        paid = [a] if b == "STOP" else [a, b]
        final = ask(paid, NOMINATE, True)
        record[arm].update(final=final)
        c = final["response"].get("text")
        if c in final["legal"]:
            record[arm].update(seen=[ids[k] for k in paid], nominee=ids.get(c))
    return record


def run(dst, model):
    start(dst, "D02. See pilot/repair.md", dict(revisions=REVISIONS, goals=GOAL, plans=PLANS,
                                               intervention=DELTA, rice_bytes=desk(), model=model))
    def job(pair):
        case, order = pair
        data = branch(case, order, model)
        save(dst/f"{case}{order}.json", data)
        for arm in ("D", "D+"):
            row = data.get(arm, {})
            print(case, order, arm, row.get("seen"), "->", row.get("nominee"), flush=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(job, [(c, o) for o in range(2) for c in "CD"]))


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "D")
