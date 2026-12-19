#!/usr/bin/env python3
"""D22. Check live 68000 values against independent whole-board reconstruction."""
from collections import Counter, defaultdict
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time

import chess
import numpy as np

from tail import (DATA, GOLDEN, HERE, HOME, OUT, PILOT, HeraclesMacWorker, application,
                  arrays, build, decode, digest, edit, load, manifest, save, score)
from reference import positions
from synthesis import between
from transitions import linked

SRC = OUT/"d21-CA"
LAB = OUT/"d22-states"
LOCK = PILOT/"tail-audit.md"
UNKNOWN, LINK = -32768, -32767


def group(piece, square):
    kind = piece % 6
    if kind in (0, 5):
        return piece, square
    if kind == 2:
        return piece, int(bool(chess.BB_SQUARES[square] & chess.BB_DARK_SQUARES))
    return piece, 0


def packed(x):
    words = np.asarray(x, dtype=np.int64).reshape(-1, 2)
    assert abs(words).max() <= 8191
    return ((words[:, 0] + words[:, 1]*65536)*4).astype(">u4").tobytes()


def projection():
    """Reference from the original FE input columns and the frozen AD head."""
    src = arrays((HOME/"engine/nnue_data.h").read_text())
    src.update({k:np.array(v) for k,v in load(GOLDEN/"AD.json").items()})
    a = arrays((DATA/"fixture.h").read_text())
    for k in ("NNUE_B0", "NNUE_B1", "NNUE_CODEBOOK", "NNUE_HUFF_SYMS", "NNUE_HUFF_BLCNT"):
        np.testing.assert_array_equal(a[k], src[k])
    palette = sorted(map(int, src["NNUE_CODEBOOK"][src["NNUE_HUFF_SYMS"]]))
    w = decode(src)
    classes = defaultdict(list)
    for i in range(768):
        classes[group(*divmod(i,64))].append(i)
    for ids in classes.values():
        if len(ids)>1:
            for j in range(32,48):
                total = sum(int(w[i,j]) for i in ids)
                w[ids,j] = min(palette,key=lambda x:abs(total-x*len(ids)))
    np.testing.assert_array_equal(w, decode(a))
    assert max(abs(a["NNUE_B0"])+np.sort(abs(w),axis=0)[-33:].sum(0))<=8191
    info = load(DATA/"projection.json")
    bounds = []
    for n in range(info["extra_halvings"]+1):
        head = {}
        for key,cap in (("NNUE_W1",32767),("NNUE_BENDS",127)):
            m = src[key].copy().reshape(8,96,-1)
            for k in range(8):
                for i in range(32,48):
                    for j in range(m.shape[2]):
                        d = int(m[k,i,j])-int(m[k,i+48,j])
                        x = max(-cap,min(cap,round(d/(2**(n+1)))))
                        m[k,i,j],m[k,i+48,j] = x,-x
            head[key] = m
        t = np.empty((8,96,128),dtype=np.int64)
        for k in range(8):
            for i in range(96):
                knots = [0,*map(int,head["NNUE_BENDS"][k,i]),0]
                for q in range(128):
                    j = sum(q>=v for v in (16,32,64,96))
                    width = 16 if j<2 else 32
                    frac = q%width/width
                    v = int(head["NNUE_W1"][k,i,0])*q*q/16384
                    v += knots[j]*(1-frac)+knots[j+1]*frac
                    t[k,i,q] = int(v+.5 if v>=0 else v-.5)
        np.testing.assert_array_equal(t[:,32:48],-t[:,80:])
        spans = np.ptp(t[:,32:48],axis=2).sum(1)
        bounds.append(int(max(spans)))
        assert (bounds[-1]<=32766)==(n==info["extra_halvings"])
    for key,m in head.items():
        np.testing.assert_array_equal(m.ravel(),a[key])
    assert spans.tolist()==info["spans"] and abs(t).max()<=32767
    boot = dict(g_nnue_b0=packed(a["NNUE_B0"]),g_nnue_w0=packed(w),
                g_nnue_b1=a["NNUE_B1"].astype(">i2").tobytes(),
                g_nnue_lut=t.reshape(8,48,2,128).transpose(0,1,3,2).astype(">i2").tobytes())
    return (w,a["NNUE_B0"],t,a["NNUE_B1"]), boot, bounds


def diagnostic():
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        root = Path(d)
        for sub in ("mac","engine"):
            shutil.copytree(SRC/"heracles"/sub,root/sub)
        shutil.copyfile(HERE/"tail_check.h",root/"mac/tail_check.h")
        main = root/"mac/main_mac.c"
        code = edit(main.read_text(),'#include "mailbox.h"',
                    '#include "mailbox.h"\n#include "tail_check.h"')
        main.write_text(between(code,"    } else if (cmd == MB_CMD_PERFT)",
                                "    } else if (cmd == MB_CMD_EVAL)", """    } else if (cmd == MB_CMD_PERFT) {
        g_mailbox.out_nodes = tail_command(&g_board, g_mailbox.arg_depth);
        g_mailbox.out_ticks = (uint32_t)&g_board;
        g_mailbox.status = MB_ST_DONE;
"""))
        build.HOME = root
        try:
            build.build(LAB.name,manifest(SRC)["flags"],True)
        finally:
            build.HOME = HOME


def symbols(path):
    elf = path/"heracles/build/cmake/Heracles.code.bin.gdb"
    lines = subprocess.check_output(["nm","-Sn",elf],text=True).splitlines()
    names = {fields[3]:(int(fields[0],16),int(fields[1],16)) for s in lines
             if len(fields:=s.split())==4}
    headers = subprocess.check_output(["readelf","-SW",elf],text=True).splitlines()
    seg, = [s.split(".code00002 ")[1].split() for s in headers if " .code00002 " in s]
    base,off,size = (int(x,16) for x in seg[1:4])
    rel = subprocess.check_output(["readelf","-Wr",elf],text=True)
    fixups = rel.split("'.rela.code00002'")[1].split("\n\n")[0].splitlines()[2:]
    kernels = {"make":linked(path.name)}
    for name in ("tail_readout","eval_position","nnue_apply_both_m68k","unmake_move"):
        start,n = names[name]
        assert base<=start<start+n<=base+size
        body = bytearray(elf.read_bytes()[off+start-base:off+start-base+n])
        refs = []
        for line in fixups:
            pc,_,kind,val,sym,sign,delta = line.split()
            i = int(pc,16)-start
            if 0<=i<n:
                assert kind=="R_68K_32" and sign=="+"
                assert int.from_bytes(body[i:i+4],"big")==int(val,16)+int(delta,16)
                refs.append((i,sym,delta))
                body[i:i+4] = bytes(4)
        kernels[name] = dict(bytes=n,refs=len(refs),sha=hashlib.sha256(body+repr(refs).encode()).hexdigest())
    return names,kernels


def inspect(mac, path, boot):
    assert mac.tt_bytes==1572864
    syms,kernels = symbols(path)
    base = mac.mb_addr-syms["g_mailbox"][0]
    for name,expected in boot.items():
        address,n = syms[name]
        assert n==len(expected)
        for i in range(0,n,4096):
            chunk = expected[i:i+4096]
            assert mac._peek_bytes(base+address+i,len(chunk))==chunk,(name,i)
    return kernels,base+syms["g_nnue_acc"][0],base+syms["g_eval_tt"][0]


class Value:
    """No board deltas, cache keys, piece lists or move flags in this oracle."""
    def __init__(self,board,net):
        w,b,t,bias = net
        self.phase = self.mat = 0
        masks = [((0 if color else 56) ^ (7 if board.king(color)&4 else 0))
                 for color in (chess.WHITE,chess.BLACK)]
        self.xor = [masks[0],masks[1]^56^112]
        pieces = list(board.piece_map().items())
        for sq,p in pieces:
            self.phase += (0,0,1,1,2,4,0)[p.piece_type]
            self.mat += (0,94,338,353,518,981,0)[p.piece_type]*(1 if p.color else -1)
        self.views, self.signature = [], [self.phase]
        for white,mask in zip((True,False),masks):
            rows = [(p.piece_type-1+6*(p.color!=white),s^mask) for s,p in pieces]
            self.signature.append(sorted(group(*r) for r in rows))
            self.views.append(b+w[[64*i+j for i,j in rows]].sum(0))
        self.raw = [packed(x) for x in self.views]
        k = sum(self.phase>=v for v in (1,4,7,10,13,16,20))
        white,black = [x.clip(0,127) for x in self.views]
        def contributions(us,them):
            return t[k,np.arange(96),np.concatenate([us,them])]
        self.sums = []
        for side,terms in enumerate((contributions(white,black),contributions(black,white))):
            self.sums.append(int(bias[k]+terms.sum())+16*self.mat*(1-2*side))
            tail = int(terms[32:48].sum()+terms[80:].sum())
            if not side:
                self.memo = tail
            assert tail==self.memo*(1-2*side) and abs(tail)<=32766
        self.tag = UNKNOWN


def raw_move(b,m):
    def sq(s):
        return 16*chess.square_rank(s)+chess.square_file(s)
    flags = 32768 if b.is_capture(m) else 0
    if m.promotion:
        flags |= (128,136,2176,2184)[m.promotion-2]
    elif b.is_castling(m):
        flags |= 2048 if b.is_kingside_castling(m) else 2056
    elif b.is_en_passant(m) or (b.piece_type_at(m.from_square)==1 and abs(m.to_square-m.from_square)==16):
        flags |= 8
    return sq(m.from_square)+(sq(m.to_square)<<8)+flags


class Check:
    def __init__(self,mac,net,acc,cache):
        self.mac,self.net,self.acc,self.cache = mac,net,acc,cache
        self.n = Counter()
        self.trace = hashlib.sha256()

    def cmd(self,op,move=0):
        result,self.addr,_ = self.mac.perft((op<<16)+move)
        if op not in (1,2,6):
            assert result==10
        return result

    def peek(self,addr,n):
        return b"".join(self.mac._peek_bytes(addr+i,min(4096,n-i)) for i in range(0,n,4096))

    def state(self,clean=False):
        b = self.board
        s = self.peek(self.addr+64,390)
        assert s[436-64]==int(not b.turn) and s[446-64]==self.frames[-1].phase
        for i in range(64):
            p = b.piece_at(i)
            assert s[i+i//8*8]==(p.piece_type+(0 if p.color else 8) if p else 0)
        assert int.from_bytes(s[-4:],"big")==self.acc+208*(len(self.frames)-1)
        self.cache_entry(s[376:382])
        data = self.peek(self.acc,208*len(self.frames))
        for i,v in enumerate(self.frames):
            slot = data[208*i:208*(i+1)]
            assert self.valid(i,slot),(i,v.tag,slot[-2:].hex(),b.fen())
            for view in range(2):
                if not slot[194+view]:
                    assert slot[192+view]==v.xor[view] and slot[96*view:96*(view+1)]==v.raw[view]
                    self.n["clean_views"] += 1
                elif clean and i==len(self.frames)-1:
                    raise AssertionError("unsynchronized demanded view")
            self.n["tags"] += 1
        self.trace.update(s[:128]+s[372:386]+data)
        return data

    def cache_entry(self,key):
        self.bucket = self.cache+12*int.from_bytes(key[2:4],"big")
        self.tag = key[:2]+key[4:]

    def valid(self,i,slot):
        return int.from_bytes(slot[-2:],"big",signed=True)==self.frames[i].tag

    def start(self,fen):
        self.board = chess.Board(fen)
        assert self.board.is_valid(),fen
        self.mac.set_fen(fen)
        self.cmd(0)
        self.frames = [Value(self.board,self.net)]
        self.state(True)
        self.n["roots"] += 1

    def push(self,m,op=2):
        b = self.board
        if not m:
            assert not b.is_check()
            self.cmd(4)
            b.push(m)
            self.n["null"] += 1
        else:
            assert b.is_pseudo_legal(m)
            flags = raw_move(b,m)
            r = self.cmd(op,flags)
            if not b.is_legal(m):
                assert r==0,(b.fen(),m,r)
                self.n["rejected"] += 1
                self.state()
                return False
            b.push(m)
            assert r==1+(op==2 and b.is_check()),(b.fen(),m,r)
            curr = Value(b,self.net)
            prev = self.frames[-1]
            if curr.signature==prev.signature:
                assert curr.memo==prev.memo
                curr.tag = LINK
                self.n["links"] += 1
            self.n["phase_7_to_6"] += prev.phase==7 and curr.phase==6
            self.n["flags_%04x"%(flags&0x8888)] += 1
            self.n["fast" if op==1 else "search"] += 1
            self.frames.append(curr)
        self.state()
        return True

    def pop(self):
        if self.board.pop():
            self.cmd(3)
            self.frames.pop()
        else:
            self.cmd(5)
        self.n["undo"] += 1
        self.state()

    def perturb(self,i,wrong):
        p = self.acc+208*i+206
        self.mac._poke_bytes(p,struct.pack(">h",wrong))
        assert not self.valid(i,self.peek(p,2))
        self.n["detected_by_state"] += 1

    def read(self,dirty_hit=False,change=False):
        v = self.frames[-1]
        side = int(not self.board.turn)
        raw = v.sums[side]
        before = self.state()
        if v.phase<=6:
            # Exercise the actual route, including recognizers and scaling,
            # then isolate the unscaled dense score. Neither may publish.
            self.mac._poke_bytes(self.bucket,bytes(12))
            self.mac.eval_pos()
            self.state()
            self.n["endgame"] += 1
            assert self.cmd(6)-65536==raw//16
            self.n["dense"] += 1
        else:
            i = len(self.frames)-1
            while self.frames[i].tag==LINK:
                i -= 1
            depth = len(self.frames)-1-i
            owner = self.frames[i]
            assert owner.memo==v.memo
            if dirty_hit:
                assert before[-14:-12]!=bytes(2) and self.tag!=bytes(4)
                self.mac._poke_bytes(self.bucket,self.tag+struct.pack(">h",raw//16)+bytes(6))
                if v.tag==UNKNOWN:
                    self.perturb(len(self.frames)-1,0)
                    assert self.mac.eval_pos()==raw//16
                    assert self.peek(self.acc,len(before))==before[:-2]+bytes(2)
                    self.n["dirty_invisible"] += 1
                    self.mac._poke_bytes(self.acc+len(before)-2,before[-2:])
                else:
                    assert self.mac.eval_pos()==raw//16
                assert self.peek(self.acc,len(before))==before
                self.n["dirty_hits"] += 1
            if owner.tag==UNKNOWN:
                owner.tag = v.memo
                self.n["published"] += 1
                self.n["longest_publish"] = max(self.n["longest_publish"],depth)
            else:
                self.n["reused"] += 1
                if change:
                    self.perturb(i,owner.memo+1)
                    self.mac._poke_bytes(self.bucket,bytes(12))
                    bad = self.mac.eval_pos()
                    assert bad==(raw+1-2*side)//16
                    assert not self.valid(i,self.peek(self.acc+208*i+206,2))
                    self.n["raw_invisible" if bad==raw//16 else "raw_visible"] += 1
                    self.mac._poke_bytes(self.acc+208*i+206,struct.pack(">h",owner.memo))
            self.mac._poke_bytes(self.bucket,bytes(12))
            assert self.mac.eval_pos()==raw//16,(self.board.fen(),raw,side)
            self.n["assembly"] += 1
        after = self.state(True)
        for i in range(len(self.frames)-1):
            for view in range(2):
                j = 208*i+194+view
                if before[j]==2 and after[j]==0:
                    self.n["backfill_"+str(view)] += 1

    def suite(self):
        # A deep first miss, then a sibling with a different side and no
        # demand at the parent. Null reuses a real slot.
        self.start(chess.STARTING_FEN)
        for move in "g1f3 g8f6 b1c3 b8c6 f3g5 f6g4 c3d5 c6d4 g5e4 g4e5 d5f4 d4f5 e4c5 e5c4".split():
            assert self.push(chess.Move.from_uci(move))
        self.read()
        while self.board.move_stack:
            self.pop()
        assert self.push(chess.Move.from_uci("b1a3"))
        self.read(True)
        assert self.n["reused"]==1
        self.push(chess.Move.null())
        self.read()
        self.pop()
        self.pop()
        castles = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"
        self.start(castles)
        for move in "e1d1 e8d8 a1a2 a8a7 h1h2 h8h7".split():
            assert self.push(chess.Move.from_uci(move))
        while self.board.move_stack:
            self.read()
            self.pop()
        special = [castles,"r1b1k2r/1P6/8/8/8/8/8/R3K2R w KQ - 0 1",
                   "r3k2r/8/8/3pP3/8/8/8/R3K2R w KQkq d6 0 1",
                   "r3r1k1/8/8/3pP3/8/8/8/R3K2R w - d6 0 1",
                   "4k3/8/8/8/3n4/8/3Q4/R3K3 w - - 0 1"]
        for fen in special+[chess.Board(f).mirror().fen(en_passant="fen") for f in special]+positions()[:24]:
            self.start(fen)
            for j,m in enumerate(list(self.board.generate_pseudo_legal_moves())):
                if self.push(m,1+j%2):
                    self.read(dirty_hit=True,change=True)
                    self.pop()
            self.read(change=True)
            v = self.frames[0]
            if v.phase>6:
                # Leave the previous root's published value in scratch.
                # SET_FEN clears the active pointer, not accumulator RAM.
                target = chess.Board(positions()[0] if fen==castles else castles)
                other = Value(target,self.net)
                self.mac.set_fen(target.fen())
                assert self.peek(self.addr+450,4)==bytes(4)
                assert self.valid(0,self.peek(self.acc+206,2))
                self.cache_entry(self.peek(self.addr+440,6))
                self.mac._poke_bytes(self.bucket,bytes(12))
                assert self.mac.eval_pos()==other.sums[int(not target.turn)]//16
                slot = self.peek(self.acc,208)
                assert slot[:192]==b"".join(other.raw)
                assert int.from_bytes(slot[-2:],"big",signed=True)==other.memo
                self.n["standalone"] += 1
                self.n["stale_replaced"] += v.memo!=other.memo
        n = self.n
        for k in ("raw_invisible","dirty_invisible","null","dense","backfill_0","backfill_1",
                  "rejected","phase_7_to_6","fast","search","standalone","stale_replaced"):
            assert n[k]>0,k
        for flag in [0x8008,0x0800,0x0808]+[x+y for x in (0,32768) for y in (128,136,2176,2184)]:
            assert n[f"flags_{flag:04x}"]>0
        n["demands"] = sum(n[k] for k in ("assembly","dense","endgame","standalone","raw_visible","raw_invisible","dirty_hits"))
        assert n["longest_publish"]>=12 and n["demands"]<=10000
        assert n["detected_by_state"]==n["dirty_invisible"]+n["raw_invisible"]+n["raw_visible"]
        assert n["undo"]==n["fast"]+n["search"]+n["null"]
        return dict(counts=n,trace=self.trace.hexdigest())


def inputs():
    assert score()["prefer"]=="CA"
    cfg = load(DATA/"CA.json")
    interp = load(DATA/"CA-interp.json")
    assert cfg["application"]==interp["application"] and interp["core"]=="interp"
    assert interp["oracle"]==digest(DATA/"oracle.json") and sum(map(len,interp["ticks"].values()))==299
    assert cfg["header"]==digest(DATA/"fixture.h")
    return dict(lock=digest(LOCK),app=cfg["application"],chess=chess.__version__,
                files={s:digest(HERE/s) for s in ("tail_check.py","tail_check.h")},
                interp=digest(DATA/"CA-interp.json"))


def run():
    t0 = time.monotonic()
    info = inputs()
    net,boot,bounds = projection()
    config = load(DATA/"CA.json")
    assert application(SRC)==info["app"] and manifest(SRC)["disk"]==digest(SRC/"mac.dsk")==config["disk"]
    assert digest(SRC/"heracles/engine/nnue_data.h")==config["header"]
    mac = HeraclesMacWorker(str(SRC/"mac.dsk"),core="interp")
    try:
        original,_,_ = inspect(mac,SRC,boot)
    finally:
        mac.close()
    diagnostic()
    assert manifest(LAB)["uci"]==config["uci"]
    mac = HeraclesMacWorker(str(LAB/"mac.dsk"),core="interp")
    try:
        kernels,acc,cache = inspect(mac,LAB,boot)
        assert original==kernels
        result = Check(mac,net,acc,cache).suite()
    finally:
        mac.close()
    result.update(inputs=info,lab=application(LAB),kernels=kernels,bounds=bounds,
                  boot={s:hashlib.sha256(v).hexdigest() for s,v in boot.items()},
                  seconds=round(time.monotonic()-t0,3))
    save(DATA/"states.json",result)
    print(result)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    if sys.argv[1:]==["run"]:
        run()
    elif len(sys.argv)==1:
        rec = load(DATA/"states.json")
        assert rec["inputs"]==inputs()
        _,boot,bounds = projection()
        assert rec["boot"]=={s:hashlib.sha256(v).hexdigest() for s,v in boot.items()}
        assert rec["bounds"]==bounds
        print(rec["counts"])
    else:
        raise SystemExit("expected [run]")
