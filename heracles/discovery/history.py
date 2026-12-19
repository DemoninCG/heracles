#!/usr/bin/env python3
"""Rebuild the two public discovery controls. No checkout or changes to engine/."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "heracles/trials"))
from build import digest
from pcmix import Sampler, address_map
from reference import guest_check, HeraclesMacWorker
from mac_driver import MAXPLUS_DEFAULT, ROM_DEFAULT

REVS = {"A": "c2349941156427ae626cb786fa8cda0d18a23665",
        "B": "2728e7b5b1cb1c33f2eb799dbc8b0066f111094a"}
FE = Path.home() / "heracles_review_work/qq/net_FE_5.57M_matskip.bin"
FE_SHA = "bf014a5b31897b0f6a197c1f699c9d4763840d5cd7d11f87df0d8bb9292e2fdd"
LIMIT = 16384


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def source(case, path):
    return git("show", REVS[case] + ":heracles/" + path)


def snapshot(case, dst):
    paths = git("ls-tree", "-r", "--name-only", REVS[case], "heracles/engine",
                "heracles/mac", "heracles/tuner/export_nnue_kpk.py",
                "heracles/tuner/train_nnue.c").decode().splitlines()
    sources = {}
    for path in paths:
        out = dst / path
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(source(case, path.removeprefix("heracles/")))
        sources[path] = digest(out)
    return sources


def workload(engine):
    bench = (engine / "uci.c").read_text().split("static void run_bench")[1].split("};")[0]
    fens = re.findall(r'"([^"]+ [wb] [^"]+)"', bench)
    assert len(fens) == 6
    # Public UCI bench and a continuation; warm here means no state reset.
    return fens + [fens[0], "+e2e4", "+e7e5", "?", "+g1f3", "+b8c6", "?"]


def control(case, dst, checkpoint, mac, probe=None):
    if not __debug__:
        raise RuntimeError("checks require Python assertions")
    dst.mkdir(parents=True, exist_ok=False)
    src = dst / "heracles"
    eng = src / "engine"
    info = dict(revision=REVS[case], sources=snapshot(case, dst),
                gcc=subprocess.check_output(["gcc", "-dumpfullversion"], text=True).strip())
    with (dst / "build.log").open("w") as log:
        def run(*cmd, **kwargs):
            print(*cmd, file=log, flush=True)
            subprocess.run(cmd, cwd=eng, stdout=log, stderr=subprocess.STDOUT, check=True, **kwargs)

        if checkpoint:
            if digest(checkpoint) != FE_SHA:
                raise ValueError("wrong FE checkpoint")
            args = ["--qa128"] if case == "B" else []
            run(sys.executable, "../tuner/export_nnue_kpk.py", "--model", checkpoint.resolve(),
                "--skip-kpk", "--nnue-out", dst / "nnue_data.h", *args)
            for header in ("nnue_config.h", "nnue_data.h"):
                if digest(dst/header) != digest(eng/header):
                    raise ValueError(f"{header} differs from frozen export; inspect {dst}")
            info["export"] = FE_SHA
        run("gcc", "-O3", "-std=c99", "engine_unity.c", "uci.c", "-o", dst / "uci")
        run(dst / "uci", "perft")
        run("gcc", "-O3", "-std=c99", "-DRELEASE_PROBE", "-I.",
            probe or ROOT / "heracles/trials/probe.c", "-o", dst / "probe")
        if mac:
            # The original build mounts the base directory with Podman's private
            # :Z label. Never relabel a shared base under another concurrent build.
            (dst / "base").mkdir()
            base = dst / "base/sys6.img"
            default = re.search(r"SYS6_BASE:-(.*?)\}", (src/"mac/build_mac.sh").read_text())[1]
            shutil.copyfile(os.environ.get("SYS6_BASE", default), base)
            info["base"] = digest(base)
            run("bash", "../mac/build_mac.sh", env=dict(os.environ, SYS6_BASE=str(base)))
    lines = workload(eng)
    host = subprocess.check_output([dst/"probe", str(LIMIT)], text=True,
                                   input="\n".join(lines)+"\n").splitlines()
    assert len(host) == 9 and host[6] == host[0]
    info.update(uci=digest(dst/"uci"), probe=digest(dst/"probe"),
                nodes=LIMIT, lines=lines, host=host)
    if mac:
        disk = src / "build/heracles_boot_800k.dsk"
        elf = src / "build/cmake/Heracles.code.bin.gdb"
        raw = disk.read_bytes()
        assert len(raw) == 819200 and raw[1024:1026] == b"BD"
        info.update(disk=digest(disk), elf=digest(elf), emulator=digest(Path(MAXPLUS_DEFAULT)),
                    rom=digest(Path(ROM_DEFAULT)), scale=0.95,
                    free=int.from_bytes(raw[1044:1048], "big") * int.from_bytes(raw[1058:1060], "big"),
                    retro68=subprocess.check_output(["podman", "image", "inspect",
                        "ghcr.io/autc04/retro68", "--format", "{{.Digest}}"], text=True).strip())
        # The historical controls, like the archived S, require a full 2 MiB TT.
        worker = HeraclesMacWorker(str(disk))
        info["tt"] = worker.tt_bytes
        info["ticks"] = guest_check("S", lines, LIMIT, host, worker)["ticks"]
        profiler = Sampler(str(disk))
        profiler.output = dst / "samples.txt"
        profiler.pcs = Counter()
        try:
            mapping = address_map(profiler, elf)
        except BaseException:
            profiler.close()
            raise
        guest_check("S", lines, LIMIT, host, profiler)
        profile = Counter()
        for pc, hits in profiler.pcs.items():
            profile[mapping.get(pc, "[other]")] += hits
        info["profile"] = dict(profile.most_common())
        assert digest(disk) == info["disk"]
    (dst / "control.json").write_text(json.dumps(info, indent=2) + "\n")
    print(case, "control:", dst, "free:", info.get("free"), "export:", bool(checkpoint))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=REVS)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--mac", action="store_true")
    parser.add_argument("--checkpoint", type=Path, help=f"validate historical export (local: {FE})")
    args = parser.parse_args()
    control(args.case, args.destination.resolve(), args.checkpoint, args.mac)
