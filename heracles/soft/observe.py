"""Collect a sufficient statistic per opening for the whole Q grammar."""
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

import numpy as np

from player import HERE, LAB, OUT, V34, compile_host, digest, edit, guarded, load, raw_channel, restore, save


def collect(tmp):
    from common import BOOK, book
    prior = V34/"evidence"
    data = prior/"warm.json.gz"
    assert digest(data) == load(prior/"parent_audit.json")["warm_source"]
    assert digest(BOOK) == load(prior/"Q2.json")["book"]
    games = json.loads(gzip.decompress(data.read_bytes()))
    assert [g["line"] for g in games] == list(range(18000, 18064))
    src = restore(tmp)
    probe = tmp/"probe.c"
    shutil.copy(LAB/"trials/probe.c", probe)
    compile_host(src, tmp/"clean", probe)
    raw_channel(src)
    h = src/"engine/quiet.h"
    shutil.copy(HERE/"observe.h", h.parent)
    edit(h, "static inline Score quiet_stand", '#include "observe.h"\nstatic inline Score quiet_stand')
    edit(h, "if (score >= beta + Q_MARGIN) return beta;",
         "return observe_bound(b, beta, -raw_parent[ply-1], score);")
    edit(probe, "search_go(&b, &lim, &res);", """memset(visits, 0, sizeof visits);
        search_go(&b, &lim, &res);
        if (fwrite(visits, sizeof visits, 1, stderr) != 1) return 7;""")
    compile_host(src, tmp/"observed", probe)
    commands = []
    for game, fen in zip(games, book(18000, 18064), strict=True):
        assert len(game["moves"]) == 12
        for side in (0, 1):
            commands.append("!"+fen)
            for i, move in enumerate(game["moves"]):
                if i % 2 == side:
                    commands.append("?")
                commands.append("+"+move)
    payload = ("\n".join(commands)+"\n").encode()
    ref = sp.check_output([tmp/"clean", "98304"], input=payload)
    run = sp.run([tmp/"observed", "98304"], input=payload, capture_output=True, check=True)
    assert run.stdout == ref and len(ref.splitlines()) == 768
    rows = np.frombuffer(run.stderr, dtype=np.uint32).reshape(64, 2, 6, 26, 26, 3)
    warm = rows[:, :, 1:].sum(axis=(1, 2))
    assert warm.max() < 2**32
    counts = OUT/"visits.gz"
    counts.write_bytes(gzip.compress(warm.astype("<u4").tobytes(), mtime=0))
    rec = dict(inputs=digest(data), book=digest(BOOK), counts=digest(counts),
               probe=digest(tmp/"clean"), observer=digest(tmp/"observed"),
               trace=hashlib.sha256(ref).hexdigest(), searches=768, warm=640,
               visits=int(warm[..., 0].sum()))
    save(OUT/"observer.json", rec)
    print(rec)


if __name__ == "__main__":
    guarded()
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        collect(Path(tmp))
