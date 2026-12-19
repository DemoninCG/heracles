#!/usr/bin/env python3
"""Build D16 in a fresh root without replacing the active builds or evidence."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import sys

from history import ROOT, HERE, MAXPLUS_DEFAULT, digest

PILOT = HERE/"pilot"


def stage(dst):
    sources = Path("heracles/trials/golden/sources.sha256")
    subprocess.run(["sha256sum","-c","--quiet",sources],cwd=ROOT,check=True)
    dst.mkdir(parents=True,exist_ok=False)
    paths = [Path(row.split(maxsplit=1)[1]) for row in (ROOT/sources).read_text().splitlines()]
    for name in [*paths,sources]:
        (dst/name).parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(ROOT/name,dst/name)
    (dst/"maxplus").symlink_to(Path(MAXPLUS_DEFAULT).resolve(strict=True))
    lab = dst/"heracles/discovery"
    lab.mkdir()
    for f in HERE.iterdir():
        if f.suffix in (".py",".h",".c",".S"):
            shutil.copyfile(f,lab/f.name)
    out = lab/"pilot"
    out.mkdir()
    # Only pre-existing inputs: never copy D16 outcomes into its build root.
    for name in ("combined.md","domain-check.json","states-ref.json","field.json",
                 "transaction-ref.json","package.json","package-jit.json","package-transfer.json",
                 "ref-jit.json","d15-W2-interp.json","d15-W2-jit.json",
                 "compile-tail.md","tail-audit.md"):
        shutil.copyfile(PILOT/name,out/name)
    return lab


def replicate(dst,check):
    lab = stage(dst)
    out = lab/"pilot"
    def call(script,*args):
        subprocess.run([sys.executable,lab/(script+".py"),*args],cwd=dst,check=True)
    def compare(name,keys=None):
        old,new = [json.loads((p/name).read_text()) for p in (PILOT,out)]
        for k in keys or old:
            assert old[k]==new[k],(name,k,old[k],new[k])
    call("combined","build")
    compare("combined.json",("application","uci","asm","board","free","tt","macro","picker",
                             "make","partition","tables","raw","files","lock"))
    image = dst/"heracles/build/push/d16-all/mac.dsk"
    print("Rebuilt D16:",image,digest(image),flush=True)
    if not check:
        return
    # State comparisons compile their C oracle from the reference recipe.
    call("timing","build","d03-ref","ref")
    jobs = [("combined","check"), ("combined","transfer"),
            ("transitions",out/"combined-states.json","d16-all"),
            ("partition_check",out/"combined-domain.json","d16-all","--end-ranks"),
            ("timing","measure","d16-all",out/"combined-interp.json","--interp")]
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda argv:call(*argv),jobs))
    call("combined","result")
    compare("combined-result.json")
    print("PASS D16: application identity, linked state tests, handoff and timing gates")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination",type=Path,help="new, nonexistent directory")
    p.add_argument("--check",action="store_true",help="also replay both cores and state differentials")
    a = p.parse_args()
    replicate(a.destination.resolve(),a.check)
