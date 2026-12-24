"""Check public starts against the earlier TWIC exclusions and the N1 samples."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path

import chess

from lab import BOOK, OUT, book, digest, guarded
from decks import key

PANELS = {
    "heracles-exact/heracles/exact32/evidence/openings.json":
        "d22d2c1e357ccb904d36e02730d44a3e93dd2817d728ecd6cad57321d9f16895",
    "heracles-approx/heracles/approx/wave/families.json.gz":
        "1b7249d4c2c2c1a154c222bfd431616c7a75781ae083f7c49d688bc331d89cae",
}


def audit():
    guarded()
    excluded = set()
    for name, sha in PANELS.items():
        path = Path("/home/corban")/name
        assert digest(path) == sha
        data = path.read_bytes()
        source = json.loads(gzip.decompress(data) if name.endswith(".gz") else data)
        excluded.update(k for r in source["rows"] for k in r["keys"])
    assert len(excluded) == 4416

    fens = book(0, 34700)
    assert digest(BOOK) == json.loads((OUT/"gate.json").read_text())["book"]
    # Same exclusion key as X01. This ignores rights, EP and clocks and
    # identifies file reflections and colour-reversed rank reflections.
    keys = [key(chess.Board(f)) for f in fens]
    report = dict(book=digest(BOOK), panels=PANELS, excluded=len(excluded),
                  unique=len(set(keys)), overlap=len(set(keys) & excluded))
    starts = {}
    for tag, lo, hi in (("development", 9000, 18500), ("I1", 18500, 19268), ("C1", 26000, 26768),
                        ("Mac-earlier", 27000, 28000), ("R3", 28000, 28256), ("Mac-later", 28256, 34700)):
        sample = fens[lo:hi]
        assert all(f.split()[1] == "w" and f.split()[-1] == "9" for f in sample)
        assert not excluded.intersection(keys[lo:hi]) and len(set(keys[lo:hi])) == hi-lo
        excluded.update(keys[lo:hi])
        report[tag] = dict(lines=[lo, hi], sha256=hashlib.sha256("\n".join(sample).encode()).hexdigest())
        for f in sample:
            board = f.split()[0]
            for b in (board, "/".join(r[::-1] for r in board.split("/"))):
                starts[(b, "w")] = tag
                starts[("/".join(b.swapcase().split("/")[::-1]), "b")] = tag

    # Check only original starts. Neither a common ancestor nor a later
    # transposition can be ruled out from the public book's FENs.
    report["samples"] = {}
    data = OUT/"N1"
    pins = json.loads((data/"sample.json").read_text())["hashes"]
    labels = json.loads((data/"labels.json").read_text())
    for group in ("warm", "check", "common", "old", "prior"):
        path = data/(group+".epd")
        assert digest(path) == (labels[group] if group in labels else pins[path.name])
        with path.open() as rows:
            hits = Counter(starts.get(tuple(s.split(maxsplit=2)[:2])) for s in rows)
        report["samples"][group] = dict(rows=hits.total(), matches={k: v for k, v in hits.items() if k})
    print(report)
    (OUT/"openings.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    audit()
