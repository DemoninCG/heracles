"""Sample new training families, skipping common prefixes before parsing the rest."""

from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import io
import json
from pathlib import Path
import random
import sys
from zipfile import ZipFile

import chess
import chess.pgn

HERE=Path(__file__).resolve().parent
LIVE=HERE.parent/"live"
ROOT=HERE/"data"
OUT=HERE/"build"
sys.path.insert(0,str(LIVE))
from positions import canonical,read,write
from openings import exclusion,fetch,NAMES

SEED=2026122708
SPLIT={"fit":7168,"valid":512,"measure":512}


def exclusions():
    used,clusters=exclusion()
    for files,field in (([LIVE/"matches"/(k+".jsonl.gz")for k in NAMES],"moves"),
                        ([HERE.parent/"readout/data"/(k+".jsonl.gz")for k in SPLIT],"past")):
        for file in files:
            for r in read(file):
                b=chess.Board()
                for m in r[field][:6]:
                    b.push_uci(m)
                clusters.add(canonical(b))
                used.add(canonical(chess.Board(r["fen"])))
    return used,clusters


def pgn_games(stream):
    """TWIC records start with an Event tag. Keep each record intact."""
    lines=[]
    for line in stream:
        if line.startswith("[Event "):
            if lines:
                yield "".join(lines)
            lines=[]
        if lines or line.startswith("[Event "):
            lines.append(line)
        elif line.strip():
            raise ValueError(f"Unexpected preamble {line[:90]}")
    if lines:
        yield "".join(lines)


class SkipRecord(Exception):
    pass


def process(path,issue,used,excluded,eight,pool,rng):
    reasons=Counter()
    class Visitor(chess.pgn.GameBuilder):
        def begin_variation(self):
            return chess.pgn.SKIP

        def visit_board(self,board):
            if board.ply()==6:
                tag=canonical(board)
                if tag in excluded or len(pool.get(tag,()))>=4:
                    raise SkipRecord("cluster")
            if board.ply()==8 and canonical(board) in eight:
                raise SkipRecord("family")

        def handle_error(self,error):
            raise SkipRecord("bad")

    with ZipFile(path)as z,io.TextIOWrapper(z.open(f"twic{issue}.pgn"),encoding="latin1")as stream:
        n=0
        for n,text in enumerate(pgn_games(stream),1):
            try:
                g=chess.pgn.read_game(io.StringIO(text),Visitor=Visitor)
            except SkipRecord as reason:
                reasons[str(reason)]+=1
                continue
            if not g or g.errors or g.board().fen()!=chess.STARTING_FEN:
                reasons["bad"]+=1
                continue
            moves=list(g.mainline_moves())
            if len(moves)<32:
                reasons["short"]+=1
                continue
            b=chess.Board()
            for m in moves[:6]:
                b.push(m)
            cluster=canonical(b)
            for m in moves[6:8]:
                b.push(m)
            family=canonical(b)
            assert family not in eight and cluster not in excluded and len(pool[cluster])<4
            lengths=[]
            selected=[]
            for k in rng.sample(range(16,min(160,len(moves))),min(24,len(moves)-16)):
                if any(abs(k-j)<8 for j in lengths):
                    continue
                v=b.copy()
                for m in moves[8:k]:
                    v.push(m)
                board=canonical(v)
                if board in used or v.legal_moves.count()<2 or v.is_game_over(claim_draw=True):
                    continue
                used.add(board)
                lengths.append(k)
                selected.append(dict(past=[m.uci()for m in moves[:k]],fen=v.fen()))
                if len(selected)>=3:
                    break
            if not selected:
                reasons["position"]+=1
                continue
            pool[cluster].append(((issue,n),selected))
            eight.add(family)
            reasons["accepted"]+=1
    assert n==sum(reasons.values())
    return dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),games=n,counts=dict(reasons))


def main():
    ROOT.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    (LIVE/"build").mkdir(exist_ok=True)
    if (ROOT/"manifest.json").exists():
        raise FileExistsError("Training data frozen")
    rng=random.Random(SEED)
    used,excluded=exclusions()
    pool=defaultdict(list)
    eight=set()
    meta=dict(seed=SEED,exclusions=[len(used),len(excluded)],sources={},splits={})
    for first in range(1567,1507,-5):
        issues=list(range(first,first-5,-1))
        with ThreadPoolExecutor(2)as p:
            paths=list(p.map(fetch,issues))
        for issue,file in zip(issues,paths,strict=True):
            stats=process(file,issue,used,excluded,eight,pool,rng)
            meta["sources"][file.name]=stats
            print(issue,stats["counts"],"eligible",len(eight),flush=True)
        if len(eight)>=8208:
            break
    if len(eight)<8208:
        raise RuntimeError("Not enough independent games in 60 weeks")
    groups=list(enumerate(pool.values()))
    rng.shuffle(groups)
    for split,count in SPLIT.items():
        chosen=[]
        while len(chosen)<count:
            c,items=groups.pop()
            chosen.extend((c,g,rows)for g,rows in items[:count-len(chosen)])
        rng.shuffle(chosen)
        positions=[dict(game=gid,cluster=c,**v) for c,gid,rows in chosen for v in rows]
        dest=ROOT/(split+".jsonl.gz")
        records=[dict(id=i,**r)for i,r in enumerate(positions)]
        if dest.exists():
            assert read(dest)==json.loads(json.dumps(records))
        else:
            write(dest,records)
        meta["splits"][split]=dict(games=count,turns=len(records),clusters=len({r["cluster"]for r in positions}),
                                   sha256=hashlib.sha256(gzip.decompress(dest.read_bytes())).hexdigest())
    (ROOT/"manifest.json").write_text(json.dumps(meta,indent=2)+"\n")


if __name__=="__main__":
    main()
