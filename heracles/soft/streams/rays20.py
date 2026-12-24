"""Count per-slider invocations and directions that enter the append body at least once."""
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

from scout20 import OUT, b, digest, fixed, lab, load, sha, source
from profile20 import LOCK


def measure(scout, plan):
    i, = [i for i, s in enumerate(plan["sites"]) if s["kind"] == "ray"]
    site = plan["sites"][i]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        (src, flags), panel = source(Path(tmp)/"source")
        engine = src/"engine"
        path = engine/site["file"]
        raw = path.read_bytes()
        a, z = site["span"]
        assert site["before"] == sha(raw[a:z])
        block = raw[a:z].decode()
        x, y, sq = (site[k] for k in ("x", "y", "src"))
        step, = [s.split()[1] for line in block.splitlines() if (s := line.strip()).startswith("int16_t ")
                 and s.split()[1] != y]
        assert block.count("while (") == 1
        block = block.replace("while (", "++p20b[1]; while (").replace("== 0) {",
                              f"== 0) {{ ++p20b[2]; p20b[3] += ({y} == {x}+{step});")
        assert block.count("p20b[3]") == 1 and f"{sq}[{y}]" in block
        path.write_bytes(b"static unsigned p20b[4];\n"+raw[:a]+b"++p20b[0];\n"+block.encode()+raw[z:])
        probe = src/"probe.c"
        shutil.copy(lab.LAB/"trials/probe.c", probe)
        lab.edit(probe, "    tt_free();", """    fprintf(stderr,"%u %u %u %u\\n",p20b[0],p20b[1],p20b[2],p20b[3]);
    tt_free();""")
        exe = probe.with_suffix("")
        sp.run(["gcc", "-std=c99", "-O3", "-DRELEASE_PROBE", *flags, "-I", engine, probe, "-o", exe], check=True)
        results = {}
        for s, n, lines in lab.panel():
            trial = sp.run([exe, str(n)], input="\n".join(lines)+"\n", text=True, capture_output=True, check=True)
            trace = lab.hash_rows(trial.stdout.splitlines())
            assert trace == panel["suites"][s]["trace"] == scout["traffic"]["suites"][s]["trace"]
            calls, dirs, moves, filled = map(int, trial.stderr.split())
            assert [dirs, dirs+moves, moves] == scout["traffic"]["suites"][s]["rows"][i]
            assert calls*4 <= dirs <= calls*8 and 0 < filled <= min(dirs, moves)
            results[s] = dict(calls=calls, directions=dirs, writes=moves, filled=filled, trace=trace)
        return dict(suites=results, probe=digest(exe), index=i)


if __name__ == "__main__":
    b.weave.guarded()
    assert digest(OUT/"protocol.json") == LOCK
    data = fixed(OUT/"rays.json", measure(load(OUT/"scout.json"), load(OUT/"plan.json")))
    print(data, digest(OUT/"rays.json"))
