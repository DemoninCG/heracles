#!/usr/bin/env python3
"""D53. Rebuild both warm states on the exact prefix of the first move difference."""
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import pace
from pace import HERE, PILOT, digest, load, old, save
from balance_build import HOME, checked
from threshold_trace import CC
from split_score import answer

LOCK = PILOT/"inherit.md"
DATA = PILOT/"inherit"
RECORD = DATA/"capture.json"
OUT = DATA/"lines.gz"
LAB = HERE/"inherit.c"
PRIOR = pace.DATA/"result.json"
ARMS = "RY"
LIMIT = 1048576


def pins():
    assert digest(LOCK)=="8854d2995ad29bf2cd84f31d1c1715e9e3bc2417b6a603486fd8417cfafbefc2"
    assert digest(PRIOR)=="462377b65bc04b9db22eeee0645170c1015cbeda407cb0d2e1e0d1d454dd161a"
    v = load(PRIOR)
    assert v["clean"] and not v["promising"] and v["matched"]["move_changes"]==64
    files = [LOCK,Path(__file__),LAB,PRIOR,pace.PANEL,pace.RECORD["Y"],HERE/"pace.py",
             HERE/"split_score.py",HERE/"cash_data.py",HERE/"balance_build.py",
             HERE/"threshold_trace.py",HOME/"trials/parity.py"]
    for arm in ARMS:
        bill = pace.DATA/(arm+".bill")
        assert digest(bill)==v["evidence"][str(bill.relative_to(HERE))]
        b = load(bill)
        ledger = pace.DATA/(arm+".json.gz")
        assert digest(ledger)==b["ledger"] and b["mismatches"]==[]
        files.extend((bill,ledger))
    return {str(f.relative_to(HOME)):digest(f) for f in files}


def stop(turn):
    n = turn["nodes"]
    if n==1 or (n%64==0 and turn["ticks"]>=turn["hard"]):
        return n,0
    assert turn["depth"]>0
    return 0,turn["depth"]


def cases():
    runs = [json.loads(gzip.decompress((pace.DATA/(k+".json.gz")).read_bytes())) for k in ARMS]
    legs = iter(load(PRIOR)["matched"]["legs"])
    warm = target = 0
    for i,(p,q,start) in enumerate(zip(*runs,pace.panel(),strict=True)):
        assert p["idx"]==q["idx"]==i and p["prefix"]==q["prefix"]==start["moves"]
        for a,b in zip(p["games"],q["games"],strict=True):
            j,c,first,ply = next(legs)
            assert i==j and c==a["white"]==b["white"] and first<=ply and (ply-11)%2==c
            end = ply-11
            turns = [g["turns"][:end+1] for g in (a,b)]
            assert len(turns[0])==len(turns[1])==end+1
            assert [t["move"] for t in turns[0][:-1]]==[t["move"] for t in turns[1][:-1]]
            assert turns[0][-1]["move"]!=turns[1][-1]["move"]
            moves = start["moves"]+[u["move"] for u in turns[0][:-1]]
            legal = {}
            board = old.chess.Board()
            for k in range(ply):
                if k>=10+c and (k-10)%2==c:
                    assert not board.is_game_over(claim_draw=True)
                    legal[k] = {m.uci() for m in board.legal_moves}
                if k<len(moves):
                    board.push_uci(moves[k])
            assert len(moves)==ply-1 and len(legal[ply-1])>=2
            for t in turns:
                warm += sum(t[k-10]["nodes"] for k in legal if k<ply-1)
                target += t[-1]["nodes"]
            yield i,c,ply,moves,legal,turns
    assert next(legs,None) is None and (warm,target)==(86460114,13965237)


def program():
    lines = []
    for _,_,ply,moves,legal,turns in cases():
        def search(turn):
            n,d = stop(turn)
            lines.append(f"? {n} {d}")
        for mode in ("full","cold","last"):
            for side,t in enumerate(turns):
                lines.append("!")
                for k,m in enumerate(moves):
                    if k in legal and (mode=="full" or (mode=="last" and k==ply-3)):
                        search(t[k-10])
                    lines.append("+"+m)
                if mode=="full":
                    lines.append("@"+str(side))
                search(t[-1])
        for mask in range(8):
            lines.append("="+str(mask))
            search(turns[mask>>2][-1])
        lines.append(".")
    return ("\n".join(lines)+"\n").encode()


def collect():
    start = time.monotonic()
    inputs = pins()
    commands = program()
    src,b = checked("Y")
    m = src/"manifest.json"
    assert digest(m)==pace.BUILD and load(m)["flags"]==CC[-2:]
    assert b["disk"]==load(pace.RECORD["Y"])["disk"]
    assert all(digest(src/f)==v for f,v in load(m)["source"].items())
    DATA.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        exe = Path(tmp)/"inherit"
        subprocess.run([*CC,"-I",src/"heracles/engine",LAB,"-o",exe],check=True)
        run = subprocess.run([exe],input=commands,capture_output=True)
        with OUT.open("xb") as f:
            f.write(gzip.compress(run.stdout,mtime=0))
        rec = dict(inputs=inputs,cc=CC,binary=digest(exe),source=m.read_text(),
                   commands=sha256(commands).hexdigest(),output=digest(OUT),code=run.returncode,
                   error=run.stderr.decode(),seconds=round(time.monotonic()-start,3))
        save(RECORD,rec)
    assert run.returncode==0 and not run.stderr,rec["error"]
    print(run.stdout.splitlines()[-1],rec["seconds"],"s",digest(RECORD))


def read():
    rec = load(RECORD)
    assert rec["inputs"]==pins() and rec["cc"]==CC and rec["code"]==0 and not rec["error"]
    assert rec["commands"]==sha256(program()).hexdigest() and digest(OUT)==rec["output"]
    assert sha256(rec["source"].encode()).hexdigest()==pace.BUILD
    assert json.loads(rec["source"])["flags"]==CC[-2:] and len(bytes.fromhex(rec["binary"]))==32
    lines = iter(gzip.decompress(OUT.read_bytes()).decode().splitlines())
    totals = Counter()
    for idx,color,ply,moves,legal,turns in cases():
        work,count = Counter(),Counter()
        def parse(k,turn,mode):
            line = next(lines)
            n,d = stop(turn)
            got = answer(line,legal[k],n or LIMIT-1)
            assert not d or got[2]<=d
            if mode=="full":
                assert got==tuple(turn[f] for f in ("move","score","depth","nodes"))
            work[mode]+=got[3]
            count[mode]+=1
            totals[mode]+=got[3]
            return line
        controls = {}
        for mode in ("full","cold","last"):
            controls[mode] = []
            for side,t in enumerate(turns):
                for k in legal:
                    if k==ply-1:
                        if mode=="full" and side:
                            tag,*data = next(lines).split()
                            age,tt,cm,h,cap = map(int,data)
                            assert tag=="#" and age==len(legal)-1 and 0<=tt<=65536
                            assert {cm,h,cap}<={0,1}
                        controls[mode].append(parse(k,t[-1],mode))
                    elif mode=="full" or (mode=="last" and k==ply-3):
                        parse(k,t[k-10],mode)
        same = stop(turns[0][-1])==stop(turns[1][-1])
        cells = [parse(ply-1,turns[mask>>2][-1],"cross") for mask in range(8)]
        assert controls["full"]==[cells[0],cells[-1]]
        identity = (not tt,not (cm or h or cap),same)
        for bit,equal in enumerate(identity):
            if equal:
                assert all(cells[m]==cells[m^(1<<bit)] for m in range(8))
        if same:
            assert len(set(controls["cold"]))==1
            if age==0 or stop(turns[0][-3])==stop(turns[1][-3]):
                assert len(set(controls["last"]))==1
        if age<2:
            assert controls["last"]==controls["full"]
        def choice(line):
            return line.split()[-4]
        yield dict(idx=idx,black=color,ply=ply,states=[age,tt,cm,h,cap],
                   stops=[list(stop(t[-1])) for t in turns],cells=list(map(choice,cells)),
                   controls={k:list(map(choice,v)) for k,v in controls.items()},
                   work=dict(work),searches=dict(count))
    assert totals["full"]==100425351 and sum(totals.values())<=360000000
    assert next(lines)==f"TOTAL {sum(totals.values())}" and next(lines,None) is None


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["collect"]):
        raise SystemExit("inherit.py [collect] with assertions")
    if sys.argv[1:]:
        collect()
    rows = list(read())
    assert len(rows)==64
    print("all controls and iterations verified",sum(sum(r["searches"].values()) for r in rows))
