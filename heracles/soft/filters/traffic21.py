"""Record H64 polarities, exceptional coordinates and adjacent probes; cross-check P19b."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"stencil"))
import play19 as prev
import restore_stencil as parent
import cost19
from play19 import PLAYER, WIDE, b, digest, fixed, gates, inventory, lab, load, read, save

OUT = prev.OUT.parent/"filters"
KEY = "search"
START, END = 58, 470
CELLS = [i for i in range(128) if not i & 0x88]
PIECES = (0, *range(1, 7), *range(9, 15), 128)


def init():
    b.weave.guarded()
    lab.OUT = lab.disks.OUT = gates.OUT = OUT
    lab.sources = lambda p, k, root: parent.extract(p, KEY, root)
    lab.init()
    for p in (PLAYER, WIDE):
        d = lab.directory(p, "control")
        d.mkdir(exist_ok=True)
        fixed(d/"screen.json", control(p)["panel"])


def control(p):
    return read(parent, p+"-"+KEY+"-panel")


def old_image():
    plan = read(parent, "plans")
    original, q = map(bytes.fromhex, plan["original"])
    offsets = {int(k): v for k, v in plan["walks"].items()}
    region = prev.lower.region(offsets, KEY, plan["plans"][KEY]["choices"])
    from check19 import encode
    image = original[:494]+encode(region)+original[680:]
    sig = control(PLAYER)["oracle"]["kernels"]
    assert hashlib.sha256(image).hexdigest() == sig["n1_gen"]["code"]
    return image, q


def pc_log():
    source = cost19.RECORDS
    assert digest(source/"hashes.json") == cost19.HASH
    path = source/(KEY+".json.gz")
    assert digest(path) == load(source/"hashes.json")[path.name]
    r = json.loads(gzip.decompress(path.read_bytes()))
    assert r["disk"] == control(PLAYER)["panel"]["build"]["disk"]
    return r


def observe():
    panel = control(PLAYER)["panel"]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, flags = parent.extract(PLAYER, KEY, Path(tmp)/"input")
        engine = src/"engine"
        f = engine/"movegen.c"
        code = f.read_text()
        at = code.index("            int8_t cap;", code.index("int movegen_tactical("))
        code = code[:at]+"""            {
                unsigned char event[8] = {
                    us, ep, from, sq[to-1], r == promo_rank ? sq[to] : 0, sq[to+1],
                    i == 0 ? 2 : ((pw[i-1] >> 4) == promo_rank), i+1 == pcnt
                };
                fwrite(event, 1, sizeof(event), stderr);
            }
"""+code[at:]
        f.write_text("#include <stdio.h>\n"+code)
        probe = src/"probe.c"
        shutil.copy(lab.LAB/"trials/probe.c", probe)
        exe = probe.with_suffix("")
        sp.run(["gcc", "-std=c99", "-O3", "-DRELEASE_PROBE", *flags, "-I", engine, probe, "-o", exe], check=True)
        result = {}
        for suite, n, lines in lab.panel():
            run = sp.run([exe, str(n)], input=("\n".join(lines)+"\n").encode(), capture_output=True, check=True)
            trace = lab.hash_rows(run.stdout.decode().splitlines())
            assert trace == panel["suites"][suite]["trace"]
            data = run.stderr
            assert not len(data) % 8
            counts = Counter(data[i:i+8] for i in range(0, len(data), 8))
            rows = [[*event, n] for event, n in sorted(counts.items())]
            result[suite] = dict(trace=trace, rows=rows, events=hashlib.sha256(data).hexdigest())
        return dict(suites=result, parent=parent.HASH, prices=cost19.HASH, probe=digest(exe))


def verify(data):
    assert data["parent"] == parent.HASH and data["prices"] == cost19.HASH
    profile = pc_log()
    out = {}
    for suite, record in data["suites"].items():
        old = profile["suites"][suite]
        assert record["trace"] == old["trace"] == control(PLAYER)["panel"]["suites"][suite]["trace"]
        pc = {int(key)-profile["start"]: v for key, v in old["counts"].items()}
        check = Counter()
        counts = Counter()
        for side, ep, x, left, front, right, state, last, n in record["rows"]:
            assert x in CELLS and 16 <= x < 112 and side in (0, 1) and (ep == 128 or ep in CELLS)
            assert all(v in PIECES for v in (left, front, right))
            assert state in (0, 1, 2) and last in (0, 1) and n > 0
            promo = (x >> 4) == (1 if side else 6)
            counts["calls"] += n*(state == 2)
            counts["last"] += n*last
            counts["resumes"] += n*(state == 1)
            counts["promotion"] += n*promo
            counts["promoted_last"] += n*promo*last
            counts["pawns"] += n
            counts["exception_set"] += n*(ep != 128)
            check[58] += n*(state == 2)
            check[66+206*side] += n
            check[188+204*side] += n*promo
            for d, piece in enumerate((left, right)):
                target = x+(15 if not side else -17)+2*d
                assert (target in CELLS) == (piece != 128)
                take = piece in range(1, 15) and piece & 8 == 8*(1-side)
                counts["enemy"] += n*take
                counts["ep"] += n*(not piece and ep == target)
                if not promo:
                    offset = 206*side+48*d
                    check[80+offset] += n
                    check[88+offset] += n*(piece == 0)
                    check[92+offset] += n*(not piece and ep == target)
                    check[106+offset] += n*(piece not in (0, 128))
                    check[116+offset] += n*take
        assert counts["calls"] == counts["last"]
        assert counts["resumes"] == counts["promotion"]-counts["promoted_last"]
        for i, hits in check.items():
            assert pc.get(i, (0, 0))[1] == hits, (suite, i, hits, pc.get(i))
        counts["old"] = sum(cost for i, (_, hits, cost) in pc.items() if START <= i < END)
        out[suite] = dict(counts)
    return out


if __name__ == "__main__":
    init()
    data = observe()
    result = verify(data)
    fixed(OUT/"traffic.json", dict(data, totals=result))
    print(result, digest(OUT/"traffic.json"))
