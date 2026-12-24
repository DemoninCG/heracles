"""Machine proof, scalar interpreter check, table inversion and player gates."""
from contextlib import closing
import hashlib
import sys
import time
from unittest.mock import patch

from lab_tiles import (HERE, OUT, PLAYER, WIDE, arm, base, capacity, checks, digest, edit, folder,
                       gates, init, installer, lab, load, match, save, shape)
from player import control
import numpy as np
import read_proof


def inverse(raw, plan):
    """Check the borrow-corrected weights, every LUT slot and the complete logical hash."""
    width = len(plan["scales"])
    start = 2*width*769
    assert len(raw) == start+16*width*128*2+16
    x = np.frombuffer(raw, "<i2", 769*width).reshape(-1, width).astype(np.int32)
    x[:, 1::2] += x[:, ::2] < 0
    scales = np.array(plan["scales"], dtype=np.int32)
    assert (x % scales == 0).all()
    x = x//scales*4
    assert np.abs(x).max() <= 32764
    words = x[:, ::2]+65536*x[:, 1::2]
    lanes = plan["stride"]//2
    table = np.frombuffer(raw, "<i2", 16*width*128, start).reshape(16, width//lanes, 128, lanes)
    assert not table[:, :, 0, :].any()
    original = table.transpose(0, 1, 3, 2).reshape(16, width//2, 2, 128).transpose(0, 1, 3, 2)
    return words.astype("<i4").tobytes()+original.tobytes()+raw[-16:]


def inspect(player, key, plan):
    d = folder(player, key)
    ref = base(player)[0]
    net = control(player)["net"]
    net["header"] = digest(d/"heracles/engine/nnue_data_v33.h")
    assert net["header"] == lab.rematched(player)["header"]
    raw, screen = gates.plus.guest_tables(d, edge_bank=bool(net["bank"]["bytes"]))
    assert screen == ref["screen"]
    orig = inverse(raw, plan)
    assert hashlib.sha256(orig).hexdigest() == ref["guest_tables"]
    assert (raw == orig) == (plan["stride"] == 4)
    save(d/"net.json", net)
    with patch.object(gates.plus.bank, "OUT", OUT):
        gates.plus.bank.inspect(d.name)
    bank = load(d/"bank.json")
    assert bank == dict(ref["bank"], disk=digest(d/"mac.dsk"), deltas=bank["deltas"])
    if player == PLAYER:
        assert (bank["deltas"] == ref["bank"]["deltas"]) == (plan["mode"] != "mixed")
    runtime = checks.installed_state(d, True)
    assert runtime == ref["runtime"]
    return dict(bytes=len(raw), tables=hashlib.sha256(raw).hexdigest(), normalized=ref["guest_tables"],
                screen=screen, bank=bank, runtime=runtime)


def oracle(player, key, plan, images):
    def transform(src):
        installer(player, key)(src)
        checks.test_disk(src, "views")
        s = src/"engine/search.c"
        template = (checks.HERE/"views.c").read_text()
        start, end = template.index("static int slow_score"), template.index("static unsigned visits")
        replacement = (HERE/"oracle.c").read_text()
        if plan["mode"] == "flat":
            replacement = "static const uint8_t p4_eight[NNUE_H] = {0};\n"+replacement
        edit(s, template[start:end], replacement+"\n")
        edit(s, "    visits = ordinary = crossings = others = 0;",
             "    if (!depth) return p4_artificial();\n    visits = ordinary = crossings = others = 0;")
    name = key+"-test"
    build = lab.build(player, arm(name), transform)
    d = folder(player, name)
    assert read_proof.check(d, plan) == images
    cache = d/"oracle.json"
    sources = [digest(HERE/"oracle.c"), digest(checks.HERE/"views.c")]
    if cache.exists():
        record = load(cache)
        assert record["build"] == build and record["sources"] == sources
        return record
    cases = {}
    with closing(lab.bench.guest.HeraclesMacWorker(str(d/"mac.dsk"), core="interp")) as w:
        n, _, _ = w.perft(0)
        assert n == 800, n
        for fen in checks.CASES:
            w.set_fen(fen)
            ok, _, _ = w.perft(2)
            cases[fen] = [ok & 4095, (ok >> 12) & 511, ok >> 21]
            assert ok and cases[fen] == load(checks.HERE/"evidence/views.json")["cases"][fen], (fen, cases[fen])
    result = dict(build=build, sources=sources, cases=cases, artificial=n)
    save(cache, result)
    print(player, key, "interpreter", n, list(map(sum, zip(*cases.values()))), flush=True)
    return result


def panel(player, key):
    start = time.monotonic()
    d = folder(player, key)
    mode = key.split("-")[-1]
    design = load(OUT/(player+"-design.json"))
    plan = design["choices"][mode]
    cap = d/"capacity.json"
    if not cap.exists():
        capacity(player, key)
    disk = load(cap)
    assert disk["production"]["disk"] == digest(d/"mac.dsk")
    images = read_proof.check(d, plan)
    print(key, "linked paths", {k: v["paths"] for k, v in images.items()}, flush=True)
    data = inspect(player, key, plan)
    test = oracle(player, key, plan, images)
    row = lab.screen(player, arm(key), installer(player, key))
    match(row, base(player)[1])
    info = dict(key=key, panel=row, capacity=disk, oracle=test, images=images, data=data,
                passes=gates.wins(row, base(player)[1]))
    path = d/"report.json"
    if not path.exists():
        save(path, dict(info, wall=time.monotonic()-start))
    saved = load(path)
    assert saved == dict(info, wall=saved["wall"])
    return saved


def freeze():
    rows = {k: panel(PLAYER, k) for k in ("late", "mixed")}
    order = sorted([k for k in rows if rows[k]["passes"]],
                   key=lambda k: (rows[k]["panel"]["ticks"], rows[k]["panel"]["build"]["bytes"], k))
    assert order
    a, b = (r["panel"] for r in rows.values())
    choice = dict(order=order, winner=order[0], incremental=gates.wins(b, a),
                  panels={k: digest(folder(PLAYER, k)/"report.json") for k in rows},
                  designs={p: digest(OUT/(p+"-design.json")) for p in (PLAYER, WIDE)},
                  files={k: digest(HERE/k) for k in ("plan.md", "shape.py", "ranges.py", "oracle.c")})
    path = OUT/"choice.json"
    if not path.exists():
        save(path, choice)
    assert load(path) == choice
    print("Choice", choice, flush=True)


def choice():
    r = load(OUT/"choice.json")
    assert all(digest(HERE/k) == v for k, v in r["files"].items())
    assert all(digest(folder(PLAYER, k)/"report.json") == v for k, v in r["panels"].items())
    assert all(digest(OUT/(p+"-design.json")) == v for p, v in r["designs"].items())
    return r


if __name__ == "__main__":
    init()
    if sys.argv[1:] == ["select"]:
        freeze()
    elif sys.argv[1:] in (["lean"], ["packed1"]):
        c = choice()
        for mode in ("flat", "late", "mixed"):
            if mode == "mixed" and c["winner"] != "mixed":
                continue
            panel(WIDE, sys.argv[1]+"-"+mode)
    else:
        raise SystemExit("usage: check_tiles.py select|lean|packed1")
