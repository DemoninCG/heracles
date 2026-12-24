"""Private P2a inputs and matched startup ablations for the tile study."""
from contextlib import closing
import hashlib
import shutil
import struct
import sys
import zlib

from ranges import HERE, LAB, OUT, PARENT, PLAYER, WIDE, base, digest, extract, lab, load, save
from arena import checks, edit, gates
import shape

V35 = LAB/"review/measurement/v35/disk_compress"
sys.path.insert(0, str(V35))
import build_s19
import mac_rsrc
sys.path.insert(0, str(HERE))


def arm(key):
    return "p1-P4-"+key


def folder(player, key):
    return lab.directory(player, arm(key))


def sources(player, name, root):
    src, flags = extract(player, PARENT, root)
    if player == WIDE:
        assert name.startswith((arm("lean"), arm("packed")))
        # lab.build collects deltas relative to files present at entry.
        extra = ["crt_inflate.c", "segs.txt"]
        if name.startswith(arm("packed")):
            extra += ["crt_wrap.S", "mac_rsrc.py"]
        for key in extra:
            (src/"mac"/key).touch(exist_ok=False)
    return src, flags


def init():
    lab.OUT = lab.disks.OUT = gates.OUT = OUT
    lab.sources = sources
    lab.init()
    for player in (PLAYER, WIDE):
        ref = base(player)[1]
        path = lab.directory(player, "control")
        path.mkdir(exist_ok=True)
        if not (path/"screen.json").exists():
            save(path/"screen.json", ref)
        assert load(path/"screen.json") == ref


def startup(src, packed):
    """Use only v35's source transform. Keep the audited build adapter."""
    build_s19.apply_s19(src)
    mac = src/"mac"
    if packed:
        # Do the post-link step inside the single, quota-checked build.
        shutil.copyfile(V35/"mac_rsrc.py", mac/"mac_rsrc.py")
        code = """PYTHONPATH=/work/heracles/mac python3 -B -c 'from pathlib import Path
import mac_rsrc
print(mac_rsrc.compress_code2_in_macbinary(Path("Heracles.bin"), Path("../Heracles.bin")))'"""
        edit(mac/"build_mac.sh", "cp Heracles.bin /work/heracles/build/Heracles.bin",
             code.replace('"', '\\"'))
    else:
        # Retain the exit/atexit stubs, host-only allocation guards, linker
        # strip and segment map. No decompressor, wrapper or resource rewriting.
        cm = mac/"CMakeLists.txt"
        edit(cm, "crt_inflate.c crt_wrap.S", "crt_inflate.c")
        edit(cm, '    "LINKER:--wrap=RETRO68LOADSEGMENT"\n', "")
        (mac/"crt_wrap.S").unlink()
        c = mac/"crt_inflate.c"
        text = c.read_text()
        c.write_text(text[:text.index("#define FAST_BITS")]+
                     text[text.index("#ifdef __m68k__\nint atexit"):text.index("void heracles_unpack_seg")]+
                     "#endif\n")


def installer(player, key):
    mode = key.split("-")[-1]
    design = load(OUT/(player+"-design.json"))
    assert design["parent"] == base(player)[0]["jit"]["disk"]
    if player == WIDE:
        assert key.split("-")[0] in ("lean", "packed", "packed1")
    else:
        assert key in ("base", "late", "mixed")

    def install(src):
        if player == WIDE:
            startup(src, key.startswith("packed"))
            if key.startswith("packed1"):
                # A moving heap can leave stale initial data in front of
                # the real mailbox. Only the live copy publishes the magic.
                main = src/"mac/main_mac.c"
                edit(main, "{ 'H', 'R', 'C', '1', 'M', 'A', 'I', 'L' }",
                     "{ 0, 'R', 'C', '1', 'M', 'A', 'I', 'L' }")
                line = "    g_mailbox.out_tt_bytes = tt_size_bytes();"
                edit(main, line, line+"\n    g_mailbox.magic[0] = 'H';")
        if mode in shape.MODES:
            shape.install(src, design, mode)
        else:
            assert mode in ("lean", "packed", "packed1", "base")
    return install


def resources(d, packed):
    """Reconstruct the linked CODE payload and compare every other resource."""
    size = lab.installed(d)["resource_bytes"]
    raw = (d/"heracles/build/cmake/Heracles.bin").read_bytes()
    n = int.from_bytes(raw[87:91], "big")
    aux, before = mac_rsrc.parse_rsrc_fork(raw[128:128+n])
    disk = (d/"mac.dsk").read_bytes()
    attrs, after = mac_rsrc.parse_rsrc_fork(disk[660992:660992+size])
    assert attrs == aux
    for a, b in zip(before, after, strict=True):
        assert a[:4] == b[:4]
        if a[:2] == (b"CODE", 2):
            code, stored = a[-1], b[-1]
            if packed:
                assert stored[:8] == b"HDFL"+len(code).to_bytes(4, "big")
                assert zlib.decompress(stored[8:], -15) == code
                continue
        assert a == b
    assert len(code) and size <= 157184
    return dict(linked=n, installed=size, code=len(code), stored=len(stored),
                payload=hashlib.sha256(code).hexdigest())


def match(panel, parent):
    assert panel == dict(parent, build=panel["build"], ticks=panel["ticks"], suites=panel["suites"])
    assert all(panel["build"][k] == parent["build"][k] for k in ("uci", "flags", "mac_flags"))
    assert panel["suites"].keys() == parent["suites"].keys()
    assert all(row == dict(parent["suites"][k], ticks=row["ticks"]) for k, row in panel["suites"].items())
    assert panel["ticks"] == sum(v["ticks"] for v in panel["suites"].values())


def capacity(player, key):
    transform = installer(player, key)
    d = folder(player, key)
    result = {}
    for diag in (False, True):
        path = folder(player, key+("-mem" if diag else ""))
        b = lab.build(player, arm(key), transform, diag)
        sz = resources(path, key.startswith("packed"))
        assert sz["installed"] == b["bytes"] and b["free"] >= 0
        print(path.name, sz, b["free"], flush=True)
        result["diagnostic" if diag else "production"] = dict(**sz, free=b["free"], disk=b["disk"])
    assert digest(d/"changes.patch") == b["patch"]
    result["boot"] = {}
    for core in ("jit", "interp"):
        with closing(gates.plus.boot.Publication(str(d/"mac.dsk"), core=core)) as w:
            assert w.tt_bytes == 2097152 and w.chunks <= 20
            result["boot"][core] = w.chunks*120
    with closing(gates.plus.DrawnWindow(str(folder(player, key+"-mem")/"mac.dsk"))) as w:
        a = list(struct.unpack(">11I", w._peek_bytes(w.mb_addr+0xc4, 44)))
        assert w.tt_bytes == 2097152 and a[8] == base(player)[0]["memory"]["accelerator_mask"]
        assert a[9] > 120*1024
        result["allocations"] = a
    print(key, "startup", result["boot"], "free", a[-2:], flush=True)
    cache = d/"capacity.json"
    if not cache.exists():
        save(cache, result)
    assert load(cache) == result
    return result


def control(player, key):
    if key == "base":
        assert player == PLAYER
    else:
        assert player == WIDE and key in ("lean", "packed1")
        capacity(player, key)
    ref, parent = base(player)
    trial = lab.screen(player, arm(key), installer(player, key))
    d = folder(player, key)
    match(trial, parent)
    if key == "base":
        assert trial["ticks"] == parent["ticks"] and trial["suites"] == parent["suites"]
        lab.verify_rebuild(d, {**ref["jit"], **ref["installed"]})
    else:
        raw, screen = gates.plus.guest_tables(d, edge_bank=False)
        assert hashlib.sha256(raw).hexdigest() == ref["guest_tables"] and screen == ref["screen"]
        assert checks.installed_state(d, True) == ref["runtime"]
    print(player, key, trial["ticks"], flush=True)


if __name__ == "__main__":
    init()
    for key in sys.argv[1:]:
        if key in ("base", "lean", "packed1"):
            control(PLAYER if key == "base" else WIDE, key)
        elif key in ("late", "mixed"):
            capacity(PLAYER, key)
        else:
            raise SystemExit("usage: lab_tiles.py base|lean|packed1|late|mixed ...")
