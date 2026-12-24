"""Audit repeated starts under the release's exclusion key, not a game result."""
import hashlib

import chess

from wide import HERE, V34, digest, guarded, lab, load, save
from decks import key
from matches import DECKS
from tournament import EXTENSION, LO, HI, WIDE_LO, WIDE_HI


def audit():
    guarded()
    fens = lab.book(0, 34700)
    prior = load(V34/"openings.json")
    assert digest(lab.BOOK) == prior["book"] and prior["overlap"] == 0
    ranges = {k: (lo, hi) for k, (_, lo, hi) in DECKS.items()}
    ranges.update(clock=(LO, HI), wider=(WIDE_LO, WIDE_HI), R3=prior["R3"]["lines"],
                  W1=(10000, 16000), extension=EXTENSION)
    report = dict(book=prior["book"], decks={})
    keys = {}
    for k, (lo, hi) in ranges.items():
        sample = fens[lo:hi]
        assert all(f.split()[1] == "w" and f.split()[-1] == "9" for f in sample)
        current = set(key(chess.Board(f)) for f in sample)
        shared = {name: len(current & group) for name, group in keys.items() if current & group}
        report["decks"][k] = dict(lines=[lo, hi], unique=len(current), shared=shared,
                                  sha256=hashlib.sha256("\n".join(sample).encode()).hexdigest())
        keys[k] = current
    print(report, flush=True)
    assert not any(v["shared"] for v in report["decks"].values())
    assert all(len(keys[k]) == hi-lo for k, (lo, hi) in ranges.items())
    assert report["decks"]["R3"]["sha256"] == prior["R3"]["sha256"]
    (HERE/"evidence").mkdir(exist_ok=True)
    save(HERE/"evidence/panels.json", report)


if __name__ == "__main__":
    audit()
