"""P1: check both exported networks and time the installed Plus players."""
from contextlib import closing
import hashlib
import multiprocessing as mp
import subprocess as sp
from unittest.mock import patch

import numpy as np

from layout import DATA, HEADER, HERE, LAB, OUT, PINS, PLAYER, control, digest, load, reference
from assemble import candidates, linked
from disks import PANEL, bench, hash_rows, plus
from player import W2, save
from qualify import price, verify
import table_audit
from wide import arrays, guarded


def inverse(raw, index):
    """Convert guest RAM to the original packed representation in logical lane order."""
    width = len(index)
    offset = 769*width*2
    assert len(raw) == offset+16*128*width*2+16
    rows = np.frombuffer(raw, dtype="<i2", count=769*width).reshape(769, width).astype(np.int32)
    rows[:, 1::2] += rows[:, ::2] < 0
    assert not (rows % 4).any() and np.abs(rows).max() <= 32764
    rows = rows[:, index]
    words = rows[:, ::2]+65536*rows[:, 1::2]
    lut = np.frombuffer(raw, dtype="<i2", offset=offset, count=16*128*width)
    lut = lut.reshape(16, width//2, 128, 2).transpose(0, 1, 3, 2).reshape(16, width, 128)
    lut = lut[:, index].reshape(16, width//2, 2, 128).transpose(0, 1, 3, 2)
    return words.astype("<i4").tobytes()+lut.tobytes()+raw[-16:]


def tables(name, folder, spec, original):
    base = control(name)
    h64 = name == PLAYER
    models = load(W2/"evidence"/("models.json" if h64 else "models112.json"))
    key = name.split("-")[0]+("-loop" if h64 else "-host")
    net = models["players"][key]["net"].copy()
    assert net["header"] == base["net"]["header"]
    net.update(header=digest(folder/HEADER), bank=base["net"]["bank"])
    raw, screen = plus.guest_tables(folder, edge_bank=h64)
    assert screen == reference(name)["screen"] and raw == arrays(folder)
    assert inverse(raw, spec["inverse"]) == original
    assert (raw == original) == (net["header"] == base["net"]["header"])
    gate = dict(tables=hashlib.sha256(raw).hexdigest(), bytes=len(raw))
    table_audit.verify((folder/HEADER).read_text(), net, gate)
    save(folder/"net.json", net)
    with patch.object(plus.bank, "OUT", OUT):
        plus.bank.inspect(folder.name)
    bank = load(folder/"bank.json")
    expected = load(W2/"evidence"/(name+".json"))["bank"]
    assert all(bank[k] == expected[k] for k in ("paths", "stored", "direct_rows"))
    assert bank["disk"] == digest(folder/"mac.dsk")
    if h64:
        assert (bank["deltas"] == expected["deltas"]) == (raw == original)
    return dict(**gate, screen=screen, bank=bank, normalized=base["gate"]["tables"],
                lane_bound=net["lane_bound"], phase_bounds=net["k90t8_by_phase"])


def visits(folder, pred, flags, width, identity):
    """Direct post-export census: every pair, both views, every actual evaluation."""
    probe = (LAB/"trials/probe.c").read_text().replace('#include "traffic.h"', '#include "visits.h"')
    exe = folder/"visits"
    sp.run(["gcc", "-O3", "-std=c99", "-DRELEASE_PROBE", "-DTRAFFIC_AUDIT", *flags,
            "-I", HERE, "-I", folder/"heracles/engine", "-x", "c", "-", "-o", exe],
           input=probe.encode(), check=True)
    checks = {}
    for key, n, lines, _ in bench.guest.check.suites():
        if key not in PANEL:
            continue
        suite = pred["suites"][key]
        assert hash_rows(lines) == suite["inputs"]
        r = sp.run([exe, str(n)], input=("\n".join(lines)+"\n").encode(), capture_output=True, check=True)
        assert hash_rows(r.stdout.decode().splitlines()) == suite["trace"]
        end = suite["evaluations"]*2
        scores = r.stderr[:end]
        if folder == identity:
            (identity/(key+".scores")).write_bytes(scores)
        else:
            assert scores == (identity/(key+".scores")).read_bytes()
        paths = np.frombuffer(r.stderr, offset=end, dtype="<u4").reshape(width//2, 16)
        assert (paths.sum(1) == 2*suite["evaluations"]).all()
        arm = folder.name.rsplit("-", 1)[1]
        assert paths.sum(0).tolist() == suite["arms"][arm]["bins"]
        checks[key] = dict(scores=hashlib.sha256(scores).hexdigest(), pairs=paths.tolist())
    return checks


def measure(name, arm, original):
    ref = reference(name)
    identity = OUT/(name+"-identity")
    folder = OUT/(name+"-"+arm)
    diag = OUT/(folder.name+"-mem")
    fit = load(DATA/(name+"-fit.json"))
    path = DATA/(name+"-predict.json")
    pred = load(path)
    width = control(name)["net"]["H"]
    man, mem = bench.manifest(folder), bench.manifest(diag)
    assert mem["source"] == man["source"] and mem["flags"] == man["flags"]+["-DMEMDIAG"]
    assert mem["disk"] == digest(diag/"mac.dsk") and man["disk"] == digest(folder/"mac.dsk")
    assert man["flags"] == ref["jit"]["flags"] and man["free"] >= ref["jit"]["free"]
    if arm == "identity":
        assert man["disk"] == PINS[name]
    code = linked(folder, width)
    assert code == linked(identity, width)
    audit = tables(name, folder, fit["arms"][arm], original)
    census = visits(folder, pred, man["flags"], width, identity)
    info = dict(player=name, arm="quiet-joint", layout=arm, disk=man["disk"], free=man["free"],
                application=bench.application(folder), uci=man["uci"])
    jit = price(folder, ref, info)
    assert all(jit[k] == v for k, v in info.items()) and jit["decoder"] == ref["jit"]["decoder"]
    assert jit["marked"] == ref["jit"]["marked"] and min(jit["remaining"].values()) > 0
    if arm == "identity":
        assert jit["suites"] == ref["jit"]["suites"]
    mask = ref["memory"]["accelerator_mask"]
    if not (folder/"verify.json").exists():
        with patch.object(verify, "HeraclesMacWorker", plus.DrawnWindow), patch.object(verify, "OUT", OUT):
            verify.verify(folder.name, accelerator_mask=mask)
    memory, interp = (load(folder/(k+".json")) for k in ("verify", "interp"))
    assert memory["disk"] == interp["disk"] == jit["disk"] and memory["diagnostic"] == mem["disk"]
    assert memory["free_heap"] > 120*1024 and memory["tt"] == jit["tt_bytes"] == interp["tt_bytes"] == 2097152
    assert memory["accelerator_mask"] == mask and memory["guest_perft"] == ref["memory"]["guest_perft"]
    size = control(name)["net"]["bank"]["bytes"]
    assert memory["allocations"][4]-memory["allocations"][6] == (size+8 if size else 0)
    assert sum(s["searches"] for s in interp["suites"].values()) == 51
    assert all(s["trace"] == jit["suites"][k]["trace"] for k, s in interp["suites"].items())
    startup = {}
    for core in ("jit", "interp"):
        with closing(plus.boot.Publication(str(folder/"mac.dsk"), core=core)) as w:
            assert w.tt_bytes == 2097152 and w.chunks <= 20
            startup[core] = w.chunks*120
    total = plus.totals(jit)
    assert total["nodes"] == ref["total"]["nodes"]
    ticks = total["ticks"]
    base = ref["total"]["ticks"]
    faster = all(jit["suites"][k]["ticks"] < ref["jit"]["suites"][k]["ticks"] for k in PANEL)
    report = dict(prediction=digest(path), reference=PINS[name], sources=man["source"], installed=ref["installed"],
                  linked=code, data=audit, jit=jit, interp=interp, memory=memory, startup=startup, total=total,
                  tick_saving_pct=round(100*(1-ticks/base), 6), speed_pct=round(100*(base/ticks-1), 6),
                  qualifies=faster and 500*(base-ticks) >= base)
    ledger = DATA/(folder.name+".json")
    paths = DATA/(folder.name+"-visits.json")
    record = dict(visitor=digest(folder/"visits"), disk=jit["disk"], suites=census)
    if not paths.exists():
        save(paths, record)
    assert record == load(paths)
    report["visits"] = digest(paths)
    if not ledger.exists():
        save(ledger, report)
    assert report == load(ledger)
    print(name, arm, total, "speed %", report["speed_pct"], flush=True)
    return report


def select(name):
    guarded()
    bench.OUT = OUT
    original = arrays(OUT/(name+"-identity"))
    assert hashlib.sha256(original).hexdigest() == reference(name)["guest_tables"]
    reports = [measure(name, arm, original) for arm in candidates(name)]
    winner = min((r for r in reports if r["qualifies"]), key=lambda r: r["total"]["ticks"], default=reports[0])
    arm = winner["jit"]["layout"]
    return dict(arm=arm, header=winner["sources"][HEADER], disk=winner["jit"]["disk"],
                report=digest(DATA/(name+"-"+arm+".json")))


if __name__ == "__main__":
    assert guarded() == "mguard.py"
    with mp.Pool(2) as pool:
        results = dict(zip(PINS, pool.map(select, PINS), strict=True))
    path = DATA/"decision.json"
    if not path.exists():
        save(path, results)
    assert load(path) == results
    print(results)
