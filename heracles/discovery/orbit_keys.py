#!/usr/bin/env python3
"""D41. Independently reconstruct reversible deltas and the two-color XOR map."""
from functools import lru_cache
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import chess
import numpy as np

from bridge import BASE, HERE, OUT, PILOT, digest, load, save, verify

DATA = PILOT/"orbit"
LOCK = PILOT/"orbit.md"
DUMP = b'#include <assert.h>\n#include <stdio.h>\n#include "engine_unity.c"\n#include "orbit_keys.h"\n'


def pins():
    assert digest(LOCK)=="80871086ec1628b8aa0bd96692faf0bf438b0e45929ddd48212ebffc62beca3b"
    assert digest(PILOT/"threshold/result.json")=="7c768ce6259f2e11d945350fc516e1946ca525c28aeca25d84847afb27f7e514"
    assert digest(PILOT/"weft/result.json")=="a4bce376eea23880b3e93c55ea24de9fdc368ebed91e08f72fcbcca52eee86b2"
    paths = [LOCK,Path(__file__),HERE/"orbit_keys.h",PILOT/"threshold/result.json",
             PILOT/"weft/result.json",HERE.parent/"trials/golden/sources.sha256"]
    return {str(f.relative_to(HERE.parent)):digest(f) for f in paths}


def keys():
    word = 0xffffffff
    x = 0x5eed1987
    for i in range(1,16*64+18):
        for step in range(2):
            x ^= (x<<13)&word
            x ^= x>>17
            x ^= (x<<5)&word
            if step==0:
                low = x
        y = i*0x9e3779b9&word
        y = (y^(y>>16))*0x85ebca6b&word
        y = (y^(y>>13))*0xc2b2ae35&word
        yield low | (((y^(y>>16))&65535)<<32)


def population():
    stream = iter(keys())
    pcsq = [[next(stream) for _ in chess.SQUARES] for _ in range(16)]
    change = next(stream)
    rights = list(stream)
    assert len(rights)==16
    drop = {chess.E1:3,chess.A1:2,chess.H1:1,chess.E8:12,chess.A8:8,chess.H8:4}
    board = chess.Board.empty()
    for c in (0,1):
        for pt in range(chess.KNIGHT,chess.KING+1):
            z = pcsq[pt+8*c]
            for a in chess.SQUARES:
                board.set_piece_at(a,chess.Piece(pt,not c))
                for b in board.attacks(a):
                    if a>=b:
                        continue
                    lost = drop.get(a,0)|drop.get(b,0)
                    for r in range(16):
                        yield c,r,z[a]^z[b]^change^rights[r]^rights[r&~lost]
                board.remove_piece_at(a)
        h = 56*c
        k,q = pcsq[chess.KING+8*c],pcsq[chess.ROOK+8*c]
        for bit,dest,rook,to in ((1,6,7,5),(2,2,0,3)):
            for r in range(16):
                if r & (bit<<(2*c)):
                    step = k[h+4]^k[h+dest]^q[h+rook]^q[h+to]
                    yield c,r,step^change^rights[r]^rights[r&~(3<<(2*c))]


@lru_cache(maxsize=1)
def calculate():
    moves = sorted(population())
    data = np.array(moves,dtype=np.int64)
    color,rights,delta = data.T
    plain = [delta[(color==c)&(rights==0)] for c in range(2)]
    assert all(len(v)==len(set(v))==1834 for v in plain)
    pairs = np.bitwise_xor.outer(*plain).reshape(-1)
    pairs.sort()
    collisions = int((pairs[1:]==pairs[:-1]).sum())
    index = np.zeros((2,2,65536),dtype=bool)
    index[(rights>0).astype(int),color,delta&65535] = True
    # Calculate each difference by looking for a compatible nibble, not
    # by accumulating the pair products used to make the prototype.
    masks = np.arange(4096,dtype=np.int32)
    table = np.zeros(4096,dtype=np.int32)
    for d in range(16):
        possible = np.zeros(4096,dtype=bool)
        for u in range(16):
            possible |= ((masks>>(u%12)) & (masks>>((u^d)%12)) & 1)!=0
        table += possible.astype(np.int32)<<d
    packed = np.packbits(index,bitorder="little").tobytes()+table.astype(">u2").tobytes()
    assert len(packed)==40960
    sha = lambda raw:hashlib.sha256(raw).hexdigest()
    facts = dict(moves=len(moves),ordered=sha(data.astype(">u8").tobytes()),bins=index.sum(2).tolist(),
                 bytes=len(packed),tables=sha(packed),pairs=len(pairs),collisions=collisions,
                 sorted_pairs=sha(pairs.astype(">u8").tobytes()),masks=len(table))
    return facts,index,table,tuple(set(map(int,v)) for v in plain),packed,moves


def read():
    r = load(DATA/"keys.json")
    facts,index,table,plain,_,_ = calculate()
    assert r["inputs"]==pins() and r["checked"]==facts and r["chess"]==chess.__version__
    assert not facts["collisions"],"stop the coupled arms"
    return index,table,plain


def check():
    start = time.monotonic()
    verify(BASE.name,"SprintAD")
    inp = pins()
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        exe = Path(tmp)/"keys"
        subprocess.run(["gcc","-Wall","-Wextra","-Werror","-O3","-std=c99","-DTT_PROOF=2",
                        "-DFAST_PROOF","-DORBIT_DUMP","-I",BASE/"heracles/engine","-I",HERE,
                        "-x","c","-","-o",exe],input=DUMP,check=True)
        proc = subprocess.run([exe],capture_output=True,check=True)
        binary = digest(exe)
    facts,_,_,_,packed,moves = calculate()
    assert sorted(tuple(map(int,s.split())) for s in proc.stdout.splitlines())==moves
    assert proc.stderr==packed
    DATA.mkdir(exist_ok=False)
    save(DATA/"keys.json",dict(inputs=inp,checked=facts,exe=binary,chess=chess.__version__,
                               seconds=round(time.monotonic()-start,3)))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["build"]):
        raise SystemExit("use orbit_keys.py [build] with assertions")
    if sys.argv[1:]:
        check()
    read()
    print(load(DATA/"keys.json")["checked"])
