"""Private, resumable transfer on/off match. Run via research/limit.py slot 1."""
import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
import ctypes as ct
from ctypes import wintypes as wt
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import random
import shutil
import subprocess

import chess
from frozen import HERE, OUT, R, sha

CAP=65536
SEED=3721
LIVE=OUT/"transfer/live"
BOOK=R/"referee/starts.jsonl.gz"
RUN=OUT/"transfer-match"
PLAYER=RUN/"paired.exe"
EXE_SHA="4a12a42a117996a3668c4b98cca85024d9fc03d2b96c615c59af69588f2d46cc"
BOOK_SHA="825ab36088d1131f8ae818481a556e35f34b4ce3da91e0b3fac8b8fea53d1efb"
SPLIT_SHA="b1965930ea41d16f80a5f30986cfabe37e7af6423228f53edba321d7a310fc3b"


def require(condition,msg):
    if not condition:
        raise RuntimeError(msg)


def encode(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":")).encode("ascii")


def save(path,obj):
    tmp=path.with_suffix(".pending")
    with tmp.open("wb") as f:
        f.write(encode(obj)+b"\n")
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


def resources():
    class Memory(ct.Structure):
        _fields_=[("length",wt.DWORD),("percent",wt.DWORD),("total",ct.c_uint64),
                  ("free",ct.c_uint64),("rest",ct.c_uint64*5)]
    m=Memory()
    m.length=ct.sizeof(m)
    require(ct.windll.kernel32.GlobalMemoryStatusEx(ct.byref(m)),"memory check failed")
    require(m.free>=512*1024**2,"low memory: resume later")
    require(shutil.disk_usage(OUT).free>=256*1024**2,"low disk space: resume later")


def isolated(proc=None):
    require(os.name=="nt" and __debug__,"use the Windows job supervisor, without -O")
    k=ct.windll.kernel32
    handle=wt.HANDLE(int(proc._handle) if proc else -1)
    mask,system=ct.c_size_t(),ct.c_size_t()
    job=wt.BOOL()
    require(k.IsProcessInJob(handle,None,ct.byref(job)) and job.value,"outside Windows job")
    require(k.GetProcessAffinityMask(handle,ct.byref(mask),ct.byref(system)),"affinity unavailable")
    require(mask.value==4 and k.GetPriorityClass(handle)==subprocess.IDLE_PRIORITY_CLASS,
            "expected slot 1, CPU mask 0x4 and idle priority")


def prepare():
    isolated()
    resources()
    require(sha(BOOK)==BOOK_SHA,"opening archive differs")
    with gzip.open(BOOK,"rt") as f:
        all_rows=list(map(json.loads,f))
    require([r["id"] for r in all_rows]==list(range(512)),"opening IDs changed")
    excluded={r["cluster"] for r in all_rows[:52]}
    rows=[r for r in all_rows if r["cluster"] not in excluded]
    require(len(rows)==405 and len({r["cluster"] for r in rows})==255 and
            hashlib.sha256(encode(rows)).hexdigest()==SPLIT_SHA,"unexpected split")
    RUN.mkdir(exist_ok=True)
    if not PLAYER.exists():
        require(sha(LIVE/"switch.exe")==EXE_SHA,"unverified binary")
        tmp=PLAYER.with_suffix(".pending")
        shutil.copyfile(LIVE/"switch.exe",tmp)
        require(sha(tmp)==EXE_SHA,"copy mismatch")
        tmp.replace(PLAYER)
    require(sha(PLAYER)==EXE_SHA,"private binary changed")
    return all_rows[0]["fen"],rows


@contextmanager
def player(on,cap=CAP):
    p=subprocess.Popen([PLAYER,str(cap)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                       text=True,bufsize=1,creationflags=subprocess.IDLE_PRIORITY_CLASS|subprocess.CREATE_NO_WINDOW)
    def ask(s):
        p.stdin.write(s+"\n")
        p.stdin.flush()
        answer=p.stdout.readline()
        if not answer: raise RuntimeError(f"engine EOF: transfer={on}")
        return answer.strip()
    try:
        isolated(p)
        require(p.stdout.readline().strip()=="ready","startup error")
        require(ask("set transfer "+str(on))=="ok","switch rejected")
        settings={k:int(v) for k,v in (t.split("=") for t in ask("names").split())}
        require(settings["transfer"]==on and settings["rc"]==settings["qcorr"]==1,
                "unexpected configuration")
        require(ask("new")=="ready","failed game reset")
        yield ask,settings
        p.stdin.write("quit\n")
        p.stdin.flush()
        require(p.wait()==0,"engine failed at exit")
    finally:
        if p.returncode is None:
            p.kill()
            p.wait()
        p.stdin.close()
        p.stdout.close()


def preflight(fen):
    path=LIVE/"queries.json"
    require(sha(path).startswith("841a22f2e4c998f5"),"wrong handoff checks")
    known=json.loads(path.read_text())
    configs=[]
    for on in (0,1):
        with player(on,64000) as (ask,cfg):
            require(json.loads(ask(fen))==known["on" if on else "off"][0],"known query mismatch")
            configs.append(cfg)
    require(configs[1]==dict(configs[0],transfer=1),"players differ beyond transfer")
    return configs


def outcome(board,n):
    end=board.outcome(claim_draw=True)
    if end:
        return (1 if end.winner is None else 2*int(end.winner==chess.WHITE),end.termination.name)
    if n>=400: return (1,"cap")
    return None


def push(board,turn):
    require(len(turn)==5 and isinstance(turn[0],str) and
            all(type(x) is int for x in turn[1:]),"bad search record")
    move,score,depth,counts,misses=turn
    require(0<counts<=CAP and 0<=depth<=63 and abs(score)<=30000 and misses>=0,
            f"invalid search output {turn}")
    m=chess.Move.from_uci(move)
    require(m in board.legal_moves,f"illegal move {move} in {board.fen()}")
    board.push(m)


def game(start,white,configs):
    fen=start["fen"]
    board=chess.Board(fen)
    require(board.is_valid() and board.turn==chess.WHITE,"invalid start")
    line,turns=[],[]
    with player(1) as (on,c1), player(0) as (off,c0):
        require([c0,c1]==configs,"settings drift")
        while True:
            result=outcome(board,len(line))
            if result is not None: break
            ask=on if board.turn==white else off
            turn=json.loads(ask(fen+("\t"+" ".join(line) if line else "")))
            push(board,turn)
            turns.append(turn)
            line.append(turn[0])
    pts,reason=result
    return dict(id=start["id"],cluster=start["cluster"],white=white,
                points2=pts if white else 2-pts,reason=reason,turns=turns)


def audit(start,white,row):
    require((row["id"],row["cluster"],row["white"])==(start["id"],start["cluster"],white),
            "wrong checkpoint")
    board=chess.Board(start["fen"])
    for i,turn in enumerate(row["turns"]):
        require(outcome(board,i) is None,"moves after end")
        push(board,turn)
    result=outcome(board,len(row["turns"]))
    require(result is not None,"unfinished game")
    pts,reason=result
    require(row["reason"]==reason and row["points2"]==(pts if white else 2-pts),
            "outcome mismatch")


def filename(start,white):
    return RUN/f"{start['id']:03d}-{'w' if white else 'b'}.json"


def elo(score):
    return 400*math.log10(score/(1-score)) if 0<score<1 else ("-inf" if score==0 else "+inf")


def finish(rows,manifest):
    clusters=defaultdict(list)
    pentanomial=Counter()
    totals=Counter()
    games=[]
    for start in rows:
        pair=0
        for white in (True,False):
            row=json.loads(filename(start,white).read_text())
            audit(start,white,row)
            pair+=row["points2"]
            totals[row["points2"]]+=1
            games.append(row)
        pentanomial[pair]+=1
        clusters[start["cluster"]].append(pair/4)
    require(len(games)==810 and len(clusters)==255,"incomplete match")
    groups=[(sum(g),len(g)) for _,g in sorted(clusters.items())]
    rng=random.Random(SEED)
    draws=[]
    for _ in range(10000):
        sample=rng.choices(groups,k=len(groups))
        draws.append(sum(v for v,n in sample)/sum(n for v,n in sample))
    draws.sort()
    p=(totals[2]+0.5*totals[1])/len(games)
    points=[p,draws[249],draws[9749]]
    result=dict(wdl=[totals[k] for k in (2,1,0)],pairs=[pentanomial[k] for k in range(5)],
                score=points,elo=[elo(x) for x in points],endings=dict(Counter(g["reason"] for g in games)))
    pending=RUN/"complete.pending"
    with gzip.open(pending,"wb") as f:
        for data in [manifest,*games]: f.write(encode(data)+b"\n")
    pending.replace(RUN/"complete.jsonl.gz")
    save(RUN/"result.json",result)
    print(json.dumps(result),flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--check",action="store_true")
    opt=parser.parse_args()
    fen,rows=prepare()
    configs=preflight(fen)
    print("Verified both switches, 64k reference queries, idle priority and CPU mask 0x4.",flush=True)
    if opt.check: return
    manifest=dict(player=EXE_SHA,book=BOOK_SHA,split=SPLIT_SHA,ids=[r["id"] for r in rows],
                  configs=configs,cap=CAP,seed=SEED,chess=chess.__version__,runner=sha(Path(__file__)))
    path=RUN/"manifest.json"
    if path.exists():
        require(json.loads(path.read_text())==manifest,"resume manifest mismatch")
    else:
        require(not list(RUN.glob("???-?.json")),"missing manifest")
        save(path,manifest)
    print("Playing 405 pairs, 65536 counts each, no interim scoring.",flush=True)
    for i,start in enumerate(rows):
        resources()
        for white in (True,False):
            path=filename(start,white)
            if path.exists():
                audit(start,white,json.loads(path.read_text()))
            else:
                save(path,game(start,white,configs))
        save(RUN/"progress.json",dict(completed_pairs=i+1,total_pairs=len(rows)))
    finish(rows,manifest)


if __name__=="__main__": main()
