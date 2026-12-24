"""Private Retro68 builds and fixed-work development screens."""
from contextlib import closing
import difflib
import hashlib
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
from unittest.mock import patch

import history
import partition  # before adding the unrelated discovery/partition.py to sys.path
import policy
import push
from player import LAB, OUT, PLAYER, V34, W2, control, digest, edit, guarded, load, restore, save

sys.path[:0] = [str(W2), str(LAB/"recursive/cost")]
from guarded_podman import scope
import plus
from wide import kernels, macbuild
from v34 import bench
sys.path.insert(0, str(V34))  # trials also has an unrelated evidence.py
from v34.package import installed

ARM = {
    "ref": {},
    "hand": {},
    "soft": dict(mode="soft"),
    "lift": dict(mode="lift"),
    "keys": dict(share=True, zero=True),
    "joint": dict(mode="lift", share=True, zero=True),
    "packed": dict(mode="lift", share=True, zero=True, table=True),
}
PANEL = dict(ordinary=4, late=6, second=6)


def inputs():
    guarded()
    scope()
    assert digest(macbuild.SYS6) == "94a2dffed2b9a7fdb0e053461a38c1ef5ae4a4e34f30341078c63d4b2d4a4ee0"
    image = sp.check_output(["podman", "image", "inspect", "--format", "{{.Digest}}",
                             "ghcr.io/autc04/retro68"], text=True).strip()
    assert image == "sha256:4209fcd19d391ea8b5323f8e74453ec4e12f8e1c1b496070e77b009c43e70096"
    for key, path in (("maxplus", bench.MAXPLUS_DEFAULT), ("rom", bench.ROM_DEFAULT)):
        assert digest(Path(path)) == control()["jit"][key]
    bench.OUT = OUT


def transform(src, arm):
    if arm == "list-check":
        from lists import diagnostic
        transform(src, "quiet-joint")
        diagnostic(src)
    elif arm.startswith("quiet-"):
        history.install(src, **ARM["joint"])
        partition.install(src, arm, load(OUT/"quiet.json"))
    elif arm.startswith("push-"):
        history.install(src, **ARM["joint"])
        push.install(src, arm[5:])
    elif arm == "hand":
        history.hand(src)
    elif arm == "q":
        policy.install(src, load(OUT/"policy.json")["rules"]["full"]["rule"])
    elif arm != "ref":
        history.install(src, **ARM[arm])


def compile_disk(src, destination, flags, mac_flags):
    """Build in staging with the same guarded Podman adapter for fresh restores."""
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp, tempfile.TemporaryDirectory(dir=OUT) as stage:
        adapter = Path(tmp)/"podman"
        shutil.copyfile(LAB/"recursive/cost/guarded_podman.py", adapter)
        adapter.chmod(0o700)
        env = dict(PATH=tmp+":"+os.environ["PATH"], R13_PODMAN=shutil.which("podman"),
                   HERACLES_CFLAGS=" ".join(mac_flags), SYS6_BASE=shutil.copy(macbuild.SYS6, tmp),
                   AUTOLAUNCH="1")
        name = destination.name
        with patch.dict(os.environ, env), patch.multiple(macbuild.build, HOME=src, OUT=Path(stage)):
            try:
                macbuild.build.build(name, flags, True)
            except sp.CalledProcessError:
                print((Path(stage)/name/"build.log").read_text()[-2500:])
                raise
        (Path(stage)/name).rename(destination)


def build(name, arm, player=PLAYER):
    """Reconstruct even on a cache hit, and refuse to time a stale disk."""
    folder = OUT/name
    ref = control(player)
    flags = ref["jit"]["flags"]+(["-DMEMDIAG"] if name.endswith("-mem") else [])
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        tmp = Path(tmp)
        src = restore(tmp, player)
        before = {p: p.read_bytes() for p in src.rglob("*") if p.is_file()}
        transform(src, arm)
        files = {str(p.relative_to(tmp)): digest(p) for p in before}
        diff = []
        for path, old in sorted(before.items()):
            if path.read_bytes() != old:
                file = str(path.relative_to(tmp))
                diff.extend(difflib.unified_diff(old.decode().splitlines(True),
                            path.read_text().splitlines(True), "a/"+file, "b/"+file))
        if not folder.exists():
            compile_disk(src, folder, flags, kernels.mac_flags(flags, ref["net"]["H"]))
        man = bench.manifest(folder)
        assert man["source"] == files and man["flags"] == flags
        (folder/"changes.patch").write_text("".join(diff))
    assert "verified before compilation: 0::/" in (folder/"build.log").read_text()
    assert man["disk"] == digest(folder/"mac.dsk")
    size = installed(folder)["resource_bytes"]
    app = bench.application(folder)
    if arm == "ref":
        assert app == ref["jit"]["application"] and man["uci"] == ref["gate"]["uci"]
    if arm == "q":
        assert man["uci"] == load(OUT/"pins.json")["candidate"]
    return dict(player=player, arm=arm, patch=digest(folder/"changes.patch"), bytes=size,
                application=app, free=man["free"], disk=man["disk"], uci=man["uci"])


def subset(lines, count):
    for i, line in enumerate(lines):
        if not line.startswith(("!", "+")):
            count -= 1
            if not count:
                return lines[:i+1]
    raise ValueError("not enough searches")


def hash_rows(rows):
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()


def panel_counts(engine, reference, variables):
    """Check the observed host against every uninstrumented panel trace."""
    report = {}
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        probe, exe = Path(tmp)/"audit.c", Path(tmp)/"audit"
        shutil.copy(LAB/"trials/probe.c", probe)
        fmt = " ".join(["%u"]*len(variables))
        edit(probe, "    tt_free();", f'    fprintf(stderr, "{fmt}\\n", {", ".join(variables.values())});\n    tt_free();')
        sp.run(["gcc", "-O3", "-std=c99", "-DSOFT_CHECK", "-DRELEASE_PROBE", *control()["jit"]["flags"],
                "-I", engine, probe, "-o", exe], check=True)
        for s, n, lines, _ in bench.guest.check.suites():
            if s not in PANEL:
                continue
            payload = "\n".join(subset(lines, PANEL[s]))+"\n"
            run = sp.run([exe, str(n)], input=payload, capture_output=True, check=True, text=True)
            assert hash_rows(run.stdout.splitlines()) == reference[s]["trace"]
            report[s] = dict(zip(variables, map(int, run.stderr.split()), strict=True))
    return report


def screen(arm):
    name = "dev-"+arm
    rec = build(name, arm)
    folder = OUT/name
    path = folder/"screen.json"
    if path.exists():
        saved = load(path)
        assert saved["build"] == rec and saved["panel"] == PANEL
        return saved
    exe = bench.probe(folder, control()["jit"]["flags"])
    suites = {}
    with closing(bench.guest.HeraclesMacWorker(str(folder/"mac.dsk"))) as w:
        assert w.tt_bytes == 2097152
        for suite, n, lines, _ in bench.guest.check.suites():
            if suite not in PANEL:
                continue
            lines = subset(lines, PANEL[suite])
            rows = bench.trace(exe, n, lines)
            if arm not in ("ref", "q"):
                assert hash_rows(rows) == load(OUT/"dev-ref/screen.json")["suites"][suite]["trace"]
            bench.guest.REF[suite] = rows
            ticks = bench.guest.drive(w, suite, n, lines)
            suites[suite] = dict(trace=hash_rows(rows), ticks=ticks,
                                 nodes=sum(int(r.split()[-1]) for r in rows))
    rec = dict(build=rec, panel=PANEL, suites=suites,
               ticks=sum(r["ticks"] for r in suites.values()), nodes=sum(r["nodes"] for r in suites.values()))
    save(path, rec)
    return rec


def select():
    trials = {}
    for arm in (*ARM, "q"):
        r = trials[arm] = screen(arm)
        print(arm, r["ticks"], r["nodes"], r["build"]["bytes"], flush=True)
    choice = min(ARM, key=lambda a: (trials[a]["ticks"], trials[a]["build"]["bytes"]))
    save(OUT/"screen.json", dict(choice=choice, arms=trials))
    print("winner", choice, flush=True)
    return choice


if __name__ == "__main__":
    inputs()
    select()
