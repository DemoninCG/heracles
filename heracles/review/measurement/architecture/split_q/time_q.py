"""Guest timings for a padded H64 with alternate dispatch on an H112 stack."""
import hashlib
from pathlib import Path
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/"v34/final"))
import engine34 as player

sys.path.insert(0, str(player.LAB/"soft/next"))
import restore_next
import disks
from player import PLAYER, edit
from v34 import bench
from v34.package import HFS_DATES

OUT = player.LAB/"build/split_q"
ARMS = ("wide", "tagged", "read", "split", "witness")
TIMED = ("ordinary", "late", "second")
REFERENCE = player.load(restore_next.SEALED/(PLAYER+"-p1-joined.json"))["jit"]


def pad(engine, root):
    """The RAM layout and inner loops are the H112 control's, even for zero W1."""
    source, flags = restore_next.extract(PLAYER, "p1-joined", root)
    assert flags == player.FLAGS
    header = shutil.copyfile(source/"engine/nnue_data_v33.h", engine/"nnue_data_v33.h")
    assert player.digest(header) == "9aa03b2761cdc3086586a0ed287bbe032b92b99837495297120d3f18b9a764f0"
    edit(engine/"rice.h", "j < NNUE_H;", "j < 64;")
    net = engine/"nnue.c"
    edit(net, "    rice_unpack();", """    rice_unpack();
    for (int pc = 0; pc < 12; ++pc)
        for (int sq = 0; sq < 64; ++sq)
            memcpy(g_nnue_w0[pc][sq]+32, g_nnue_w0[pc][sq], 24*sizeof(int32_t));""")
    for off in ("", " + 1"):
        edit(net, f"NNUE_B0[j * 2{off}] * 4", f"NNUE_B0[(j % 32) * 2{off}] * 4")
    edit(net, "int32_t w1 = (int32_t)NNUE_W1[b * (2 * NNUE_H) + n];\n            int pk = n >> 1;",
         """int lane = n % NNUE_H;
            int32_t w1 = lane < 64 ? NNUE_W1[128*b + 64*(n / NNUE_H) + lane] : 0;
            int pk = n >> 1;""")


def fixture(root, arm):
    src = player.extract(root/"tree")
    if arm != "witness":
        pad(src/"engine", root/"padding")
    if arm != "wide":
        from install import install
        install(src, arm)
    return src


def build(arm):
    folder = OUT/arm
    flags = player.FLAGS
    # The non-timing check must fit the real 65,845-byte network too.
    mac = flags+(["-Os"] if arm == "witness" else [])
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as d:
        src = fixture(Path(d), arm)
        if not folder.exists():
            disks.compile_disk(src, folder, flags, mac)
        man = bench.manifest(folder)
        assert man["flags"] == flags and man["source"] == player.inventory(src.parent)
        assert all(player.digest(folder/k) == v for k, v in man["source"].items())
    assert man["disk"] == player.digest(folder/"mac.dsk")
    assert "verified before compilation: 0::/" in (folder/"build.log").read_text()
    size = disks.installed(folder)["resource_bytes"]
    assert size <= 157184
    print(arm, "resource", size, "disk free", man["free"], flush=True)
    return folder, dict(resource=size, mac_flags=mac, sources=man["source"])


def match(suites, ref):
    assert suites.keys() == ref.keys()
    for name, data in suites.items():
        assert all(data[k] == ref[name][k] for k in ("trace", "nodes", "searches")), name


def identity(folder):
    """Compare rebuilds to the archived bytes after restoring only the HFS dates."""
    check = HERE/"guest/check.json"
    dates = disks.installed(folder)["hfs_dates"]
    data = bytearray((folder/"mac.dsk").read_bytes())
    if check.exists():
        stored = player.load(check)["arms"][folder.name]
        dates = stored["dates"]
        for i, date in zip(HFS_DATES, dates, strict=True):
            data[i:i+4] = bytes.fromhex(date)
        assert hashlib.sha256(data).hexdigest() == stored["disk"]
    return hashlib.sha256(data).hexdigest(), dates


def measure(arm):
    folder, result = build(arm)
    if not (folder/"jit.json").exists():
        bench.bench(arm)
    jit = player.load(folder/"jit.json")
    assert jit["disk"] == player.digest(folder/"mac.dsk") and jit["application"] == bench.application(folder)
    jit["disk"], _ = identity(folder)
    assert jit["host"] == player.digest(folder/"probe")
    assert all(jit[k] == REFERENCE[k] for k in ("rom", "maxplus", "tt_bytes"))
    suites = jit["suites"]
    if arm == "wide":
        match(suites, REFERENCE["suites"])
    elif arm in ("read", "split"):
        match(suites, player.load(OUT/"tagged/jit.json")["suites"])
    elif arm == "witness":
        from install import reference
        reference(folder, suites, bench)
    result.update(jit=jit, plan=player.digest(HERE/"plan.md"))
    if arm != "witness":
        total = {k: sum(suites[s][k] for s in TIMED) for k in ("ticks", "nodes", "searches")}
        assert total["searches"] == 248
        result["timed"] = total
        print(arm, total, flush=True)
    player.freeze(HERE/"guest"/(arm+".json"), result)


def main(arms):
    disks.inputs()
    OUT.mkdir(parents=True, exist_ok=True)
    bench.OUT = OUT
    for arm in arms:
        measure(arm)


if __name__ == "__main__":
    if not __debug__ or not sys.argv[1:] or not set(sys.argv[1:]) <= set(ARMS):
        raise SystemExit(f"usage: time_q.py {' '.join(ARMS)}")
    main(sys.argv[1:])
