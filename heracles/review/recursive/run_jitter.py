"""Budget-jitter null control for R01. Read-only use of heracles/recursive/lab.py histories.

Builds jitter.c against the pinned X01 source copy, replays every R01 fork's warm
history (asserting all recorded searches reproduce), then searches the same restored
warm state at 1408/1472/1536/1600/1664/16384 counts. No eval edits.
Usage: python run_jitter.py fit tune   (about 4 min total on 6 workers)
"""
import gzip, json, multiprocessing as mp, subprocess as sp, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/"recursive"))
import lab  # only lab.histories() and lab.X are used; nothing is written there

EXE = HERE/"build/jitter"

def build():
    EXE.parent.mkdir(exist_ok=True)
    src = lab.X/"heracles/engine"
    sp.run(["gcc","-O3","-std=c99","-w","-I",str(src),str(HERE/"jitter.c"),"-o",str(EXE)],check=True)

def collect(job):
    cmds, rows = job
    got = sp.check_output([str(EXE)], input=cmds, text=True).splitlines()
    return [r[:3]+[json.loads(l)] for r,l in zip(rows,got,strict=True)]

if __name__ == "__main__":
    build()
    for split in sys.argv[1:]:
        todo = list(lab.histories(split))
        with mp.Pool(6) as p:
            out = [r for g in p.map(collect,todo,chunksize=2) for r in g]
        with gzip.open(HERE/f"jitter-{split}.json.gz","wt") as f:
            json.dump(out,f)
        print(split,len(out))
