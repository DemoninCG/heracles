"""Replayable, fresh-boot 40/2 games, always against released 3.6."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing,ExitStack
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

import chess
import numpy as np

HERE=Path(__file__).resolve().parent
OUT=HERE/"build"
ROOT=HERE.parents[1]
REVISIT=HERE.parent/"revisit"
READOUT=HERE.parent/"readout"
SFX=".exe" if os.name=="nt" else ""
TRACE=OUT/("replay"+SFX)
CHOICE=OUT/("select"+SFX)
REFERENCE=READOUT/"build"/("readout"+SFX)
LAB=ROOT/"heracles"
RELEASE=LAB/"releases/3.6"
BASE=RELEASE/"Heracles-3.6.dsk"
sys.path[:0]=[str(REVISIT),str(HERE.parent/"live"),str(ROOT)]
from compile import build
from positions import read,write
from results import ci
from match import elo, MATCH
from floppy.check import Worker, HeraclesMacWorker, TICKS
from link import Elf
from mac_driver import ROM_DEFAULT,MAXPLUS_DEFAULT
sys.path.append(str(LAB/"review/measurement/v34"))
from clock_audit import review

PERIOD=432000


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def limits(rem,done):
    usable=rem-min(rem>>4,120)
    soft=usable//(40-done%40+2)
    hard=min(soft*2,3*usable//5)
    hard=min(max(hard,soft,12),max(1,rem-120))
    return min(max(12,soft),hard),hard


def properties(name):
    info=json.loads((RELEASE/"engine.json").read_text())
    assert digest(BASE)==info["sha256"][BASE.name]
    elf_path=RELEASE/"Heracles-3.6.elf"
    assert digest(elf_path)==info["sha256"][elf_path.name]
    elf=Elf(elf_path.read_bytes())
    assert elf.symbol("g_ctx")-elf.symbol("g_mailbox")==info["context_offset"]==261916
    if name=="release":
        return BASE,REFERENCE,{},None
    if name.startswith("branch:"):
        k=name[7:]
        assert k.isalnum()
        folder=REVISIT/"build"/k
        cfg={"HERACLES_BRANCH":str(REVISIT/"models"/(k+".bin"))}
        exe=TRACE
    elif name.startswith(("qwrite:","q48:","every:")):
        role,k=name.split(":")
        assert k in ("Risk","Guard","Scale")
        folder=REVISIT/"build"/({"qwrite":"First","q48":"Band48","every":"All"}[role]+k)
        cfg={"HERACLES_"+role.upper():str(REVISIT/"models"/(k+".bin"))}
        exe=CHOICE
    elif name.startswith("lut:"):
        k=name[4:]
        assert k.isalnum()
        folder=READOUT/"build"/k
        cfg={"HERACLES_READOUT":str(READOUT/"build"/(k+".lut"))}
        exe=REFERENCE
    elif name.startswith("net:"):
        k=name[4:]
        assert k.isalnum()
        where=HERE.parent/"lanes/build"
        folder=where/k
        cfg={"HERACLES_READOUT":str(where/f"{k}.net")}
        exe=where/("lanes"+SFX)
    else:
        raise ValueError(name)
    meta=json.loads((folder/"guest.json").read_text())
    path=folder/"guest.dsk"
    assert digest(path)==meta["disk_sha256"] and path.stat().st_size==819200
    ctx=meta["extra"]["g_nnue_lut"]+elf.symbol("g_ctx")-elf.symbol("g_nnue_lut")
    if "g_ctx" in meta["extra"]:
        assert ctx==meta["extra"]["g_ctx"]
    if "model" in meta:
        assert digest(cfg["HERACLES_READOUT"])==meta["model"]
    return path,exe,cfg,ctx


def pins(name,source,first,count):
    files=[properties(p)for p in (name,"release")]
    return dict(name=name,disks=[digest(a) for a,_,_,_ in files],
                hosts=[digest(b)for _,b,_,_ in files],
                models=[{k:digest(v) for k,v in cfg.items()}for _,_,cfg,_ in files],
                contexts=[c for *_,c in files],engine=digest(MAXPLUS_DEFAULT),rom=digest(ROM_DEFAULT),
                book=source.name,book_sha=digest(source),first=first,n=count,period=PERIOD,
                core="jit",clock_scale=.95,chess=chess.__version__)


def ticks(mac):
    return int.from_bytes(mac._peek_bytes(TICKS,4),"big")


def game(fen,files,a_white):
    b=chess.Board(fen)
    assert b.turn and b.fullmove_number==9
    clocks=[PERIOD]*2
    counts=[0,0]
    turns=[]
    plies=0
    with TemporaryDirectory()as folder,ExitStack()as cleanup:
        agents=[]
        for j,(disk,_,_,ctx)in enumerate(files):
            copy=Path(folder)/f"side{j}.dsk"
            copy.write_bytes(disk.read_bytes())
            worker=Worker if ctx is not None else HeraclesMacWorker
            mac=cleanup.enter_context(closing(worker(str(copy),core="jit",clock_scale=.95)))
            assert mac.tt_bytes==1048576
            mac.reset_snapshot()
            mac.new_game()
            mac.set_fen(fen)
            agents.append((mac,ctx if ctx is not None else mac.mb_addr+261916))
        while True:
            result=b.outcome(claim_draw=True)
            if result:
                end=result.termination.name
                score=.5 if result.winner is None else float(result.winner==a_white)
                break
            if plies>=400:
                end,score="CAP",.5
                break
            which=int(b.turn!=a_white)
            mac,context=agents[which]
            done=8+plies//2
            rem=clocks[which]
            soft,hard=limits(rem,done)
            before=ticks(mac)
            r=mac.search(soft,hard,max_depth=0,max_nodes=0)
            debit=(ticks(mac)-before)&0xffffffff
            ctx=struct.unpack(">11I",mac._peek_bytes(context,44))
            assert ctx[:5]==(0,soft,hard,0,0),(ctx,soft,hard)
            n,stop=ctx[-2:]
            assert n==r["nodes"]&~63 and stop in (0,1) and r["nodes"]>0
            assert not stop or (n==r["nodes"] and r["ticks"]>=hard)
            assert 0<=r["ticks"]<=debit
            move=r["move"]
            turns.append([which,rem,done,move,r["depth"],r["nodes"],r["ticks"],debit,r["score"],stop])
            counts[which]+=r["nodes"]
            clocks[which]-=debit
            if clocks[which]<=0:
                end,score="FLAG",float(which)
                break
            if (done+1)%40==0:
                clocks[which]+=PERIOD
            if chess.Move.from_uci(move) not in b.legal_moves:
                end,score="ILLEGAL",float(which)
                break
            b.push_uci(move)
            plies+=1
            for guest,_ in agents:
                guest.play_move(move)
                public=chess.Board(guest.get_fen())
                assert public.fen().split()[:4]==b.fen().split()[:4],(move,b.fen(),public.fen())
    return dict(a_white=a_white,a_score=score,end=end,plies=plies,turns=turns,
                a_nodes=counts[0],b_nodes=counts[1])


def replay(fen,g,player,exe,cfg):
    instructions=["ucinewgame"]
    moves=[]
    expected=[]
    for j,(who,_,_,m,d,n,_,_,score,stop)in enumerate(g["turns"]):
        if who==player:
            pos="position fen "+fen+(" moves "+" ".join(moves) if moves else "")
            instructions.extend([pos,f"go nodes {n}" if stop or n==1 else f"go depth {d}"])
            expected.append((j,[m,str(score),str(d),str(n)]))
        if j<g["plies"]:
            moves.append(m)
    env=os.environ.copy()
    for key in ("HERACLES_BRANCH","HERACLES_READOUT","HERACLES_QWRITE","HERACLES_Q48",
                "HERACLES_EVERY","EXPECT_IDENTITY"):
        env.pop(key,None)
    env.update(cfg)
    p=subprocess.run([exe,"--trace"],input="\n".join(instructions+["quit",""]),env=env,
                     capture_output=True,text=True,check=True)
    for (j,target),line in zip(expected,p.stderr.splitlines(),strict=True):
        got=line.split()[-4:]
        assert got==target,(fen,g["a_white"],player,j,target,got)
    return len(expected)


def check(row,files):
    assert [g["a_white"] for g in row["games"]]==[True,False]
    assert row["y"]==sum(g["a_score"]for g in row["games"])/2
    stats=review([row])
    got=[sum(replay(row["fen"],game,j,exe,cfg) for game in row["games"])
         for j,(_,exe,cfg,_)in enumerate(files)]
    assert got==[x["turns"]for x in stats]
    return got


def pair(r,files,folder):
    t=time.monotonic()
    games=[]
    for j,side in enumerate((True,False)):
        dest=folder/f"{r['id']}-{j}.json"
        if dest.is_file():
            record=json.loads(dest.read_text())
        else:
            record=game(r["fen"],files,side)
            temp=dest.with_suffix(".tmp")
            temp.write_text(json.dumps(record,separators=(",",":")))
            temp.replace(dest)
        games.append(record)
    row=dict(line=r["id"],cluster=r["cluster"],fen=r["fen"],games=games,
             y=sum(g["a_score"]for g in games)/2)
    check(row,files)
    print("Audited pair",r["id"],round(time.monotonic()-t,1),"seconds",flush=True)
    return row


def run(args,path):
    if path.exists():
        raise FileExistsError(path)
    book=MATCH/f"{args.set}.jsonl.gz"
    selected=read(book)[args.first:args.first+args.n]
    assert args.first>=0 and len(selected)==args.n>0
    header=pins(args.a,book,args.first,args.n)
    folder=OUT/args.name
    folder.mkdir(exist_ok=True,parents=True)
    spec=folder/"spec.json"
    if spec.is_file():
        assert json.loads(spec.read_text())==header
    else:
        spec.write_text(json.dumps(header,indent=2))
    files=[properties(p) for p in (args.a,"release")]
    with ThreadPoolExecutor(args.j)as pool:
        result=list(pool.map(lambda r:pair(r,files,folder),selected))
    assert header==pins(args.a,book,args.first,args.n)
    write(path,[header,*result])


def report(archive,recheck):
    header,*rows=archive
    assert len(rows)==header["n"]
    book=MATCH/header["book"]
    assert digest(book)==header["book_sha"]
    all_starts=read(book)
    if recheck:
        assert header==pins(header["name"],book,header["first"],len(rows))
        files=[properties(p) for p in (header["name"],"release")]
    for j,r in enumerate(rows):
        start=all_starts[j+header["first"]]
        assert (r["line"],r["fen"],r["cluster"])==(start["id"],start["fen"],start["cluster"])
        assert [g["a_white"] for g in r["games"]]==[True,False]
        assert r["y"]==sum(g["a_score"]for g in r["games"])/2
        if recheck:
            check(r,files)
    stats=review(rows)
    print(header["name"],"vs released 3.6",len(rows),"reversed pairs")
    for p in stats:
        print(dict(p),"counts/s",round(60*p["nodes"]/p["ticks"],2))
    scores=[g["a_score"]for r in rows for g in r["games"]]
    print("W D L",*(scores.count(s)for s in [1,.5,0]))
    from collections import Counter
    print("ends",dict(Counter(g["end"]for r in rows for g in r["games"])))
    groups=[r["cluster"]for r in rows]
    if len(set(groups))>=2:
        z=ci(np.array([r["y"]for r in rows]),groups)
        print("score",*(round(v*100,3)for v in z),"Elo",*(round(elo(v),2)for v in z))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("name")
    p.add_argument("--a",default="branch:Guard")
    p.add_argument("--set",choices=("smoke","screen","second","confirm"),default="smoke")
    p.add_argument("--first",type=int,default=0)
    p.add_argument("--n",type=int,default=1)
    p.add_argument("-j",type=int,default=1)
    p.add_argument("--build",action="store_true")
    p.add_argument("--build-choice",action="store_true")
    p.add_argument("--run",action="store_true")
    p.add_argument("--replay",action="store_true")
    args=p.parse_args()
    if Path(args.name).name!=args.name:
        p.error("Use one output name")
    dest=HERE/(args.name+".jsonl.gz")
    if args.build:
        OUT.mkdir(exist_ok=True)
        build(TRACE)
    if args.build_choice:
        OUT.mkdir(exist_ok=True)
        build(CHOICE)
    if args.run:
        run(args,dest)
    report(read(dest),args.replay)
