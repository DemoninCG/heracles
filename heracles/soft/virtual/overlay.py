"""Replay every first scan from the old P6 native witness with a virtual origin."""
from collections import Counter
from unittest.mock import patch
import re

from forward import HERE, OUT, PLAYER, digest, guarded, ports, read, save
import first


def instrument(engine, original_instrument):
    # Preserve the P6 measurement counters and trace. Also compute the
    # projected answer on the pristine board, before any material edit.
    f = engine/"board.c"
    original = f.read_text()
    a = original.index("uint8_t find_lva(")
    b = original.index("int see_ge(", a)
    shadow = original[a:b].replace("find_lva(", "virtual_lva(uint8_t from, ")
    shadow, n = re.subn(r"occ\[([^]]+)\]", r"((\1) == from ? PC_EMPTY : occ[\1])", shadow)
    assert n == 6
    original_instrument(engine)
    text = f.read_text()
    at = text.index("static int observe_first(")
    text = text[:at]+shadow+text[at:]
    check = """    uint8_t vpt = 7;
    uint8_t virtual_sq = virtual_lva(from, occ, b, to, opponent, &vpt);
    if (virtual_sq != next || vpt != occ_pt) abort();
"""
    assert text.count("    occ[from] = original;\n") == 1
    f.write_text(text.replace("    occ[from] = original;\n", "    occ[from] = original;\n"+check))


def run():
    ref = read(ports.stage, "first")
    assert digest(first.HERE/"first.py") == ref["source"]
    # P8's native aliases leave the baseline C program intact. The P6
    # observer is wired to that exact program, not the register wrappers.
    prior = first.instrument
    def wrap(engine):
        instrument(engine, prior)
    with patch.multiple(first, OUT=OUT, instrument=wrap):
        r = first.measure(PLAYER)
    assert r["suites"] == ref["suites"]
    sums = sum((Counter(row) for sites in r["suites"].values() for row in sites), Counter())
    assert (sums["scans"], sums["unseen_xray"], sums["different_lva"]) == (733979, 1409, 306)
    print(sums, flush=True)
    save(OUT/"native.json", dict(r, input=ports.stage.HASH, virtual=digest(HERE/"overlay.py")))


if __name__ == "__main__":
    guarded()
    OUT.mkdir(exist_ok=True)
    run()
