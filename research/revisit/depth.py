"""Transfer at higher work, both unpriced and with a suite-speed allowance."""

import argparse
import hashlib
import subprocess
import sys

from decisions import HOST, HERE, LIVE, read, np
from match import MATCH
from results import fmt
from where import EXE as WHERE


def plans():
    for label,kind,model,price in (("QGuard","qwrite:Guard","FirstGuard",82752),
                                   ("Risk","every:Risk","AllRisk",77184),
                                   ("Band48","q48:Guard","Band48Guard",92416)):
        parts=read(HERE/f"{model}-jit-suite.jsonl.gz")[0]["parts"]
        nodes,ticks=(sum(parts[k][f] for k in ("ordinary","late","second"))for f in ("nodes","ticks"))
        assert 64*round(1536*(60*nodes/ticks)/890.17)==price
        for suffix,cap in (("same",98304),("priced",price)):
            yield f"deep-{label}-{suffix}",kind,cap


def report():
    groups=[v["cluster"]for v in read(MATCH/"screen.jsonl.gz")[:128]]
    def value(tag):
        meta,*rows=read(MATCH/f"{tag}.games.gz")
        assert meta["book"]=="screen.jsonl.gz" and meta["first"]==0
        return np.array([sum(g[0]for g in r["games"])*25 for r in rows[:128]])
    for label,short in (("Risk","G-every-Risk"),("QGuard","G-qwrite-Guard"),("Band48","G-q48")):
        a,b,c=value("deep-"+label+"-same"),value("deep-"+label+"-priced"),value(short)
        print(label,"same",fmt(a,groups),"priced",fmt(b,groups),"short",fmt(c,groups))
        print("same - short",fmt(a-c,groups),"priced - same",fmt(b-a,groups))
    for suffix in ("same","priced"):
        print("Band48 minus QGuard",suffix,
              fmt(value("deep-Band48-"+suffix)-value("deep-QGuard-"+suffix),groups))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    args=list(plans())
    p.add_argument("tests",nargs="*")
    a=p.parse_args()
    if a.tests:
        assert hashlib.sha256(HOST.read_bytes()).hexdigest()=="10b5df809b8c5c9752110fe72c9146d65b70d518a01c39fb3bc77a8bb5bfc2ab"
        lookup={k:(name,cap)for k,name,cap in args}
        for k in a.tests:
            name,cap=lookup[k]
            exe=WHERE if name.startswith("q48:")else HOST
            if exe==WHERE:
                assert hashlib.sha256(exe.read_bytes()).hexdigest()=="0fd521d8e70862aed4928cdc4d63993099e874a7929e032d1894c799322fb680"
            subprocess.run([sys.executable,"-B",LIVE/"match.py",k,"--run","--exe",exe,
                            "--set","screen","--n","128","--cap",str(cap),"--other","98304",
                            "--a",name,"-j","1"],check=True)
    else:
        report()
