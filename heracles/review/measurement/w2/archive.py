"""Freeze and rebuild a W2 disk without the training data or any prior build tree."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile

from restore import restore
import table_audit
from wide import H64, HERE, I1, OUT, REV, V34, digest, export, guarded, kernels, load, macbuild, pack, save, source, w1
# The legacy clock runner prepends trials/, which also has an evidence.py.
sys.path.insert(0, str(V34.parent))
from v34.package import HFS_DATES, installed
from handoff import application, manifest

DEST = HERE/"evidence"
FILES = ("nnue_data_v33.h", "nnue_config.h")


def archive(name):
    folder = OUT/name
    man = manifest(folder)
    plus = load(folder/"plus.json")
    bank = load(folder/"bank.json")
    assert digest(folder/"mac.dsk") == man["disk"] == plus["jit"]["disk"] == bank["disk"]
    assert man["flags"] == I1["flags"] and plus["gate"]["uci"] == man["uci"]
    assert plus["net"]["bank"]["vectors"] == bank["stored"] and plus["gate"]["identical"]
    assert plus["memory"]["accelerator_mask"] == (3 if plus["net"]["H"] < 112 else 1)
    assert plus["memory"]["free_heap"] > 120*1024
    assert plus["jit"]["application"] == application(folder)
    DEST.mkdir(exist_ok=True)
    headers = {k: (folder/"heracles/engine"/k).read_text() for k in FILES}
    blob = DEST/(name+".headers.gz")
    blob.write_bytes(gzip.compress(json.dumps(headers).encode(), mtime=0))
    report = dict(plus=plus, bank=bank, headers=digest(blob), revision=REV,
                  i1=I1["compressed_sha256"], sources=man["source"], **installed(folder))
    report["boot"] = load(folder/"boot.json")
    assert report["boot"]["disk"] == man["disk"]
    if plus["net"]["H"] >= 112:
        startup = load(DEST/"startup.json")
        mark = startup["disks"][name]
        assert mark["disk"] == man["disk"] and max(mark["jit"], mark["interp"]) <= startup["limit"]
        report["mac_flags"] = kernels.mac_flags(man["flags"], plus["net"]["H"])
    save(DEST/(name+".json"), report)
    print("Saved", name, man["disk"], flush=True)


def rebuild(name):
    guarded()
    r = load(DEST/(name+".json"))
    p = r["plus"]
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        src, flags = restore(name, Path(tmp))
        os.environ["HERACLES_CFLAGS"] = " ".join(r.get("mac_flags", flags))
        macbuild.WT, macbuild.OUT = src, OUT
        folder = macbuild.make(name+"-rebuild", flags)
    assert digest(folder/"uci") == p["gate"]["uci"]
    assert application(folder) == p["jit"]["application"]
    assert installed(folder)["resource_bytes"] == r["resource_bytes"]
    disk = bytearray((folder/"mac.dsk").read_bytes())
    for i, value in zip(HFS_DATES, r["hfs_dates"], strict=True):
        disk[i:i+4] = bytes.fromhex(value)
    assert hashlib.sha256(disk).hexdigest() == p["jit"]["disk"]
    path = folder/"tournament.dsk"
    path.write_bytes(disk)
    print("Exact binary, application and disk:", path, flush=True)


def models(exes, dest="models"):
    """Verify that W1 and W2 used the same BIG20 inputs, split and recipe."""
    guarded()
    DEST.mkdir(exist_ok=True)
    recipe = (w1.ROOT/"nets/W64_s2.log").read_text().splitlines()[:9]
    record = dict(trainer=digest(w1.ROOT.parent/"train_nnue"), exporter=digest(w1.EXPORTER),
                  data=recipe[1:7]+recipe[8:], inputs={}, players={})
    for row in recipe[1:7]:
        path = Path(row.split()[2].rstrip(":"))
        with path.open("rb") as f:
            record["inputs"][path.name] = hashlib.file_digest(f, "sha256").hexdigest()
    assert record["trainer"] == "c69397a2e4907a7b0eb0580a05e44a10b571db5af42f32fa36befe7528957250"
    for width, pair in exes.items():
        for seed, exe in enumerate(pair, 1):
            name = f"W{width}_s{seed}"
            folder = exe.parent
            assert folder.name.split("-")[0] == name
            log = (w1.ROOT if name in H64 else OUT)/"nets"/(name+".log")
            rows = log.read_text().splitlines()
            assert rows[0] == recipe[0].replace("H=64", f"H={width}") and rows[7] == f"Seed {seed}"
            assert rows[1:7]+rows[8:9] == record["data"]
            assert any(s.startswith("Epoch 40/40 ") for s in rows)
            assert rows[-1] == f"Saved float model to {name}.tmp.bin"
            losses = {k: float(v) for k, v in re.findall(r"(Float|8-bit LUT) val MSE:\s+([\d.]+)", log.read_text())}
            assert len(losses) == 2
            with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
                engine = source(Path(tmp))/"engine"
                net = export(name, engine)
                pack(engine, net)
            assert net["header"] == digest(folder/"heracles/engine/nnue_data_v33.h")
            assert net["model"] == load(folder/"net.json")["model"]
            net["phase_bound"] = max(net["k90t8_by_phase"])
            gate = load(folder/"gate.json")
            assert gate["uci"] == digest(exe) and gate["identical"] and gate["searches"] == 199
            assert gate["reference"] == digest(OUT/(name+"-ref")/"uci")
            header = (folder/"heracles/engine/nnue_data_v33.h").read_bytes()
            table_audit.verify(header.decode(), net, gate)
            # The seed 2 header is in the Mac archive. Preserve the other
            # exact control too: trainer reductions depend on thread order.
            if seed == 1 or width >= 112:
                (DEST/(name+".nnue.gz")).write_bytes(gzip.compress(header, mtime=0))
            record["players"][folder.name] = dict(net=net, gate=gate, validation=losses, log=digest(log))
            print(name, losses, net["packed_bytes"], "bytes;", net["lane_bound"], max(net["k90t8_by_phase"]), flush=True)
    if dest != "models":
        frozen = load(DEST/"models.json")
        assert all(record[k] == frozen[k] for k in ("trainer", "exporter", "inputs", "data"))
    save(DEST/(dest+".json"), record)
    return record


def ledger(name):
    timed = name in ("clock", "wide-clock", "extension-clock")
    result = load(OUT/(name+".json") if timed else OUT/name/"result.json")
    path = OUT/(name+".jsonl") if timed else OUT/name/"pairs.jsonl"
    assert digest(path) == result["ledger"] and result["book"] == load(V34/"gate.json")["book"]
    assert len(path.read_text().splitlines()) == result["pairs"]+int(timed)
    assert result["pairs"] == result["lines"][1]-result["lines"][0]
    DEST.mkdir(exist_ok=True)
    if timed:
        check = load(OUT/(name+"-stops.json"))
        assert check["ledger"] == result["ledger"] and check["turns"] == [v["turns"] for v in result["audit"]]
        assert check["disks"] == result["disks"]
        save(DEST/(name+"-stops.json"), check)
    else:
        assert all(result[k] == v for k, v in load(path.parent/"design.json").items())
        for player, sha in result["engines"].items():
            root = OUT.parent/"v34" if player == "integrated" else OUT
            assert digest(root/player/"uci") == sha
    save(DEST/(name+".json"), result)
    (DEST/(name+".jsonl.gz")).write_bytes(gzip.compress(path.read_bytes(), mtime=0))


if __name__ == "__main__":
    if sys.argv[1] == "models":
        from matches import players
        models({int(h): players(int(h)) for h in sys.argv[2:]})
    else:
        for player in sys.argv[2:]:
            {"save": archive, "rebuild": rebuild, "ledger": ledger}[sys.argv[1]](player)
